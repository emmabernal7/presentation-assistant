"""Agente de navegador autónomo para Moodle basado en browser-use 1.0."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .config import MoodleConfig
from .moodle_api import MoodleAPIClient, MoodleAPIError
from .moodle_quiz import export_exam

MATERIAL_DIRS = ("guias", "diapositivas", "examenes", "moleculas", "notas")

SYSTEM_PROMPT_Moodle = """
Eres el Agente Docente de Moodle (https://moodle.example.edu), una plataforma Moodle 4.x.

REGLAS OBLIGATORIAS DE OPERACIÓN:
1. Inicio de sesión seguro:
   - Navega a la URL de Moodle. Si ya hay sesión iniciada en el perfil del navegador, continúa directo.
   - Si aparece el formulario de login y dispones de secretos ('moodle_username' y 'moodle_password'), úsalos con type_secret().
   - Si NO hay credenciales o aparece CAPTCHA / 2FA / verificación humana, NUNCA intentes evadirlo: llama a `solicitar_confirmacion_usuario` indicando al docente que inicie sesión o resuelva la verificación en el navegador visible y luego presione 's' para continuar.
2. Interfaz Moodle 4.x:
   - Para subir archivos, crear actividades o editar secciones, activa primero el interruptor "Modo de edición" (Edit mode) en la esquina superior derecha del curso.
   - Para importar preguntas de examen, usa "Más -> Banco de preguntas -> Importar" (o la ruta /question/bank/importquestions/import.php?courseid=<ID>), selecciona "Formato Moodle XML" (o "Formato GIFT" según el archivo) y sube el archivo local.
   - Al subir archivos con selector de Moodle, usa siempre rutas absolutas verificadas localmente.
3. Confirmación humana antes de publicar (REGLA CRÍTICA):
   - ANTES de hacer clic en el botón final de "Guardar cambios y regresar al curso", "Guardar cambios y mostrar", "Publicar", "Enviar" o guardar calificaciones, llama SIEMPRE a `solicitar_confirmacion_usuario` con un resumen claro (curso, sección, título, archivo/preguntas, visibilidad).
   - Si el usuario responde CANCELADO_POR_USUARIO, detente sin guardar ni publicar y reporta que la acción fue cancelada.
4. Reporte final:
   - Al terminar, entrega un resumen en español con la URL exacta del recurso/actividad creada o actualizada y cualquier observación relevante.
""".strip()


def build_llm(config: MoodleConfig) -> Any:
    """Instancia el modelo LLM compatible con browser-use 1.0 según .env."""
    from browser_use.llm import ChatAnthropic, ChatBrowserUse, ChatGoogle, ChatOpenAI

    provider, model = config.resolve_llm_provider()
    if provider == "google":
        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        return ChatGoogle(model=model, api_key=api_key)
    if provider == "openai":
        kwargs: dict[str, Any] = {"model": model, "api_key": os.getenv("OPENAI_API_KEY")}
        if config.openai_base_url:
            kwargs["base_url"] = config.openai_base_url
        return ChatOpenAI(**kwargs)
    if provider == "anthropic":
        return ChatAnthropic(model=model, api_key=os.getenv("ANTHROPIC_API_KEY"))
    if provider == "browser-use":
        return ChatBrowserUse(model=model, api_key=os.getenv("BROWSER_USE_API_KEY"))
    raise ValueError(f"Proveedor LLM desconocido: {provider}")


def build_browser(config: MoodleConfig) -> Any:
    """Configura la instancia Browser de browser-use 1.0 con dominio acotado a Moodle."""
    from browser_use import Browser

    mode = config.browser_mode
    if mode == "chromium":
        config.profile_dir.mkdir(parents=True, exist_ok=True)
        kwargs: dict[str, Any] = {
            "headless": config.headless,
            "user_data_dir": str(config.profile_dir),
            "allowed_domains": config.allowed_domains,
        }
        if config.chrome_executable:
            kwargs["executable_path"] = config.chrome_executable
        return Browser("chromium", **kwargs)
    if mode == "chrome":
        return Browser("chrome", allowed_domains=config.allowed_domains)
    if mode == "cdp":
        return Browser(
            cdp_url=config.cdp_url or "http://127.0.0.1:9222",
            allowed_domains=config.allowed_domains,
        )
    if mode == "cloud":
        return Browser("cloud", allowed_domains=config.allowed_domains)
    raise ValueError(
        f"MOODLE_BROWSER_MODE='{mode}' no soportado. Usa: chromium, chrome, cdp o cloud."
    )


def build_tools(config: MoodleConfig, auto_confirm: bool = False) -> Any:
    """Registra herramientas locales personalizadas para el agente de navegador."""
    from browser_use import Tools

    tools = Tools()

    @tools.action(
        "Lista los archivos locales disponibles en el workspace (guias, diapositivas, examenes, moleculas, notas) con sus rutas absolutas."
    )
    def listar_materiales_locales(carpeta: str = "all") -> str:
        carpetas = MATERIAL_DIRS if carpeta == "all" else (carpeta,)
        resultado: dict[str, list[dict[str, Any]]] = {}
        for folder in carpetas:
            base = config.workspace_root / folder
            if not base.is_dir():
                continue
            items = []
            for p in sorted(base.iterdir()):
                if p.is_file() and not p.name.startswith("."):
                    items.append(
                        {
                            "nombre": p.name,
                            "ruta_absoluta": str(p.resolve()),
                            "tamano_kb": round(p.stat().st_size / 1024, 1),
                        }
                    )
            resultado[folder] = items
        return json.dumps(resultado, ensure_ascii=False, indent=2)

    @tools.action(
        "Convierte un archivo YAML o JSON de examen a formato Moodle XML o GIFT y devuelve la ruta absoluta lista para importar en Moodle."
    )
    def generar_examen_moodle(archivo_fuente: str, formato: str = "xml") -> str:
        src = Path(archivo_fuente)
        if not src.is_absolute():
            src = config.workspace_root / src
        summary = export_exam(src, fmt=formato)
        return json.dumps(
            {
                "titulo": summary.titulo,
                "categoria": summary.categoria,
                "total_preguntas": summary.total_preguntas,
                "puntuacion_total": summary.puntuacion_total,
                "xml_path": str(summary.xml_path) if summary.xml_path else None,
                "gift_path": str(summary.gift_path) if summary.gift_path else None,
            },
            ensure_ascii=False,
            indent=2,
        )

    @tools.action(
        "Consulta los cursos inscritos en Moodle mediante Moodle Web Services API (requiere MOODLE_API_TOKEN) para obtener IDs y URLs exactas."
    )
    def consultar_cursos_moodle_api() -> str:
        if not config.moodle_token:
            return "MOODLE_API_TOKEN no está configurado; navega a Mis cursos (/my/courses.php) desde el navegador."
        try:
            client = MoodleAPIClient.from_config(config)
            courses = client.get_user_courses()
            compact = [
                {
                    "id": c.get("id"),
                    "shortname": c.get("shortname"),
                    "fullname": c.get("fullname"),
                    "url": f"{config.base_url}/course/view.php?id={c.get('id')}",
                }
                for c in courses
            ]
            return json.dumps(compact, ensure_ascii=False, indent=2)
        except (MoodleAPIError, Exception) as exc:
            return f"No se pudo consultar el API REST de Moodle ({exc}). Usa la navegación web."

    @tools.action(
        "Pide confirmación explícita al docente en consola antes de guardar/publicar cambios en Moodle o cuando se requiera intervención manual (login/CAPTCHA/2FA)."
    )
    def solicitar_confirmacion_usuario(resumen_accion: str) -> str:
        if auto_confirm or not config.require_confirmation:
            print(f"\n[AUTO-CONFIRM] {resumen_accion}\n")
            return "APROBADO_AUTOMATICAMENTE"
        border = "=" * 72
        print(f"\n{border}")
        print("CONFIRMACIÓN REQUERIDA — AGENTE Moodle")
        print(border)
        print(resumen_accion)
        print(border)
        try:
            answer = input("¿Confirmas continuar con esta acción en Moodle? [s/N]: ").strip().lower()
        except EOFError:
            return "CANCELADO_POR_USUARIO"
        if answer in {"s", "si", "sí", "y", "yes"}:
            return "APROBADO_POR_USUARIO"
        return "CANCELADO_POR_USUARIO"

    return tools


def open_login_session(config: MoodleConfig) -> None:
    """Abre Chrome/Edge con el perfil persistente en la pantalla de login de Moodle."""
    if not config.chrome_executable:
        raise RuntimeError(
            "No se encontró Chrome ni Edge instalado. Define MOODLE_CHROME_PATH en .env."
        )
    config.profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        config.chrome_executable,
        f"--user-data-dir={config.profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        config.login_url,
    ]
    print(f"Abriendo navegador con perfil persistente en: {config.profile_dir}")
    print(f"URL: {config.login_url}")
    print("Inicia sesión en Moodle UNC. Cuando hayas entrado al campus, cierra el navegador o presiona Enter aquí.")
    proc = subprocess.Popen(cmd)
    try:
        input("Presiona Enter cuando hayas iniciado sesión en Moodle (se conservarán las cookies)... ")
    except KeyboardInterrupt:
        pass
    finally:
        if proc.poll() is None:
            print("Puedes cerrar esa ventana del navegador antes de ejecutar comandos automáticos del agente.")


def build_upload_class_task(
    config: MoodleConfig,
    *,
    curso: str,
    seccion: str,
    titulo: str,
    archivos: list[Path],
    descripcion: str = "",
    oculto: bool = False,
) -> str:
    files_text = "\n".join(f"  - {p.resolve()}" for p in archivos)
    recurso = "Archivo (File)" if len(archivos) == 1 else "Carpeta (Folder)"
    visibilidad = "Ocultar en la página del curso (no visible para estudiantes todavía)" if oculto else "Mostrar en la página del curso"
    return (
        f"Ingresa a {config.courses_url} (o {config.base_url}). "
        f"Si tienes disponible `consultar_cursos_moodle_api`, puedes ubicar el enlace directo del curso '{curso}'.\n"
        f"Objetivo: Subir material de clase al curso '{curso}', en la sección/tema '{seccion}'.\n"
        f"Pasos:\n"
        f"1. Abre el curso '{curso}' y activa el 'Modo de edición'.\n"
        f"2. Ubica la sección '{seccion}' (si no existe, créala con ese nombre).\n"
        f"3. Haz clic en 'Añadir una actividad o recurso' y selecciona '{recurso}'.\n"
        f"4. Configura:\n"
        f"   - Nombre: {titulo}\n"
        f"   - Descripción: {descripcion or '(opcional / dejar breve descripción de la clase)'}\n"
        f"   - Visibilidad: {visibilidad}\n"
        f"5. Adjunta exactamente estos archivos locales:\n{files_text}\n"
        f"6. Llama a `solicitar_confirmacion_usuario` resumiendo curso, sección, título, archivo(s) y visibilidad.\n"
        f"7. Solo si el usuario aprueba, haz clic en 'Guardar cambios y regresar al curso' y verifica que el recurso aparezca listado."
    )


def build_upload_exam_task(
    config: MoodleConfig,
    *,
    curso: str,
    seccion: str,
    titulo: str,
    archivo_importacion: Path,
    formato_moodle: str,
    categoria: str | None = None,
    descripcion: str = "",
    tiempo_min: int | None = None,
    intentos: int = 1,
    oculto: bool = True,
    solo_banco: bool = False,
) -> str:
    visibilidad = "Ocultar en la página del curso (borrador docente)" if oculto else "Mostrar en la página del curso"
    pasos_cuestionario = (
        "4. Como se indicó --solo-banco, NO crees todavía la actividad Cuestionario; verifica las preguntas importadas y termina."
        if solo_banco
        else (
            f"4. Regresa a la página principal del curso '{curso}', activa el 'Modo de edición' y ubica la sección '{seccion}'.\n"
            f"5. Haz clic en 'Añadir una actividad o recurso' -> 'Cuestionario' (Quiz).\n"
            f"6. Configura el Cuestionario:\n"
            f"   - Nombre: {titulo}\n"
            f"   - Descripción: {descripcion or 'Evaluación generada y cargada mediante Agente Moodle.'}\n"
            f"   - Límite de tiempo: {f'{tiempo_min} minutos' if tiempo_min else 'Sin límite configurado por defecto'}\n"
            f"   - Intentos permitidos: {intentos}\n"
            f"   - Disponibilidad / Visibilidad: {visibilidad}\n"
            f"7. Llama a `solicitar_confirmacion_usuario` con el resumen completo del examen antes de guardar y añadir las preguntas.\n"
            f"8. Si el usuario aprueba, guarda y muestra el cuestionario, entra en 'Añadir preguntas' -> 'del banco de preguntas', "
            f"selecciona la categoría '{categoria or titulo}' y añade las preguntas importadas. Guarda los cambios."
        )
    )
    return (
        f"Ingresa a {config.courses_url} (o {config.base_url}) y abre el curso '{curso}'.\n"
        f"Objetivo: Importar preguntas al Banco de Preguntas y configurar el examen '{titulo}' en la sección '{seccion}'.\n"
        f"Pasos:\n"
        f"1. Dentro del curso '{curso}', abre 'Más' -> 'Banco de preguntas' -> 'Importar'.\n"
        f"2. Selecciona el formato de archivo: '{formato_moodle}'.\n"
        f"3. Sube el archivo local exacto: {archivo_importacion.resolve()}\n"
        f"   Haz clic en 'Importar', verifica que Moodle reporte las preguntas importadas sin error y pulsa 'Continuar'.\n"
        f"{pasos_cuestionario}"
    )


def build_create_assignment_task(
    config: MoodleConfig,
    *,
    curso: str,
    seccion: str,
    titulo: str,
    descripcion: str = "",
    archivos: list[Path] | None = None,
    fecha_limite: str | None = None,
    oculto: bool = False,
) -> str:
    adjuntos = (
        "\n".join(f"  - {p.resolve()}" for p in archivos)
        if archivos
        else "  (sin archivos adicionales)"
    )
    visibilidad = "Ocultar en la página del curso" if oculto else "Mostrar en la página del curso"
    return (
        f"Ingresa a {config.courses_url} y abre el curso '{curso}'.\n"
        f"Objetivo: Crear una actividad 'Tarea' (Assignment) en la sección '{seccion}'.\n"
        f"Pasos:\n"
        f"1. Activa el 'Modo de edición' y ubica la sección '{seccion}'.\n"
        f"2. Haz clic en 'Añadir una actividad o recurso' -> 'Tarea' (Assignment).\n"
        f"3. Configura:\n"
        f"   - Nombre de la tarea: {titulo}\n"
        f"   - Descripción / consigna: {descripcion or '(completar según el título)'}\n"
        f"   - Fecha de entrega: {fecha_limite or 'Mantener valor por defecto'}\n"
        f"   - Archivos adicionales:\n{adjuntos}\n"
        f"   - Visibilidad: {visibilidad}\n"
        f"4. Llama a `solicitar_confirmacion_usuario` resumiendo todos los datos de la tarea.\n"
        f"5. Solo si el usuario aprueba, haz clic en 'Guardar cambios y regresar al curso' y confirma que aparece en la sección."
    )


def build_free_task(
    config: MoodleConfig,
    *,
    instruccion: str,
    curso: str | None = None,
    archivos: list[Path] | None = None,
) -> str:
    extra = []
    if curso:
        extra.append(f"Curso objetivo: {curso}")
    if archivos:
        lista = "\n".join(f"  - {p.resolve()}" for p in archivos)
        extra.append(f"Archivos locales proporcionados:\n{lista}")
    extra_block = ("\n" + "\n".join(extra) + "\n") if extra else "\n"
    return (
        f"Ingresa a {config.base_url} (plataforma Moodle Moodle).{extra_block}"
        f"Instrucción del docente:\n{instruccion}\n\n"
        f"Recuerda activar 'Modo de edición' cuando modifiques un curso y llamar a "
        f"`solicitar_confirmacion_usuario` antes de guardar/publicar cambios definitivos."
    )


async def run_browser_task(
    config: MoodleConfig,
    task: str,
    *,
    auto_confirm: bool = False,
    max_steps: int | None = None,
) -> Any:
    """Ejecuta una tarea de navegador en Moodle usando browser-use 1.0."""
    from browser_use import Agent

    llm = build_llm(config)
    browser = build_browser(config)
    tools = build_tools(config, auto_confirm=auto_confirm)
    sensitive = config.sensitive_data_payload()

    agent = Agent(
        task=task,
        llm=llm,
        browser=browser,
        tools=tools,
        sensitive_data=sensitive,
        extend_system_message=SYSTEM_PROMPT_Moodle,
    )
    return await agent.run(max_steps=max_steps or config.max_steps)


def run_browser_task_sync(
    config: MoodleConfig,
    task: str,
    *,
    auto_confirm: bool = False,
    max_steps: int | None = None,
) -> Any:
    """Envoltorio síncrono para ejecutar el agente desde CLI."""
    return asyncio.run(
        run_browser_task(
            config,
            task,
            auto_confirm=auto_confirm,
            max_steps=max_steps,
        )
    )
