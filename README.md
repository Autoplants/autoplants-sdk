# Autoplants para Python

Bajá los datos de tus estaciones meteorológicas y gateways de Autoplants: clima, suelo, lluvia, viento, caudal y batería. Funciona con Python 3.9 o superior.

```python
from autoplants import Autoplants

client = Autoplants()

for device in client.devices.list():
    print(device.name)
    for reading in client.devices.latest(device):
        print(" ", reading.sensor_type, reading.metric, reading.value)
```

- [Instalación](#instalación)
- [Datos de los dispositivos](#datos-de-los-dispositivos): [última lectura](#última-lectura), [histórico](#histórico), [sin promediar](#datos-sin-promediar), [resumen del día](#resumen-del-día), [pandas y CSV](#pandas-y-csv), [métricas y unidades](#métricas-y-unidades)
- [Dispositivos](#dispositivos)
- [Organizaciones y gente](#organizaciones-y-gente)
- [Errores](#errores)

## Instalación

```bash
pip install git+https://github.com/Autoplants/autoplants-sdk.git
```

Para convertir las lecturas a DataFrames, instalá también `pandas`.

Creá una clave en el panel, en **Claves API**. Se muestra una sola vez: guardala en una variable de entorno, no en el código.

```bash
export AUTOPLANTS_API_KEY="ap_..."
```

La clave tiene los mismos permisos que tu usuario. Si se filtra, eliminala desde el panel.

## Datos de los dispositivos

Los dispositivos envían datos cada 10 o 15 minutos. Según lo que necesites:

| Quiero | Uso |
|---|---|
| El valor actual de cada sensor | `client.devices.latest(device)` |
| Una serie para graficar o comparar | `client.devices.readings(device, start, end, aggregation="1h")` |
| Todas las lecturas originales | `client.devices.readings(device, start, end, aggregation="raw")` |
| Mínimo, máximo y promedio de un día, y lluvia total | `client.devices.daily_summary(device, day)` |

`device` puede ser un dispositivo de `client.devices.list()` o su `id`. Los ejemplos que siguen usan:

```python
from datetime import date, datetime, timedelta, timezone

device = client.devices.get("ID_DEL_DISPOSITIVO")
now = datetime.now(timezone.utc)
```

### Qué trae cada lectura

| Campo | Contenido |
|---|---|
| `timestamp` | Fecha y hora, en UTC |
| `sensor_type` | Tipo de sensor: `AMBIENT`, `WEATHER`, `SOIL`... |
| `metric` | Qué mide: `TEMPERATURE`, `PRECIPITATIONS`... |
| `value` | El valor, en la unidad de [esta tabla](#métricas-y-unidades) |
| `pin` | Entrada donde está conectado el sensor |
| `module` | Módulo del gateway (vacío en las estaciones) |
| `depth` | Profundidad en cm, en los sensores de suelo por capas |

Un dispositivo puede tener varios sensores del mismo tipo: para distinguirlos, usá `pin`, `module` y `depth`.

### Última lectura

```python
latest = client.devices.latest(device)

for reading in latest.filter(metric="TEMPERATURE"):
    print(reading.sensor_type, reading.pin, reading.value, "°C")
```

Viene vacía si el dispositivo hace mucho que no transmite.

### Histórico

```python
readings = client.devices.readings(device, now - timedelta(days=7), now, aggregation="1h")

for reading in readings.filter(metric="TEMPERATURE"):
    print(reading.timestamp, reading.sensor_type, reading.value)
```

`filter()` también acepta `sensor_type`, para separar por ejemplo la temperatura del aire de la del suelo: `readings.filter(metric="TEMPERATURE", sensor_type="SOIL")`.

- `aggregation` es el intervalo: `"15m"`, `"1h"`, `"1d"`. Cada valor es el promedio de ese intervalo; en la lluvia son los milímetros que cayeron en él, y en el tipo de precipitación, el código más alto.
- Sin `aggregation`, el intervalo se elige según el rango: de 15 minutos para un día, 1 hora para una semana, 6 horas para un mes.
- El rango va de 15 minutos a 366 días. Sin fechas, trae las últimas 24 horas.
- Las fechas tienen que incluir zona horaria. Para usar la hora local, importá `ZoneInfo` de `zoneinfo`: `datetime(2026, 12, 24, tzinfo=ZoneInfo("America/Argentina/Buenos_Aires"))`.

### Datos sin promediar

Con `aggregation="raw"` recibís cada lectura con la hora y el valor que envió el sensor:

```python
raw = client.devices.readings(device, now - timedelta(hours=24), now, aggregation="raw")

for reading in raw:
    print(reading.timestamp, reading.sensor_type, reading.metric, reading.value)
```

Son entre 96 y 144 lecturas por día de cada medición. El rango máximo es de 31 días por pedido; para un período más largo, pedilo por partes:

```python
start = now - timedelta(days=90)
history = []
while start < now:
    end = min(start + timedelta(days=30), now)
    history.extend(client.devices.readings(device, start, end, aggregation="raw"))
    start = end
```

### Resumen del día

```python
summary = client.devices.daily_summary(device, date(2026, 12, 24))

for sensor in summary.sensors:
    for item in sensor.values:
        print(sensor.sensor_name, item.metric, item.statistic, item.value)
```

`statistic` es `MIN`, `MAX` o `AVERAGE`; la lluvia trae solo `SUM`, el total del día. El día se toma en la zona horaria del dispositivo (`summary.timezone`). Sin fecha, trae el de ayer.

### pandas y CSV

```python
df = readings.to_dataframe()

temperature = df[df.metric == "TEMPERATURE"]
print(temperature.groupby(["sensor_type", "pin"], dropna=False).value.describe())

df.to_csv("lecturas.csv", index=False)
```

Sin pandas, [`examples/datos_crudos.py`](examples/datos_crudos.py) guarda las lecturas originales en un CSV:

```bash
python examples/datos_crudos.py ID_DEL_DISPOSITIVO 48   # últimas 48 horas
```

### Métricas y unidades

| `metric` | Mide | Unidad |
|---|---|---|
| `TEMPERATURE` | Temperatura | °C |
| `HUMIDITY` | Humedad del aire (del suelo, en `SOIL_LAYER`) | % |
| `PRESSURE` | Presión atmosférica | hPa |
| `WIND_SPEED` | Velocidad del viento | m/s (el panel la muestra en km/h) |
| `WIND_DIRECTION` | Dirección del viento | ° |
| `PRECIPITATIONS` | Lluvia | mm |
| `PRECIPITATION_TYPE` | Tipo de precipitación | código |
| `SOLAR_RADIATION` | Radiación solar | W/m² |
| `MOISTURE` | Humedad del suelo | % |
| `ELECTROCONDUCTIVITY` | Conductividad eléctrica del suelo | mS/cm |
| `LITERS_PER_MINUTE` | Caudal | L/min |
| `TOTAL_LITERS` | Volumen acumulado | L |
| `BATTERY_MV`, `BATTERY_MA`, `BATTERY_MW` | Batería: tensión, corriente y potencia | mV, mA, mW |
| `STATE` | Estado de una salida | 0 apagada, 1 encendida |

Cada dispositivo trae solo las métricas de los sensores que tiene conectados.

`PRECIPITATION_TYPE` es un código: 0 nada, 1 lluvia, 2 nieve, 3 lluvia y nieve, 4 granizo, 5 granizo y lluvia, 6 granizo y nieve, 7 las tres.

`PRECIPITATIONS` cambia según cómo la pidas:

- Con un intervalo (`"1h"`, `"1d"`) son los milímetros caídos en cada uno. Se pueden sumar para obtener el total.
- Con `"raw"` y en la última lectura es lo que acumuló el equipo desde que empezó esa lluvia, y vuelve a 0 cuando termina. No sumes esas lecturas entre sí.

| `sensor_type` | Sensor | Mide |
|---|---|---|
| `AMBIENT` | Ambiente | Temperatura, humedad y presión |
| `WEATHER` | Estación meteorológica | Lo mismo, más viento, lluvia y radiación solar |
| `SOIL` | Suelo | Temperatura, humedad y conductividad |
| `SOIL_LAYER` | Suelo por capas | Temperatura y humedad en cada profundidad |
| `FLOW_METER` | Caudalímetro | Caudal y volumen |
| `BOARD` | El propio equipo | Batería, temperatura y humedad internas |
| `OUTPUT` | Salida del gateway | Si está encendida |

## Dispositivos

```python
for device in client.devices.list(status="OFFLINE"):
    print(device.name, device.last_telemetry_at)

device = client.devices.get("ID_DEL_DISPOSITIVO")
client.devices.sensors(device)
client.devices.sectors(device)
client.devices.location(device)
client.devices.rename(device, "Estación Norte")
client.devices.move(device, "ID_DE_LA_ORGANIZACION")
```

`list()` filtra por `organization`, `purpose` (`AUTOMATIC_WEATHER_STATION` o `GATEWAY`), `status` (`ONLINE`, `OFFLINE` o `UNKNOWN`) y `search`.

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
