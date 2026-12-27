"""Muestra cada organización con sus dispositivos y la última temperatura ambiente.

Uso: AUTOPLANTS_API_KEY=ap_... python examples/resumen.py
"""

from autoplants import Autoplants

with Autoplants() as client:
    for organization in client.organizations.list():
        print(organization.name)
        for device in client.organizations.devices(organization):
            temperatures = client.devices.latest(device).filter(metric="TEMPERATURE", sensor_type="AMBIENT")
            value = f"{temperatures[0].value:.1f} °C" if temperatures else "sin datos"
            print(f"  {device.name} ({device.status}): {value}")
