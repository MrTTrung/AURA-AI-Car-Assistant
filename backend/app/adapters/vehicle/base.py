"""Vehicle adapter contract.

All vehicle data and (future) actions go through an adapter. Business code
must never talk to hardware directly, and the LLM never talks to adapters.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class AdapterType(StrEnum):
    SIMULATOR = "SIMULATOR"
    ANDROID = "ANDROID"
    OBD2 = "OBD2"
    OEM = "OEM"


class ConnectionState(StrEnum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    ERROR = "ERROR"


class AdapterUnavailableError(RuntimeError):
    """Raised when the adapter cannot deliver data (disconnected / faulted)."""


@dataclass(frozen=True)
class VehicleInfo:
    display_name: str
    make: str
    model: str
    year: int
    fuel_type: str


@dataclass(frozen=True)
class AdapterReading:
    """Values the adapter actually provides. Missing keys mean 'not supported'."""

    values: dict[str, float | int | bool | str | None]
    read_at: datetime
    extra: dict[str, str] = field(default_factory=dict)


class VehicleAdapter(ABC):
    adapter_type: AdapterType

    @property
    @abstractmethod
    def vehicle_info(self) -> VehicleInfo: ...

    @property
    @abstractmethod
    def connection_state(self) -> ConnectionState: ...

    @property
    @abstractmethod
    def supported_fields(self) -> frozenset[str]: ...

    @abstractmethod
    def read_status(self) -> AdapterReading:
        """Return current readings or raise AdapterUnavailableError."""
