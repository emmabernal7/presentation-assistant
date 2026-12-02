"""Configuración segura del Agente Moodle desde variables de entorno (.env)."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def _detect_chrome_executable() -> str | None:
    """Detecta Chrome o Edge instalados en Windows/Linux/macOS para uso local."""
    candidates = [
        os.getenv("MOODLE_CHROME_PATH"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chrome"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    return None


@dataclass
class MoodleConfig:
    """Parámetros de ejecución para el agente Moodle."""

    workspace_root: Path = WORKSPACE_ROOT
    base_url: str = "https://moodle.example.edu"
    username: str | None = None
    password: str | None = None
    moodle_token: str | None = None
    llm_provider: str = "auto"
    llm_model: str | None = None
    openai_base_url: str | None = None
    browser_mode: str = "chromium"  # chromium | chrome | cdp | cloud
    cdp_url: str | None = None
    chrome_executable: str | None = None
    profile_dir: Path = field(default_factory=lambda: WORKSPACE_ROOT / "moodle_profile")
    headless: bool = False
    allowed_domains: list[str] = field(default_factory=list)
    require_confirmation: bool = True
    max_steps: int = 60

    @property
    def host(self) -> str:
        parsed = urlparse(self.base_url)
        return parsed.hostname or "moodle.example.edu"

    @property
    def login_url(self) -> str:
        return f"{self.base_url}/login/index.php"

    @property
    def courses_url(self) -> str:
        return f"{self.base_url}/my/courses.php"

    def resolve_llm_provider(self) -> tuple[str, str]:
        """Resuelve el proveedor LLM y el modelo a usar según .env."""
        provider = (self.llm_provider or "auto").strip().lower()
        if provider == "auto":
            if os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
                provider = "google"
            elif os.getenv("OPENAI_API_KEY"):
                provider = "openai"
            elif os.getenv("ANTHROPIC_API_KEY"):
                provider = "anthropic"
            elif os.getenv("BROWSER_USE_API_KEY"):
                provider = "browser-use"
            else:
                raise RuntimeError(
                    "No se encontró ninguna API key de LLM en .env. "
                    "Configura GOOGLE_API_KEY (o GEMINI_API_KEY), OPENAI_API_KEY, "
                    "ANTHROPIC_API_KEY o BROWSER_USE_API_KEY en tu archivo .env."
                )

        default_models = {
            "google": "gemini-2.5-flash",
            "openai": "gpt-4.1-mini",
            "anthropic": "claude-sonnet-4-5",
            "browser-use": "bu-4.0",
        }
        if provider not in default_models:
            raise ValueError(
                f"MOODLE_LLM_PROVIDER='{provider}' no soportado. "
                f"Usa uno de: auto, {', '.join(default_models)}."
            )

        model = (self.llm_model or "").strip() or default_models[provider]
        return provider, model

    def sensitive_data_payload(self) -> dict[str, dict[str, str]] | None:
        """Devuelve credenciales en el formato seguro de browser-use (restringidas al origen Moodle)."""
        secrets: dict[str, str] = {}
        if self.username:
            secrets["moodle_username"] = self.username
        if self.password:
            secrets["moodle_password"] = self.password
        if not secrets:
            return None
        origin = f"{urlparse(self.base_url).scheme or 'https'}://{self.host}"
        return {origin: secrets}


def load_config(env_path: Path | str | None = None, *, reload_env: bool = False) -> MoodleConfig:
    """Carga la configuración desde .env y variables de entorno del sistema."""
    env_file = Path(env_path) if env_path else WORKSPACE_ROOT / ".env"
    if env_file.is_file():
        load_dotenv(env_file, override=reload_env)

    base_url = (os.getenv("MOODLE_URL") or "https://moodle.example.edu").strip().rstrip("/")
    parsed_host = urlparse(base_url).hostname or "moodle.example.edu"

    extra_domains_raw = os.getenv("MOODLE_EXTRA_DOMAINS") or ""
    extra_domains = [d.strip() for d in extra_domains_raw.split(",") if d.strip()]
    allowed_domains = [parsed_host, *extra_domains]

    profile_raw = os.getenv("MOODLE_PROFILE_DIR")
    profile_dir = Path(profile_raw) if profile_raw else WORKSPACE_ROOT / "moodle_profile"
    if not profile_dir.is_absolute():
        profile_dir = WORKSPACE_ROOT / profile_dir

    max_steps_raw = os.getenv("MOODLE_MAX_STEPS")
    max_steps = int(max_steps_raw) if (max_steps_raw and max_steps_raw.isdigit()) else 60

    return MoodleConfig(
        workspace_root=WORKSPACE_ROOT,
        base_url=base_url,
        username=(os.getenv("MOODLE_USERNAME") or "").strip() or None,
        password=os.getenv("MOODLE_PASSWORD") or None,
        moodle_token=(os.getenv("MOODLE_API_TOKEN") or "").strip() or None,
        llm_provider=(os.getenv("MOODLE_LLM_PROVIDER") or "auto").strip().lower(),
        llm_model=(os.getenv("MOODLE_LLM_MODEL") or "").strip() or None,
        openai_base_url=(os.getenv("MOODLE_OPENAI_BASE_URL") or "").strip() or None,
        browser_mode=(os.getenv("MOODLE_BROWSER_MODE") or "chromium").strip().lower(),
        cdp_url=(os.getenv("MOODLE_CDP_URL") or "").strip() or None,
        chrome_executable=_detect_chrome_executable(),
        profile_dir=profile_dir,
        headless=_parse_bool(os.getenv("MOODLE_HEADLESS"), default=False),
        allowed_domains=allowed_domains,
        require_confirmation=_parse_bool(os.getenv("MOODLE_CONFIRM_BEFORE_PUBLISH"), default=True),
        max_steps=max_steps,
    )
