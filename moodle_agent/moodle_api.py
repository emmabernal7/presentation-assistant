"""Cliente ligero para Moodle Web Services REST API en Moodle."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import requests

from .config import MoodleConfig


class MoodleAPIError(RuntimeError):
    """Error devuelto por Moodle Web Services REST API."""


def fetch_mobile_token(
    base_url: str,
    username: str,
    password: str,
    service: str = "moodle_mobile_app",
    timeout: int = 30,
) -> dict[str, Any]:
    """Solicita un token de Moodle Web Services vía /login/token.php (si el servidor lo habilita)."""
    endpoint = f"{base_url.rstrip('/')}/login/token.php"
    resp = requests.post(
        endpoint,
        data={"username": username, "password": password, "service": service},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    if "error" in data or not data.get("token"):
        msg = data.get("error") or data.get("errorcode") or "Moodle no devolvió un token."
        raise MoodleAPIError(f"No se pudo obtener token ({service}): {msg}")
    return data


class MoodleAPIClient:
    """Interactúa con los endpoints REST oficiales de Moodle cuando hay token activo."""

    def __init__(self, base_url: str, token: str, timeout: int = 30) -> None:
        if not token:
            raise MoodleAPIError(
                "MOODLE_API_TOKEN no está configurado en .env. "
                "Obtén un token en Moodle -> Preferencias -> Claves de seguridad (si el servidor lo habilita)."
            )
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.rest_endpoint = f"{self.base_url}/webservice/rest/server.php"
        self.upload_endpoint = f"{self.base_url}/webservice/upload.php"

    @classmethod
    def from_config(cls, config: MoodleConfig) -> MoodleAPIClient:
        return cls(base_url=config.base_url, token=config.moodle_token or "")

    def call(self, wsfunction: str, **params: Any) -> Any:
        payload: dict[str, Any] = {
            "wstoken": self.token,
            "wsfunction": wsfunction,
            "moodlewsrestformat": "json",
        }
        payload.update(self._flatten_params(params))
        resp = requests.post(self.rest_endpoint, data=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and ("exception" in data or "errorcode" in data):
            code = data.get("errorcode", "unknown")
            msg = data.get("message", "Error sin detalle")
            raise MoodleAPIError(f"Moodle API [{wsfunction}] falló ({code}): {msg}")
        return data

    def _flatten_params(self, data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
        flat: dict[str, Any] = {}
        for key, value in data.items():
            full_key = f"{prefix}[{key}]" if prefix else key
            if isinstance(value, dict):
                flat.update(self._flatten_params(value, full_key))
            elif isinstance(value, (list, tuple)):
                for idx, item in enumerate(value):
                    item_key = f"{full_key}[{idx}]"
                    if isinstance(item, dict):
                        flat.update(self._flatten_params(item, item_key))
                    else:
                        flat[item_key] = item
            elif value is not None:
                flat[full_key] = value
        return flat

    def get_site_info(self) -> dict[str, Any]:
        return self.call("core_webservice_get_site_info")

    def get_user_courses(self, userid: int | None = None) -> list[dict[str, Any]]:
        if userid is None:
            info = self.get_site_info()
            userid = int(info["userid"])
        return self.call("core_enrol_get_users_courses", userid=userid)

    def get_course_contents(self, course_id: int) -> list[dict[str, Any]]:
        return self.call("core_course_get_contents", courseid=course_id)

    def get_assignments(self, course_ids: list[int] | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if course_ids:
            params["courseids"] = course_ids
        return self.call("mod_assign_get_assignments", **params)

    def get_quizzes(self, course_ids: list[int] | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if course_ids:
            params["courseids"] = course_ids
        return self.call("mod_quiz_get_quizzes_by_courses", **params)

    def find_course_by_name(self, query: str) -> list[dict[str, Any]]:
        needle = query.strip().lower()
        courses = self.get_user_courses()
        return [
            c
            for c in courses
            if needle in str(c.get("fullname", "")).lower()
            or needle in str(c.get("shortname", "")).lower()
        ]

    def upload_draft_file(self, file_path: str | Path, itemid: int = 0) -> Any:
        """Sube un archivo al área de borrador del usuario vía webservice/upload.php."""
        path = Path(file_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Archivo no encontrado: {path}")
        with path.open("rb") as fh:
            resp = requests.post(
                self.upload_endpoint,
                data={"token": self.token, "itemid": itemid},
                files={"file_1": (path.name, fh)},
                timeout=max(self.timeout, 120),
            )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and ("error" in data or "exception" in data):
            raise MoodleAPIError(f"Error al subir archivo por API: {data}")
        return data
