"""Servidor MCP (Model Context Protocol, stdio) para el Agente Moodle (Moodle).

Expone herramientas de consulta, compilación de exámenes Moodle XML/GIFT y
automatización web segura en https://moodle.example.edu para Antigravity y otros
clientes MCP.

Regla de seguridad en herramientas de escritura (`moodle_subir_clase`,
`moodle_subir_examen`, `moodle_crear_tarea`, `moodle_ejecutar_navegador`):
- Por defecto `ejecutar=False` devuelve el plan exacto (dry-run) para que el
  asistente lo muestre al docente y pida confirmación explícita.
- Solo cuando el usuario apruebe, vuelve a invocar con `ejecutar=True`.
"""

from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from .browser_agent import (
    MATERIAL_DIRS,
    build_create_assignment_task,
    build_free_task,
    build_upload_class_task,
    build_upload_exam_task,
    run_browser_task,
)
from .config import MoodleConfig, load_config
from .moodle_api import MoodleAPIClient, MoodleAPIError
from .moodle_quiz import export_exam

mcp = MCPServer(
    name="moodle-automation",
    instructions=(
        "Servidor MCP del Agente Docente Moodle (https://moodle.example.edu, Moodle). "
        "Las herramientas de escritura en Moodle tienen `ejecutar=False` por defecto (modo plan/dry-run): "
        "muestra siempre el resumen al usuario y obtén confirmación explícita antes de volver a llamar "
        "con `ejecutar=True`. Nunca pidas contraseñas por el chat; las credenciales se configuran "
        "localmente en `.env` o iniciando sesión una vez en el navegador con `python moodle_assistant.py login`."
    ),
)


def _cfg() -> MoodleConfig:
    return load_config(reload_env=True)


def _resolve_files(paths: list[str], workspace: Path) -> list[Path]:
    resolved: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if not p.is_absolute():
            p = workspace / p
        p = p.resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Archivo local no encontrado: {p}")
        resolved.append(p)
    return resolved


async def _run_browser_quiet(config: MoodleConfig, task: str, max_steps: int | None = None) -> str:
    """Ejecuta browser-use redirigiendo cualquier print() accidental a stderr para no romper stdio MCP."""
    with contextlib.redirect_stdout(sys.stderr):
        result = await run_browser_task(
            config,
            task,
            auto_confirm=True,  # La confirmación se hace en el chat antes de invocar con ejecutar=True
            max_steps=max_steps,
        )
    final = getattr(result, "final_result", None)
    text = final() if callable(final) else str(result)
    return text or "Tarea completada sin resumen adicional."


@mcp.tool()
def moodle_estado() -> str:
    """Devuelve el estado de configuración del Agente Moodle (.env, navegador, perfil, LLM y token API)."""
    cfg = _cfg()
    env_exists = (cfg.workspace_root / ".env").is_file()
    llm_info: dict[str, Any]
    try:
        provider, model = cfg.resolve_llm_provider()
        llm_info = {"configurado": True, "proveedor": provider, "modelo": model}
    except Exception as exc:
        llm_info = {"configurado": False, "detalle": str(exc)}

    data = {
        "url_moodle": cfg.base_url,
        "workspace": str(cfg.workspace_root),
        "archivo_env": env_exists,
        "usuario_en_env": bool(cfg.username),
        "clave_en_env": bool(cfg.password),
        "token_moodle_api": bool(cfg.moodle_token),
        "modo_navegador": cfg.browser_mode,
        "navegador_local": cfg.chrome_executable,
        "perfil_persistente": str(cfg.profile_dir),
        "perfil_creado": cfg.profile_dir.exists(),
        "dominios_permitidos": cfg.allowed_domains,
        "llm": llm_info,
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


@mcp.tool()
def moodle_listar_materiales(carpeta: str = "all") -> str:
    """Lista los archivos locales disponibles en guias, diapositivas, examenes, moleculas o notas."""
    cfg = _cfg()
    carpetas = MATERIAL_DIRS if carpeta == "all" else (carpeta,)
    resultado: dict[str, list[dict[str, Any]]] = {}
    for folder in carpetas:
        base = cfg.workspace_root / folder
        if not base.is_dir():
            continue
        items = []
        for p in sorted(base.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                items.append(
                    {
                        "nombre": p.name,
                        "ruta_relativa": f"{folder}/{p.name}",
                        "ruta_absoluta": str(p.resolve()),
                        "tamano_kb": round(p.stat().st_size / 1024, 1),
                    }
                )
        resultado[folder] = items
    return json.dumps(resultado, ensure_ascii=False, indent=2)


@mcp.tool()
def moodle_generar_examen(archivo: str, formato: str = "both", salida: str = "") -> str:
    """Compila y valida un archivo YAML o JSON de examen a Moodle XML y/o GIFT listo para importar en Moodle."""
    cfg = _cfg()
    src = Path(archivo)
    if not src.is_absolute():
        src = cfg.workspace_root / src
    out_dir = Path(salida) if salida.strip() else None
    summary = export_exam(src, output_dir=out_dir, fmt=formato)
    return json.dumps(
        {
            "ok": True,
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


@mcp.tool()
def moodle_api_cursos() -> str:
    """Consulta el sitio y los cursos inscritos en Moodle mediante Moodle Web Services REST API (requiere MOODLE_API_TOKEN en .env)."""
    cfg = _cfg()
    try:
        client = MoodleAPIClient.from_config(cfg)
        info = client.get_site_info()
        courses = client.get_user_courses(userid=int(info["userid"]))
        return json.dumps(
            {
                "sitio": info.get("sitename"),
                "usuario": info.get("fullname"),
                "userid": info.get("userid"),
                "version_moodle": info.get("release", info.get("version")),
                "cursos": [
                    {
                        "id": c.get("id"),
                        "shortname": c.get("shortname"),
                        "fullname": c.get("fullname"),
                        "url": f"{cfg.base_url}/course/view.php?id={c.get('id')}",
                    }
                    for c in courses
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    except (MoodleAPIError, Exception) as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2)


@mcp.tool()
def moodle_api_contenidos_curso(course_id: int) -> str:
    """Consulta secciones, módulos, tareas y cuestionarios de un curso específico en Moodle vía API REST."""
    cfg = _cfg()
    try:
        client = MoodleAPIClient.from_config(cfg)
        contents = client.get_course_contents(course_id)
        secciones = [
            {
                "section": s.get("section"),
                "name": s.get("name"),
                "modules": [
                    {
                        "id": m.get("id"),
                        "name": m.get("name"),
                        "modname": m.get("modname"),
                        "url": m.get("url"),
                        "visible": m.get("visible"),
                    }
                    for m in s.get("modules", [])
                ],
            }
            for s in contents
        ]
        return json.dumps({"course_id": course_id, "secciones": secciones}, ensure_ascii=False, indent=2)
    except (MoodleAPIError, Exception) as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2)


@mcp.tool()
async def moodle_subir_clase(
    curso: str,
    seccion: str,
    titulo: str,
    archivos: list[str],
    descripcion: str = "",
    oculto: bool = False,
    ejecutar: bool = False,
) -> str:
    """Sube uno o varios archivos de clase (PDF, PPTX, DOCX, HTML) a una sección de un curso en Moodle.
    Usa ejecutar=False primero para obtener el plan y confirmar con el usuario antes de subir."""
    cfg = _cfg()
    paths = _resolve_files(archivos, cfg.workspace_root)
    task = build_upload_class_task(
        cfg,
        curso=curso,
        seccion=seccion,
        titulo=titulo,
        archivos=paths,
        descripcion=descripcion,
        oculto=oculto,
    )
    if not ejecutar:
        return json.dumps(
            {
                "modo": "DRY_RUN",
                "requiere_confirmacion": True,
                "resumen": {
                    "curso": curso,
                    "seccion": seccion,
                    "titulo": titulo,
                    "archivos": [str(p) for p in paths],
                    "oculto": oculto,
                },
                "plan_navegador": task,
            },
            ensure_ascii=False,
            indent=2,
        )
    return await _run_browser_quiet(cfg, task)


@mcp.tool()
async def moodle_subir_examen(
    curso: str,
    seccion: str,
    examen: str,
    titulo: str = "",
    formato: str = "xml",
    descripcion: str = "",
    tiempo_min: int = 0,
    intentos: int = 1,
    solo_banco: bool = False,
    publicar_visible: bool = False,
    ejecutar: bool = False,
) -> str:
    """Compila (si es YAML/JSON) e importa un examen al Banco de Preguntas y crea el Cuestionario en Moodle.
    Usa ejecutar=False primero para validar y confirmar con el usuario."""
    cfg = _cfg()
    src = Path(examen)
    if not src.is_absolute():
        src = cfg.workspace_root / src
    src = src.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Archivo de examen no encontrado: {src}")

    suffix = src.suffix.lower()
    categoria: str | None = None
    titulo_final = titulo.strip()
    if suffix in {".yaml", ".yml", ".json"}:
        fmt = "gift" if formato == "gift" else "xml"
        summary = export_exam(src, fmt=fmt)
        import_file = summary.gift_path if fmt == "gift" else summary.xml_path
        assert import_file is not None
        formato_moodle = "Formato GIFT" if fmt == "gift" else "Formato Moodle XML"
        categoria = summary.categoria
        titulo_final = titulo_final or summary.titulo
        meta_examen: dict[str, Any] = {
            "total_preguntas": summary.total_preguntas,
            "puntuacion_total": summary.puntuacion_total,
            "archivo_compilado": str(import_file),
            "categoria": categoria,
        }
    elif suffix == ".xml":
        import_file = src
        formato_moodle = "Formato Moodle XML"
        titulo_final = titulo_final or src.stem
        meta_examen = {"archivo_compilado": str(import_file)}
    elif suffix in {".gift", ".txt"}:
        import_file = src
        formato_moodle = "Formato GIFT"
        titulo_final = titulo_final or src.stem
        meta_examen = {"archivo_compilado": str(import_file)}
    else:
        raise ValueError(f"Extensión '{suffix}' no soportada. Usa .yaml, .json, .xml o .gift.")

    task = build_upload_exam_task(
        cfg,
        curso=curso,
        seccion=seccion,
        titulo=titulo_final,
        archivo_importacion=import_file,
        formato_moodle=formato_moodle,
        categoria=categoria,
        descripcion=descripcion,
        tiempo_min=tiempo_min if tiempo_min > 0 else None,
        intentos=intentos,
        oculto=not publicar_visible,
        solo_banco=solo_banco,
    )
    if not ejecutar:
        return json.dumps(
            {
                "modo": "DRY_RUN",
                "requiere_confirmacion": True,
                "resumen": {
                    "curso": curso,
                    "seccion": seccion,
                    "titulo": titulo_final,
                    "formato_moodle": formato_moodle,
                    "tiempo_min": tiempo_min or None,
                    "intentos": intentos,
                    "solo_banco": solo_banco,
                    "oculto": not publicar_visible,
                    **meta_examen,
                },
                "plan_navegador": task,
            },
            ensure_ascii=False,
            indent=2,
        )
    return await _run_browser_quiet(cfg, task)


@mcp.tool()
async def moodle_crear_tarea(
    curso: str,
    seccion: str,
    titulo: str,
    descripcion: str = "",
    archivos: list[str] | None = None,
    fecha_limite: str = "",
    oculto: bool = False,
    ejecutar: bool = False,
) -> str:
    """Crea una actividad Tarea (Assignment) en una sección de un curso en Moodle.
    Usa ejecutar=False primero para mostrar el plan al usuario y confirmar."""
    cfg = _cfg()
    paths = _resolve_files(archivos or [], cfg.workspace_root)
    task = build_create_assignment_task(
        cfg,
        curso=curso,
        seccion=seccion,
        titulo=titulo,
        descripcion=descripcion,
        archivos=paths,
        fecha_limite=fecha_limite.strip() or None,
        oculto=oculto,
    )
    if not ejecutar:
        return json.dumps(
            {
                "modo": "DRY_RUN",
                "requiere_confirmacion": True,
                "resumen": {
                    "curso": curso,
                    "seccion": seccion,
                    "titulo": titulo,
                    "fecha_limite": fecha_limite or None,
                    "archivos": [str(p) for p in paths],
                    "oculto": oculto,
                },
                "plan_navegador": task,
            },
            ensure_ascii=False,
            indent=2,
        )
    return await _run_browser_quiet(cfg, task)


@mcp.tool()
async def moodle_ejecutar_navegador(
    instruccion: str,
    curso: str = "",
    archivos: list[str] | None = None,
    ejecutar: bool = False,
) -> str:
    """Ejecuta una instrucción libre en el navegador dentro de https://moodle.example.edu.
    Usa ejecutar=False primero para mostrar el plan al usuario y confirmar."""
    cfg = _cfg()
    paths = _resolve_files(archivos or [], cfg.workspace_root)
    task = build_free_task(
        cfg,
        instruccion=instruccion,
        curso=curso.strip() or None,
        archivos=paths,
    )
    if not ejecutar:
        return json.dumps(
            {
                "modo": "DRY_RUN",
                "requiere_confirmacion": True,
                "plan_navegador": task,
            },
            ensure_ascii=False,
            indent=2,
        )
    return await _run_browser_quiet(cfg, task)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
