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


class AdapterCommandError(RuntimeError):
    """Raised when the adapter is reachable but failed to execute a command."""


@dataclass(frozen=True)
class ComfortState:
    """Comfort (climate/media) state as actually reported by the adapter."""

    climate_power: bool
    climate_target_c: float
    media_volume: int
    media_muted: bool


@dataclass(frozen=True)
class ComfortChange:
    """Absolute target values. ``None`` = leave unchanged. Relative commands
    (e.g. volume up) are resolved to absolute values by the SafetyPolicy."""

    climate_power: bool | None = None
    climate_target_c: float | None = None
    media_volume: int | None = None
    media_muted: bool | None = None


@dataclass(frozen=True)
class VehicleInfo:
    display_name: str
    make: str | None
    model: str | None
    year: int | None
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


class ComfortControlAdapter(ABC):
    """Optional capability: comfort controls. Only adapters that implement it
    (today: the SIMULATOR) can receive climate/media commands."""

    @abstractmethod
    def read_comfort(self) -> ComfortState:
        """Current comfort state or raise AdapterUnavailableError."""

    @abstractmethod
    def apply_comfort(self, change: ComfortChange) -> ComfortState:
        """Apply the change and return the state read back after applying it.
        Raises AdapterUnavailableError / AdapterCommandError on failure."""
