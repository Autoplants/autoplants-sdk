from __future__ import annotations

import random
import time
from collections.abc import Iterator
from typing import Any, Optional
from urllib.parse import quote, urlsplit

import requests

from .errors import ConnectionFailedError, error_from_response

VERSION = "0.1.0"
_RETRY_STATUSES = {429, 502, 503, 504}
_MAX_WAIT_SECONDS = 30.0
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def segment(value: Any) -> str:
    """Escapes an id for use as one path segment."""
    text = str(value)
    if not text or text in {".", ".."}:
        raise ValueError("El identificador no puede estar vacío")
    return quote(text, safe="")


class HttpClient:
    def __init__(self, api_key: str, base_url: str, timeout: float, max_retries: int) -> None:
        url = urlsplit(base_url)
        if url.scheme != "https" and not (url.scheme == "http" and url.hostname in _LOCAL_HOSTS):
            raise ValueError("base_url tiene que usar https: la API key viaja en cada solicitud")
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._session = requests.Session()
        self._session.headers.update(
            {"X-API-KEY": api_key, "Accept": "application/json", "User-Agent": f"autoplants-python/{VERSION}"}
        )

    def close(self) -> None:
        self._session.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json: Any = None,
        files: Any = None,
    ) -> Any:
        """Only GET is retried: repeating a write could apply it twice (or send an invitation twice)."""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        attempts = 1 + (self._max_retries if method == "GET" else 0)
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                # requests would forward X-API-KEY to another host on redirect, so redirects are not followed.
                response = self._session.request(
                    method,
                    self._base_url + path,
                    params=clean,
                    json=json,
                    files=files,
                    timeout=self._timeout,
                    allow_redirects=False,
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                if last:
                    raise ConnectionFailedError(f"No se pudo conectar con Autoplants: {exc}") from exc
                self._wait(attempt)
                continue
            except requests.RequestException as exc:
                raise ConnectionFailedError(f"Falló la solicitud a Autoplants: {exc}") from exc

            if response.status_code in _RETRY_STATUSES and not last:
                self._wait(attempt, response.headers.get("Retry-After"))
                continue
            return self._parse(response)
        raise AssertionError("unreachable")

    def paginate(
        self, path: str, *, params: Optional[dict[str, Any]] = None, size_param: str = "size", size: int = 50
    ) -> Iterator[dict[str, Any]]:
        page = 0
        while True:
            data = self.request("GET", path, params={**(params or {}), "page": page, size_param: size})
            content = data.get("content") or []
            yield from content
            if data.get("last", True) or not content:
                return
            page += 1

    @staticmethod
    def _wait(attempt: int, retry_after: Optional[str] = None) -> None:
        delay = 0.5 * 2**attempt + random.uniform(0, 0.25)
        if retry_after and retry_after.isdigit():
            delay = max(delay, float(retry_after))
        time.sleep(min(delay, _MAX_WAIT_SECONDS))

    @staticmethod
    def _parse(response: requests.Response) -> Any:
        body: Any = None
        if response.content:
            try:
                body = response.json()
            except ValueError:
                body = response.text
        if not 200 <= response.status_code < 300:
            raise error_from_response(response.status_code, body)
        return body
