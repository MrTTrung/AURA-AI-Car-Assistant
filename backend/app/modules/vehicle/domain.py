"""Vehicle status field catalogue.

The catalogue lists every status field AURA knows about. An adapter may support
only a subset; unsupported fields are reported as unavailable (value=null).
"""

from typing import Final

# key -> unit (None for unitless/boolean values)
STATUS_FIELDS: Final[dict[str, str | None]] = {
    "speed_kmh": "km/h",
    "engine_rpm": "rpm",
    "fuel_level_pct": "%",
    "ev_battery_pct": "%",
    "battery_voltage_v": "V",
    "engine_temp_c": "°C",
    "odometer_km": "km",
    "climate_power": None,
    "climate_target_c": "°C",
    "media_volume": None,
    "media_muted": None,
}

REASON_NOT_SUPPORTED: Final = "NOT_SUPPORTED"
REASON_DISCONNECTED: Final = "ADAPTER_DISCONNECTED"
REASON_ERROR: Final = "ADAPTER_ERROR"
