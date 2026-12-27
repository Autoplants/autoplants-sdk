"""Excepciones del SDK. Todas heredan de :class:`AutoplantsError`."""

from __future__ import annotations

from typing import Any, Optional


class AutoplantsError(Exception):
    """Base de todos los errores del SDK."""


class ConnectionFailedError(AutoplantsError):
    """No se pudo hablar con la API (red caída, DNS, tiempo de espera agotado)."""


class APIError(AutoplantsError):
    """La API respondió con un error."""

    def __init__(self, status: int, code: Optional[str], message: Optional[str], body: Any = None) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.body = body
        detail = " - ".join(part for part in (code, message) if part)
        super().__init__(f"HTTP {status}" + (f": {detail}" if detail else ""))


class BadRequestError(APIError):
    """Datos inválidos, o la acción no está permitida en este momento."""


class AuthenticationError(APIError):
    """La API key falta, no existe o fue eliminada."""


class PermissionDeniedError(APIError):
    """La API key es válida, pero su usuario no tiene acceso a ese recurso."""


class NotFoundError(APIError):
    """El recurso no existe."""


class RateLimitError(APIError):
    """Demasiadas solicitudes."""


class ServerError(APIError):
    """Falla del lado de Autoplants."""


# The API answers 401 for these even though the credentials are fine.
_PERMISSION_CODES = {"INVALID_DEVICE", "INSUFFICIENT_ROLE"}
_BY_STATUS = {
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    429: RateLimitError,
}


def error_from_response(status: int, body: Any) -> APIError:
    code = message = None
    if isinstance(body, dict):
        code = body.get("error")
        message = body.get("message")
        if message is None and body.get("errors"):
            message = str(body["errors"])
    elif isinstance(body, str) and body:
        message = body[:300]

    cls: type[APIError]
    if code in _PERMISSION_CODES:
        cls = PermissionDeniedError
    elif status >= 500:
        cls = ServerError
    else:
        cls = _BY_STATUS.get(status, BadRequestError)
    return cls(status, code, message, body)
