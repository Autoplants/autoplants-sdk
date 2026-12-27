"""Guarda en un CSV las lecturas de un dispositivo tal como las envió, sin promediar.

Uso: AUTOPLANTS_API_KEY=ap_... python examples/datos_crudos.py ID_DEL_DISPOSITIVO [HORAS]
"""

import csv
import sys
from datetime import datetime, timedelta, timezone

from autoplants import Autoplants

device_id = sys.argv[1]
hours = float(sys.argv[2]) if len(sys.argv) > 2 else 24
end = datetime.now(timezone.utc)

with Autoplants() as client:
    readings = client.devices.readings(device_id, end - timedelta(hours=hours), end, aggregation="raw")

with open("datos_crudos.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["timestamp", "sensor_type", "metric", "value", "pin", "module", "depth"])
    for r in readings:
        writer.writerow([r.timestamp.isoformat(), r.sensor_type, r.metric, r.value, r.pin, r.module, r.depth])

print(f"{len(readings)} lecturas guardadas en datos_crudos.csv")
