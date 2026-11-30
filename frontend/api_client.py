"""Central HTTP client for the TechZone REST API."""

import logging
import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

logger = logging.getLogger(__name__)
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
DEFAULT_TIMEOUT_SECONDS = 10


class ApiClientError(Exception):
    """A request failed with a user-facing explanation."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _error_message(payload: Any) -> str:
    if isinstance(payload, dict):
        if "detail" in payload:
            return str(payload["detail"])
        parts = [f"{key}: {_error_message(value)}" for key, value in payload.items()]
        return " · ".join(parts)
    if isinstance(payload, list):
        return " · ".join(_error_message(item) for item in payload)
    return str(payload)


def _request(
    method: str, endpoint: str, timeout: int = DEFAULT_TIMEOUT_SECONDS,
    *, token: str = "", **kwargs: Any,
) -> Any:
    """Send an HTTP request and return the parsed JSON payload."""
    url = f"{BACKEND_URL}{endpoint}"
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.request(method, url, timeout=(4, timeout), headers=headers, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else {}
    except requests.exceptions.Timeout as exc:
        raise ApiClientError("Máy chủ phản hồi quá lâu. Hãy kiểm tra kết quả trước khi thử gửi lại.") from exc
    except requests.exceptions.ConnectionError as exc:
        raise ApiClientError("Không kết nối được với backend. Vui lòng kiểm tra máy chủ Django.") from exc
    except requests.exceptions.HTTPError as exc:
        failed = exc.response
        if failed is None:
            raise ApiClientError("Máy chủ trả về lỗi HTTP.") from exc
        status = failed.status_code
        logger.warning("HTTP %s | %s %s", status, method, endpoint)
        try:
            details = _error_message(failed.json())
        except ValueError:
            details = ""
        raise ApiClientError(details or f"Máy chủ trả lỗi HTTP {status}.", status) from exc
    except requests.exceptions.JSONDecodeError as exc:
        raise ApiClientError("Phản hồi máy chủ không đúng định dạng JSON.") from exc
    except requests.exceptions.RequestException as exc:
        raise ApiClientError("Lỗi kết nối. Vui lòng thử lại.") from exc


def check_health() -> dict[str, Any]:
    """Check backend health via GET /api/health/."""
    return _request("GET", "/api/health/")


def list_records(resource: str, *, token: str = "", **params) -> dict:
    return _request("GET", f"/api/{resource}/", token=token, params={
        key: value for key, value in params.items() if value not in ("", None)
    })


def all_records(resource: str, *, token: str = "", **params) -> list[dict]:
    records = []
    page = 1
    while True:
        result = list_records(resource, token=token, page=page, **params)
        records.extend(result["results"])
        if not result["next"]:
            return records
        page += 1


def save_record(resource: str, payload: dict, record_id: int | None, token: str) -> dict:
    if record_id is None:
        return _request("POST", f"/api/{resource}/", token=token, json=payload)
    return _request("PATCH", f"/api/{resource}/{record_id}/", token=token, json=payload)


def delete_record(resource: str, record_id: int, token: str) -> None:
    _request("DELETE", f"/api/{resource}/{record_id}/", token=token)


def get_metric(metric: str, token: str, **params) -> Any:
    return _request("GET", f"/api/analytics/{metric}/", token=token, params={
        key: value for key, value in params.items() if value not in ("", None)
    })


def upload_document(payload: dict, uploaded, token: str) -> dict:
    return _request("POST", "/api/documents/", token=token, data=payload, files={
        "file": (uploaded.name, uploaded.getvalue(), uploaded.type),
    })


def reindex_documents(token: str) -> dict:
    return _request("POST", "/api/documents/reindex/", timeout=300, token=token)


def send_chat(
    session_id: str, message: str, *,
    turn_id: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
    audio: tuple[str, bytes, str] | None = None,
) -> dict:
    """Use multipart only when the chat turn includes an upload."""
    payload = {"session_id": session_id, "message": message}
    if turn_id is not None:
        payload["turn_id"] = turn_id
    uploads = [("attachments", file) for file in attachments or []]
    if audio:
        uploads.append(("audio", audio))
    if uploads:
        return _request("POST", "/api/chat/", timeout=280, data=payload, files=uploads)
    return _request("POST", "/api/chat/", timeout=180, json=payload)


def stop_chat(session_id: str, turn_id: str) -> bool:
    result = _request("POST", f"/api/chat/{session_id}/{turn_id}/stop/", timeout=3)
    return result["cancelled"]
