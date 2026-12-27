from __future__ import annotations

import os
from typing import Any, Optional

from ._http import HttpClient
from .devices import Devices
from .models import User
from .organizations import Organizations

DEFAULT_BASE_URL = "https://api.autoplants.cloud"


class Autoplants:
    """Cliente de la API de Autoplants.

    ``api_key`` se crea en el panel, en «Claves API». Si no se pasa, se lee de ``AUTOPLANTS_API_KEY``.
    ``max_retries`` se aplica solo a las lecturas; las escrituras no se repiten nunca.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        key = (api_key or os.environ.get("AUTOPLANTS_API_KEY") or "").strip()
        if not key:
            raise ValueError("Falta la API key: pasala como api_key o definí AUTOPLANTS_API_KEY")
        self._http = HttpClient(key, base_url, timeout, max_retries)
        self.organizations = Organizations(self._http)
        self.devices = Devices(self._http)

    def me(self) -> User:
        """El usuario dueño de la API key. Sirve para comprobar que la clave funciona."""
        return User.from_api(self._http.request("GET", "/account/profile"))

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Autoplants:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()
