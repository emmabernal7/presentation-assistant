"""Interfaz de línea de comandos (CLI) para el Agente Moodle (Moodle)."""

from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import sys
from pathlib import Path

from .browser_agent import (
    build_create_assignment_task,
    build_free_task,
    build_upload_class_task,
    build_upload_exam_task,
    open_login_session,
    run_browser_task_sync,
)
from .config import MoodleConfig, load_config
from .moodle_api import MoodleAPIClient, MoodleAPIError, fetch_mobile_token
from .moodle_quiz import export_exam


def _resolve_existing_files(paths: list[str], workspace: Path) -> list[Path]:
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


def cmd_doctor(config: MoodleConfig) -> int:
    print("=== Diagnóstico del Agente Moodle ===")
    print(f"Workspace          : {config.workspace_root}")
    print(f"URL Moodle          : {config.base_url}")
    print(f"Modo navegador     : {config.browser_mode}")
    print(f"Navegador local    : {config.chrome_executable or 'NO DETECTADO'}")
    print(f"Perfil persistente : {config.profile_dir} ({'existe' if config.profile_dir.exists() else 'se creará al iniciar'})")
    print(f"Dominios permitidos: {', '.join(config.allowed_domains)}")
    print(f"Confirmación previa: {'ACTIVADA' if config.require_confirmation else 'desactivada'}")
    print(f"Usuario .env       : {'configurado' if config.username else 'no definido (login manual o perfil guardado)'}")
    print(f"Token Moodle API   : {'configurado' if config.moodle_token else 'no definido (opcional)'}")

    try:
        provider, model = config.resolve_llm_provider()
        print(f"LLM activo         : {provider} ({model})")
    except Exception as exc:
        print(f"LLM activo         : PENDIENTE — {exc}")

    env_file = config.workspace_root / ".env"
    print(f"Archivo .env       : {'OK' if env_file.is_file() else 'NO EXISTE (copia .env.example -> .env)'}")

    print("\n--- Dependencias y herramientas ---")
    for mod in ("browser_use", "lxml", "yaml", "requests", "dotenv"):
        try:
            __import__(mod)
            print(f"  [OK] Python: {mod}")
        except ImportError:
            print(f"  [FALTA] Python: {mod}")

    for bin_name in ("browser-use", "node", "npx", "git"):
        found = shutil.which(bin_name)
        print(f"  [{'OK' if found else 'FALTA'}] CLI: {bin_name}" + (f" ({found})" if found else ""))

    print("\n--- Repositorios en ./repos/ ---")
    repos_dir = config.workspace_root / "repos"
    if repos_dir.is_dir():
        for d in sorted(p.name for p in repos_dir.iterdir() if p.is_dir()):
            print(f"  - repos/{d}")

    print("\n--- Skills instaladas en ./.agents/skills/ ---")
    skills_dir = config.workspace_root / ".agents" / "skills"
    if skills_dir.is_dir():
        for d in sorted(p.name for p in skills_dir.iterdir() if p.is_dir()):
            print(f"  - .agents/skills/{d}")
    return 0


def cmd_login(config: MoodleConfig) -> int:
    open_login_session(config)
    return 0


def cmd_generar_examen(config: MoodleConfig, args: argparse.Namespace) -> int:
    src = Path(args.archivo)
    if not src.is_absolute():
        src = config.workspace_root / src
    summary = export_exam(src, output_dir=args.salida, fmt=args.formato)
    print("=== Examen Moodle generado correctamente ===")
    print(f"Título          : {summary.titulo}")
    print(f"Categoría       : {summary.categoria}")
    print(f"Preguntas       : {summary.total_preguntas}")
    print(f"Puntuación total: {summary.puntuacion_total:g}")
    if summary.xml_path:
        print(f"Moodle XML      : {summary.xml_path}")
    if summary.gift_path:
        print(f"Moodle GIFT     : {summary.gift_path}")
    return 0


def _upsert_env_value(env_path: Path, key: str, value: str) -> None:
    if env_path.is_file():
        content = env_path.read_text(encoding="utf-8")
    else:
        example = env_path.parent / ".env.example"
        content = example.read_text(encoding="utf-8") if example.is_file() else ""
    pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
    line = f"{key}={value}"
    if pattern.search(content):
        content = pattern.sub(line, content, count=1)
    else:
        content = content.rstrip("\n") + f"\n{line}\n"
    env_path.write_text(content, encoding="utf-8")


def cmd_obtener_token(config: MoodleConfig, args: argparse.Namespace) -> int:
    user = config.username or input("Usuario de Moodle (ej. correo o cédula): ").strip()
    pwd = config.password or getpass.getpass("Contraseña de Moodle (no se mostrará en pantalla): ")
    if not user or not pwd:
        print("[ERROR] Debes indicar usuario y contraseña.", file=sys.stderr)
        return 1
    try:
        data = fetch_mobile_token(config.base_url, user, pwd, service=args.servicio)
    except (MoodleAPIError, Exception) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        print(
            "Sugerencia: si Moodle deshabilita /login/token.php, inicia sesión en la web "
            "(python moodle_assistant.py login) y revisa Preferencias -> Claves de seguridad, o usa el "
            "agente de navegador directamente sin token.",
            file=sys.stderr,
        )
        return 1

    token = str(data["token"])
    env_path = config.workspace_root / ".env"
    if args.guardar:
        _upsert_env_value(env_path, "MOODLE_API_TOKEN", token)
        print(f"[OK] Token obtenido y guardado en {env_path} bajo MOODLE_API_TOKEN.")
    else:
        masked = token[:4] + "..." + token[-4:] if len(token) > 8 else "****"
        print(f"[OK] Token obtenido ({masked}). Ejecuta con --guardar para escribirlo en .env.")
    return 0


def cmd_mcp() -> int:
    from .mcp_server import main as mcp_main

    mcp_main()
    return 0


def cmd_api_check(config: MoodleConfig, args: argparse.Namespace) -> int:
    try:
        client = MoodleAPIClient.from_config(config)
        info = client.get_site_info()
        print("=== Conexión Moodle Web Services OK ===")
        print(f"Sitio   : {info.get('sitename')}")
        print(f"Usuario : {info.get('fullname')} (id={info.get('userid')})")
        print(f"Versión : {info.get('release', info.get('version'))}")
        courses = client.get_user_courses(userid=int(info["userid"]))
        print(f"\nCursos inscritos ({len(courses)}):")
        for c in courses:
            print(f"  - [{c.get('id')}] {c.get('shortname')} | {c.get('fullname')}")
        if args.curso_id:
            contents = client.get_course_contents(args.curso_id)
            print(f"\nSecciones del curso {args.curso_id}:")
            for sec in contents:
                print(f"  * Sección {sec.get('section')}: {sec.get('name')} ({len(sec.get('modules', []))} ítems)")
        return 0
    except (MoodleAPIError, Exception) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


def _print_agent_result(result: object) -> None:
    final = getattr(result, "final_result", None)
    text = final() if callable(final) else str(result)
    print("\n=== Resultado del Agente Moodle ===")
    print(text or "(Sin resumen textual devuelto por el agente)")


def cmd_subir_clase(config: MoodleConfig, args: argparse.Namespace) -> int:
    archivos = _resolve_existing_files(args.archivo, config.workspace_root)
    task = build_upload_class_task(
        config,
        curso=args.curso,
        seccion=args.seccion,
        titulo=args.titulo,
        archivos=archivos,
        descripcion=args.descripcion or "",
        oculto=args.oculto,
    )
    if args.dry_run:
        print("=== DRY-RUN (Prompt que ejecutará el agente) ===\n")
        print(task)
        return 0
    result = run_browser_task_sync(
        config, task, auto_confirm=args.auto_confirm, max_steps=args.max_steps
    )
    _print_agent_result(result)
    return 0


def cmd_subir_examen(config: MoodleConfig, args: argparse.Namespace) -> int:
    src = Path(args.examen)
    if not src.is_absolute():
        src = config.workspace_root / src
    src = src.resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Archivo de examen no encontrado: {src}")

    suffix = src.suffix.lower()
    categoria: str | None = None
    titulo = args.titulo

    if suffix in {".yaml", ".yml", ".json"}:
        fmt = "gift" if args.formato == "gift" else "xml"
        summary = export_exam(src, fmt=fmt)
        import_file = summary.gift_path if fmt == "gift" else summary.xml_path
        assert import_file is not None
        formato_moodle = "Formato GIFT" if fmt == "gift" else "Formato Moodle XML"
        categoria = summary.categoria
        titulo = titulo or summary.titulo
        print(
            f"[OK] Examen compilado ({summary.total_preguntas} preguntas, "
            f"{summary.puntuacion_total:g} pts) -> {import_file}"
        )
    elif suffix == ".xml":
        import_file = src
        formato_moodle = "Formato Moodle XML"
        titulo = titulo or src.stem
    elif suffix in {".gift", ".txt"}:
        import_file = src
        formato_moodle = "Formato GIFT"
        titulo = titulo or src.stem
    else:
        raise ValueError(
            f"Extensión '{suffix}' no soportada para examen. Usa .yaml, .json, .xml o .gift."
        )

    task = build_upload_exam_task(
        config,
        curso=args.curso,
        seccion=args.seccion,
        titulo=titulo,
        archivo_importacion=import_file,
        formato_moodle=formato_moodle,
        categoria=categoria,
        descripcion=args.descripcion or "",
        tiempo_min=args.tiempo_min,
        intentos=args.intentos,
        oculto=not args.publicar_visible,
        solo_banco=args.solo_banco,
    )
    if args.dry_run:
        print("=== DRY-RUN (Prompt que ejecutará el agente) ===\n")
        print(task)
        return 0
    result = run_browser_task_sync(
        config, task, auto_confirm=args.auto_confirm, max_steps=args.max_steps
    )
    _print_agent_result(result)
    return 0


def cmd_crear_tarea(config: MoodleConfig, args: argparse.Namespace) -> int:
    archivos = _resolve_existing_files(args.archivo or [], config.workspace_root)
    task = build_create_assignment_task(
        config,
        curso=args.curso,
        seccion=args.seccion,
        titulo=args.titulo,
        descripcion=args.descripcion or "",
        archivos=archivos,
        fecha_limite=args.fecha_limite,
        oculto=args.oculto,
    )
    if args.dry_run:
        print("=== DRY-RUN (Prompt que ejecutará el agente) ===\n")
        print(task)
        return 0
    result = run_browser_task_sync(
        config, task, auto_confirm=args.auto_confirm, max_steps=args.max_steps
    )
    _print_agent_result(result)
    return 0


def cmd_ejecutar(config: MoodleConfig, args: argparse.Namespace) -> int:
    archivos = _resolve_existing_files(args.archivos or [], config.workspace_root)
    task = build_free_task(
        config,
        instruccion=args.instruccion,
        curso=args.curso,
        archivos=archivos,
    )
    if args.dry_run:
        print("=== DRY-RUN (Prompt que ejecutará el agente) ===\n")
        print(task)
        return 0
    result = run_browser_task_sync(
        config, task, auto_confirm=args.auto_confirm, max_steps=args.max_steps
    )
    _print_agent_result(result)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="moodle_assistant.py",
        description="Agente docente autónomo para Moodle (https://moodle.example.edu — Moodle).",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("doctor", help="Verifica entorno, navegador, .env, repositorios y skills.")
    sub.add_parser("login", help="Abre Moodle en un perfil persistente para iniciar sesión manualmente.")

    p_gen = sub.add_parser("generar-examen", help="Compila un examen YAML/JSON a Moodle XML y/o GIFT.")
    p_gen.add_argument("archivo", help="Ruta al archivo .yaml o .json del examen.")
    p_gen.add_argument("--formato", choices=("xml", "gift", "both"), default="xml", help="Formato de salida.")
    p_gen.add_argument("--salida", help="Carpeta de salida (por defecto junto al archivo fuente).")

    p_api = sub.add_parser("api-check", help="Prueba la conexión REST con MOODLE_API_TOKEN.")
    p_api.add_argument("--curso-id", type=int, help="ID de curso opcional para listar sus secciones.")

    p_tok = sub.add_parser(
        "obtener-token",
        help="Solicita un token Moodle Web Services localmente (sin exponer tu clave al chat).",
    )
    p_tok.add_argument("--servicio", default="moodle_mobile_app", help="Nombre corto del servicio web Moodle.")
    p_tok.add_argument("--guardar", action="store_true", help="Guarda MOODLE_API_TOKEN automáticamente en .env.")

    sub.add_parser("mcp", help="Inicia el servidor MCP (stdio) de Moodle.")

    def _add_common_agent_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--dry-run", action="store_true", help="Muestra el plan sin abrir el navegador.")
        p.add_argument("--auto-confirm", action="store_true", help="Omite la pausa de confirmación en consola.")
        p.add_argument("--max-steps", type=int, default=None, help="Límite de pasos del agente de navegador.")

    p_cls = sub.add_parser("subir-clase", help="Sube guías/diapositivas/archivos de clase a una sección de Moodle.")
    p_cls.add_argument("--curso", required=True, help="Nombre o código del curso en Moodle.")
    p_cls.add_argument("--seccion", required=True, help="Nombre de la sección/tema destino.")
    p_cls.add_argument("--titulo", required=True, help="Título del recurso en Moodle.")
    p_cls.add_argument("--archivo", action="append", required=True, help="Archivo local a subir (puede repetirse).")
    p_cls.add_argument("--descripcion", help="Descripción opcional del material.")
    p_cls.add_argument("--oculto", action="store_true", help="Subir inicialmente oculto para estudiantes.")
    _add_common_agent_flags(p_cls)

    p_ex = sub.add_parser("subir-examen", help="Importa un examen (YAML/JSON/XML/GIFT) y crea el Cuestionario en Moodle.")
    p_ex.add_argument("--curso", required=True, help="Nombre o código del curso en Moodle.")
    p_ex.add_argument("--seccion", required=True, help="Nombre de la sección/tema donde crear el Cuestionario.")
    p_ex.add_argument("--examen", required=True, help="Ruta a .yaml, .json, .xml o .gift.")
    p_ex.add_argument("--titulo", help="Título del Cuestionario (si se omite, se toma del YAML).")
    p_ex.add_argument("--formato", choices=("xml", "gift"), default="xml", help="Formato al compilar desde YAML/JSON.")
    p_ex.add_argument("--descripcion", help="Descripción o instrucciones del examen.")
    p_ex.add_argument("--tiempo-min", type=int, help="Límite de tiempo en minutos.")
    p_ex.add_argument("--intentos", type=int, default=1, help="Intentos permitidos (por defecto 1).")
    p_ex.add_argument("--solo-banco", action="store_true", help="Solo importar preguntas al Banco de Preguntas sin crear Cuestionario.")
    p_ex.add_argument("--publicar-visible", action="store_true", help="Dejar el Cuestionario visible (por defecto se crea oculto por seguridad).")
    _add_common_agent_flags(p_ex)

    p_tar = sub.add_parser("crear-tarea", help="Crea una actividad Tarea (Assignment) en una sección de Moodle.")
    p_tar.add_argument("--curso", required=True, help="Nombre o código del curso.")
    p_tar.add_argument("--seccion", required=True, help="Nombre de la sección/tema.")
    p_tar.add_argument("--titulo", required=True, help="Título de la tarea.")
    p_tar.add_argument("--descripcion", help="Consigna o instrucciones de la tarea.")
    p_tar.add_argument("--archivo", action="append", help="Archivo adjunto opcional (puede repetirse).")
    p_tar.add_argument("--fecha-limite", help="Fecha límite en lenguaje natural (ej. '2026-12-05 23:59').")
    p_tar.add_argument("--oculto", action="store_true", help="Crear la tarea oculta para estudiantes.")
    _add_common_agent_flags(p_tar)

    p_run = sub.add_parser("ejecutar", help="Ejecuta cualquier instrucción libre en lenguaje natural dentro de Moodle.")
    p_run.add_argument("instruccion", help="Qué quieres que haga el agente en Moodle.")
    p_run.add_argument("--curso", help="Curso objetivo opcional.")
    p_run.add_argument("--archivos", nargs="*", help="Archivos locales que el agente puede necesitar subir.")
    _add_common_agent_flags(p_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Asegurar salida UTF-8 limpia en consolas Windows
    if os.name == "nt" and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config()

    dispatch = {
        "doctor": lambda: cmd_doctor(config),
        "login": lambda: cmd_login(config),
        "generar-examen": lambda: cmd_generar_examen(config, args),
        "api-check": lambda: cmd_api_check(config, args),
        "obtener-token": lambda: cmd_obtener_token(config, args),
        "mcp": lambda: cmd_mcp(),
        "subir-clase": lambda: cmd_subir_clase(config, args),
        "subir-examen": lambda: cmd_subir_examen(config, args),
        "crear-tarea": lambda: cmd_crear_tarea(config, args),
        "ejecutar": lambda: cmd_ejecutar(config, args),
    }
    return dispatch[args.comando]()


if __name__ == "__main__":
    raise SystemExit(main())
