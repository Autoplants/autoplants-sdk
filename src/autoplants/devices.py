from __future__ import annotations

import builtins
import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional, Union

from ._http import HttpClient, segment
from .errors import AutoplantsError, NotFoundError
from .models import DailySummary, Device, Location, Reading, Readings, Sector, Sensor, parse_datetime
from .organizations import OrganizationRef

DeviceRef = Union[Device, str]

_KIND_BY_PURPOSE = {"AUTOMATIC_WEATHER_STATION": "aws", "GATEWAY": "gw"}

# Longest window → averaging interval. Same steps as the Autoplants panel.
_AGGREGATIONS = [
    (timedelta(hours=3), "3m"),
    (timedelta(hours=6), "5m"),
    (timedelta(hours=12), "10m"),
    (timedelta(hours=24), "15m"),
    (timedelta(days=7), "1h"),
    (timedelta(days=30), "6h"),
    (timedelta(days=90), "18h"),
    (timedelta(days=180), "2d"),
]


def _aggregation_for(window: timedelta) -> str:
    return next((step for limit, step in _AGGREGATIONS if window <= limit), "4d")


def _utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None:
        raise ValueError(f"{name} tiene que incluir zona horaria, por ejemplo datetime.now(timezone.utc)")
    return value.astimezone(timezone.utc)


class Devices:
    """Estaciones meteorológicas y gateways. Se usa como ``client.devices``.

    Todos los métodos aceptan un :class:`Device` o su ``id``.
    """

    def __init__(self, http: HttpClient) -> None:
        self._http = http
        self._kinds: dict[str, str] = {}

    def list(
        self,
        *,
        organization: Optional[OrganizationRef] = None,
        purpose: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Iterator[Device]:
        """Dispositivos a los que tenés acceso. Pide las páginas a medida que se recorren.

        ``purpose``: ``AUTOMATIC_WEATHER_STATION`` o ``GATEWAY``. ``status``: ``ONLINE``, ``OFFLINE`` o ``UNKNOWN``.
        """
        if organization is not None and not isinstance(organization, str):
            organization = organization.id
        params = {"organizationId": organization, "purpose": purpose, "status": status, "search": search}
        for item in self._http.paginate("/api/devices/generic", params=params):
            yield Device.from_api(item)

    def get(self, device: DeviceRef) -> Device:
        return Device.from_api(self._call("GET", device))

    def rename(self, device: DeviceRef, name: str) -> Device:
        return Device.from_api(self._call("PUT", device, "/change-name", json={"name": name}))

    def move(self, device: DeviceRef, organization: OrganizationRef) -> Device:
        """Pasa el dispositivo a otra organización."""
        org_id = organization if isinstance(organization, str) else organization.id
        return Device.from_api(self._call("PUT", device, "/organization", params={"organizationId": org_id}))

    def location(self, device: DeviceRef) -> Optional[Location]:
        data = self._call("GET", device, "/location")
        return Location.from_api(data) if data else None

    def sensors(self, device: DeviceRef) -> builtins.list[Sensor]:
        return [Sensor.from_api(s) for s in self._call("GET", device, "/sensors")]

    def sectors(self, device: DeviceRef) -> builtins.list[Sector]:
        return [Sector.from_api(s) for s in self._call("GET", device, "/sectors")]

    # --- Datos ---

    def latest(self, device: DeviceRef) -> Readings:
        """Última lectura de cada sensor. Vacío si el dispositivo hace mucho que no transmite."""
        data = self._call("GET", device, "/latest")
        read_at = parse_datetime(data.get("readAt"))
        return Readings([Reading.from_api(s, read_at) for s in data.get("stats") or []], read_at)

    def readings(
        self,
        device: DeviceRef,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        *,
        aggregation: Optional[str] = None,
    ) -> Readings:
        """Lecturas entre ``start`` y ``end``. Sin fechas, las últimas 24 horas.

        El rango va de 15 minutos a 366 días. Cada valor es el promedio de un intervalo.
        En la lluvia son los milímetros caídos en ese intervalo, así que se pueden sumar.
        ``aggregation`` es ese intervalo (``"15m"``, ``"1h"``, ``"1d"``); si no se indica, se elige según el rango.
        Con ``"raw"`` llega cada lectura como la envió el dispositivo, sin agrupar (hasta 31 días por pedido);
        ahí la lluvia es lo acumulado desde que empezó.
        """
        if aggregation is not None and not re.fullmatch(r"raw|[1-9]\d{0,4}[smhdw]", aggregation):
            raise ValueError('aggregation tiene que ser un número y una unidad ("15m", "1h", "1d"), o "raw"')
        end = _utc(end, "end") if end else datetime.now(timezone.utc)
        start = _utc(start, "start") if start else end - timedelta(hours=24)
        if start >= end:
            raise ValueError("start tiene que ser anterior a end")

        data = self._call(
            "GET",
            device,
            "/stats/range",
            params={
                "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "aggregation": aggregation or _aggregation_for(end - start),
            },
        )
        return Readings([Reading.from_api(s) for s in data.get("stats") or []], parse_datetime(data.get("lastUpdate")))

    def daily_summary(self, device: DeviceRef, day: Optional[date] = None) -> DailySummary:
        """Mínimo, máximo y promedio de cada sensor en un día, y el total de lluvia (``SUM``). Sin fecha, el de ayer."""
        params = {"date": day.strftime("%d-%m-%Y")} if day else None
        return DailySummary.from_api(self._call("GET", device, "/stats-resume", params=params))

    # --- Interno ---

    def _call(self, method: str, device: DeviceRef, path: str = "", **kwargs: Any) -> Any:
        device_id = device if isinstance(device, str) else device.id
        kind = self._kind(device)
        return self._http.request(method, f"/api/devices/{kind}/{segment(device_id)}{path}", **kwargs)

    def _kind(self, device: DeviceRef) -> str:
        """The API has one route per device type, so a bare id has to be looked up once."""
        if isinstance(device, Device) and device.purpose:
            kind = _KIND_BY_PURPOSE.get(device.purpose)
            if kind is None:
                raise AutoplantsError(f"El SDK no soporta dispositivos de tipo {device.purpose}")
            return kind

        device_id = device if isinstance(device, str) else device.id
        if device_id not in self._kinds:
            for kind in _KIND_BY_PURPOSE.values():
                try:
                    self._http.request("GET", f"/api/devices/{kind}/{segment(device_id)}")
                except NotFoundError:
                    continue
                self._kinds[device_id] = kind
                break
            else:
                raise NotFoundError(404, "DEVICE_NOT_FOUND", f"No existe el dispositivo {device_id}")
        return self._kinds[device_id]
