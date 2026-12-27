"""SDK de Autoplants para Python."""

from ._http import VERSION as __version__
from .client import Autoplants
from .errors import (
    APIError,
    AuthenticationError,
    AutoplantsError,
    BadRequestError,
    ConnectionFailedError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
)
from .models import (
    DailySummary,
    Device,
    Invitation,
    Location,
    Member,
    Organization,
    Reading,
    Readings,
    ReceivedInvitation,
    Sector,
    Sensor,
    User,
)

__all__ = [
    "APIError",
    "AuthenticationError",
    "Autoplants",
    "AutoplantsError",
    "BadRequestError",
    "ConnectionFailedError",
    "DailySummary",
    "Device",
    "Invitation",
    "Location",
    "Member",
    "NotFoundError",
    "Organization",
    "PermissionDeniedError",
    "RateLimitError",
    "Reading",
    "Readings",
    "ReceivedInvitation",
    "Sector",
    "Sensor",
    "ServerError",
    "User",
    "__version__",
]
