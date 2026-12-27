# Autoplants para Python

Consultá tus organizaciones, dispositivos y datos de Autoplants desde Python 3.9 o superior.

## Instalación

```bash
pip install git+https://github.com/Autoplants/autoplants-sdk.git
```

Para convertir las lecturas a DataFrames, instalá también `pandas`.

## Primeros pasos

Creá una clave en el panel, en **Claves API**. Se muestra una sola vez: guardala en una variable de entorno, no en el código.

```bash
export AUTOPLANTS_API_KEY="ap_..."
```

```python
from autoplants import Autoplants

client = Autoplants()
print(client.me().email)
```

La clave tiene los mismos permisos que tu usuario. Si se filtra, eliminala desde el panel.

## Organizaciones y gente

```python
for org in client.organizations.list():
    print(org.id, org.name, org.devices_count)

org = client.organizations.create("Finca Norte")
client.organizations.rename(org, "Finca Norte SA")

# Agregar gente: se manda un mail, y la persona entra cuando acepta
client.organizations.invite(org, "ana@example.com", role="AGRONOMIST")
client.organizations.invitations(org)  # pendientes
client.organizations.cancel_invitation(org, 42)

# Cambiar el rol o quitar gente
for member in client.organizations.members(org):
    print(member.id, member.email, member.role)

client.organizations.set_role(org, member, "GUEST")
client.organizations.remove_member(org, member)
```

Los roles son `OWNER`, `AGRONOMIST` y `GUEST`. Para modificar la organización o su gente hay que ser `OWNER`.

Las invitaciones que recibís vos se manejan con `received_invitations()`, `accept_invitation()` y `decline_invitation()`.

## Dispositivos

```python
for device in client.devices.list(status="OFFLINE"):
    print(device.name, device.last_telemetry_at)

device = client.devices.get("ID_DEL_DISPOSITIVO")
client.devices.sensors(device)
client.devices.sectors(device)
client.devices.location(device)
client.devices.rename(device, "Estación Norte")
client.devices.move(device, org)
```

`list()` filtra por `organization`, `purpose`, `status` y `search`. El SDK soporta estaciones meteorológicas y gateways.

## Datos

```python
from datetime import date, datetime, timedelta, timezone

# Última lectura de cada sensor
for reading in client.devices.latest(device):
    print(reading.metric, reading.value, reading.timestamp)

# Histórico
now = datetime.now(timezone.utc)
readings = client.devices.readings(device, now - timedelta(days=7), now, aggregation="1h")
temperature = readings.filter(metric="TEMPERATURE", sensor_type="AMBIENT")
df = temperature.to_dataframe()

# Mínimo, máximo y promedio de un día
summary = client.devices.daily_summary(device, date(2026, 12, 24))
```

- Las fechas tienen que incluir zona horaria. Las que devuelve el SDK están en UTC.
- El rango va de 15 minutos a 366 días. Sin fechas, trae las últimas 24 horas.
- Cada valor es el promedio de un intervalo (el máximo, para la lluvia). Sin `aggregation`, el intervalo se elige según el rango.

## Errores

```python
from autoplants import AuthenticationError, AutoplantsError, PermissionDeniedError

try:
    client.devices.get("ID_DEL_DISPOSITIVO")
except AuthenticationError:
    print("La clave no existe o fue eliminada")
except PermissionDeniedError:
    print("Tu usuario no tiene acceso a ese dispositivo")
except AutoplantsError as error:
    print("Falló:", error)
```

También están `NotFoundError`, `BadRequestError`, `RateLimitError`, `ServerError` y `ConnectionFailedError`. Los errores de la API tienen `status`, `code`, `message` y `body`.

Las lecturas se reintentan solas ante fallas pasajeras. Las escrituras no, para no aplicar dos veces el mismo cambio.

Todos los objetos, salvo las lecturas y la ubicación, tienen en `raw` la respuesta completa de la API.
