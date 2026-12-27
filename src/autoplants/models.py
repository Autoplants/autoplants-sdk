"""Objetos que devuelve el SDK. ``raw`` conserva la respuesta completa de la API."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Optional, overload

Json = dict[str, Any]


def parse_datetime(value: Optional[str]) -> Optional[datetime]:
    """ISO 8601 → datetime with timezone. Handles ``Z`` and nanoseconds, which Python 3.9 rejects."""
    if not value:
        return None
    text = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), value)
    text = re.sub(r"Z$", "+00:00", text)
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _raw() -> Any:
    return field(repr=False, compare=False)


@dataclass(frozen=True)
class User:
    id: str
    name: Optional[str]
    surname: Optional[str]
    email: Optional[str]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> User:
        return cls(data["id"], data.get("name"), data.get("surname"), data.get("email"), data)


@dataclass(frozen=True)
class Organization:
    id: str
    name: str
    devices_count: Optional[int]
    offline_devices_count: Optional[int]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> Organization:
        return cls(data["id"], data["name"], data.get("devicesCount"), data.get("offlineDevicesCount"), data)


@dataclass(frozen=True)
class Member:
    """``id`` identifica a la persona dentro de la organización: es el que piden set_role y remove_member."""

    id: str
    role: str
    email: Optional[str]
    user: Optional[User]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> Member:
        user = data.get("user")
        return cls(data["id"], data["role"], data.get("email"), User.from_api(user) if user else None, data)


@dataclass(frozen=True)
class Invitation:
    """Invitación enviada por una organización que todavía no fue respondida."""

    id: int
    email: str
    role: str
    created_at: Optional[datetime]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> Invitation:
        return cls(data["id"], data["email"], data["role"], parse_datetime(data.get("createdAt")), data)


@dataclass(frozen=True)
class ReceivedInvitation:
    """Invitación que recibió el dueño de la API key."""

    organization_id: str
    organization_name: str
    sender_name: Optional[str]
    role: str
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> ReceivedInvitation:
        return cls(data["organizationId"], data["organizationName"], data.get("senderName"), data["role"], data)


@dataclass(frozen=True)
class Location:
    latitude: Optional[float]
    longitude: Optional[float]
    elevation: Optional[int]

    @classmethod
    def from_api(cls, data: Json) -> Location:
        return cls(data.get("latitude"), data.get("longitude"), data.get("elevation"))


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    purpose: Optional[str]
    model: Optional[str]
    status: Optional[str]
    last_telemetry_at: Optional[datetime]
    organization_id: Optional[str]
    raw: Json = _raw()

    @property
    def is_online(self) -> bool:
        return self.status == "ONLINE"

    @classmethod
    def from_api(cls, data: Json) -> Device:
        model = data.get("deviceModel") or {}
        return cls(
            id=data["id"],
            name=data["name"],
            purpose=(model.get("deviceType") or {}).get("devicePurpose"),
            model=model.get("name"),
            status=data.get("connectionStatus"),
            last_telemetry_at=parse_datetime(data.get("lastTelemetryAt")),
            organization_id=(data.get("organization") or {}).get("id"),
            raw=data,
        )

    @classmethod
    def from_summary(cls, data: Json, organization_id: str) -> Device:
        return cls(
            id=data["id"],
            name=data["name"],
            purpose=data.get("devicePurpose"),
            model=data.get("deviceModelName"),
            status=data.get("connectionStatus"),
            last_telemetry_at=parse_datetime(data.get("lastTelemetryAt")),
            organization_id=organization_id,
            raw=data,
        )


@dataclass(frozen=True)
class Sensor:
    id: int
    name: Optional[str]
    type: Optional[str]
    pin: Optional[int]
    module: Optional[int]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> Sensor:
        sensor = data.get("sensor") or {}
        return cls(
            data["id"],
            data.get("name") or sensor.get("name"),
            sensor.get("type"),
            sensor.get("pin"),
            data.get("module"),
            data,
        )


@dataclass(frozen=True)
class Sector:
    id: int
    name: Optional[str]
    enabled: Optional[bool]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> Sector:
        return cls(data["id"], data.get("name"), data.get("enabled"), data)


@dataclass(frozen=True)
class Reading:
    """Un valor medido. ``module`` solo viene en gateways y ``depth`` (cm) en sensores de suelo por capas."""

    timestamp: Optional[datetime]
    sensor_type: str
    metric: str
    value: Optional[float]
    pin: Optional[int]
    module: Optional[int]
    depth: Optional[int]

    @classmethod
    def from_api(cls, data: Json, timestamp: Optional[datetime] = None) -> Reading:
        return cls(
            timestamp=parse_datetime(data.get("timestamp")) or timestamp,
            sensor_type=data["sensorType"],
            metric=data["sensorReadType"],
            value=data.get("value"),
            pin=data.get("pin"),
            module=data.get("module"),
            depth=data.get("depth"),
        )


class Readings(Sequence[Reading]):
    """Lista de lecturas, con filtro y conversión a pandas."""

    def __init__(self, items: Sequence[Reading], last_update: Optional[datetime] = None) -> None:
        self._items = list(items)
        self.last_update = last_update

    @overload
    def __getitem__(self, index: int) -> Reading: ...
    @overload
    def __getitem__(self, index: slice) -> Readings: ...
    def __getitem__(self, index: Any) -> Any:
        if isinstance(index, slice):
            return Readings(self._items[index], self.last_update)
        return self._items[index]

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[Reading]:
        return iter(self._items)

    def __repr__(self) -> str:
        return f"<Readings: {len(self)} lecturas, last_update={self.last_update}>"

    def filter(self, *, metric: Optional[str] = None, sensor_type: Optional[str] = None) -> Readings:
        """Por ejemplo ``readings.filter(metric="TEMPERATURE", sensor_type="AMBIENT")``."""
        return Readings(
            [
                r
                for r in self._items
                if (metric is None or r.metric == metric.upper())
                and (sensor_type is None or r.sensor_type == sensor_type.upper())
            ],
            self.last_update,
        )

    def to_dataframe(self) -> Any:
        """DataFrame de pandas, una fila por lectura. Requiere ``pip install "autoplants[pandas]"``."""
        try:
            import pandas as pd  # type: ignore[import-untyped,import-not-found,unused-ignore]
        except ImportError as exc:
            raise ImportError('Falta pandas: pip install "autoplants[pandas]"') from exc
        columns = list(Reading.__dataclass_fields__)
        return pd.DataFrame([[getattr(r, c) for c in columns] for r in self._items], columns=columns)


@dataclass(frozen=True)
class SummaryValue:
    metric: str
    statistic: Optional[str]
    value: Optional[float]
    timestamp: Optional[datetime]


@dataclass(frozen=True)
class SensorSummary:
    sensor_name: Optional[str]
    sensor_type: Optional[str]
    pin: Optional[int]
    module: Optional[int]
    depth: Optional[int]
    values: tuple[SummaryValue, ...]


@dataclass(frozen=True)
class DailySummary:
    """Mínimos, máximos y promedios de un día, y el total de lluvia. ``timezone`` es la zona horaria del dispositivo."""

    date: Optional[date]
    timezone: Optional[str]
    sensors: tuple[SensorSummary, ...]
    raw: Json = _raw()

    @classmethod
    def from_api(cls, data: Json) -> DailySummary:
        return cls(
            date=date.fromisoformat(data["date"]) if data.get("date") else None,
            timezone=data.get("timezone"),
            sensors=tuple(
                SensorSummary(
                    sensor_name=(s.get("userSensor") or {}).get("name"),
                    sensor_type=s.get("sensorType"),
                    pin=s.get("pin"),
                    module=s.get("module"),
                    depth=s.get("depth"),
                    values=tuple(
                        SummaryValue(
                            v["sensorReadType"],
                            v.get("averageType"),
                            v.get("value"),
                            parse_datetime(v.get("timestamp")),
                        )
                        for v in s.get("sensorReads") or []
                    ),
                )
                for s in data.get("sensorResumes") or []
            ),
            raw=data,
        )
