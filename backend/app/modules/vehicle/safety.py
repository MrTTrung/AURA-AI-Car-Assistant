"""SafetyPolicy for vehicle control actions.

Every control request is evaluated here before any adapter is touched.
The policy is deliberately strict:

- Only an explicit allowlist of comfort actions exists (Level 0-2).
- Safety-critical controls (brake, throttle, steering, engine, ...; Level 4)
  are rejected with a dedicated reason and can never be added by parameters.
- Only the SIMULATOR adapter may receive commands (Phase A).
- Parameters are type-checked strictly (no bool-as-int, no NaN/Infinity,
  no unknown keys) and out-of-range values are REJECTED, never clamped.
- Relative commands (volume up/down) are resolved to absolute targets against
  the adapter's current state; the adapter only ever receives absolute values.
"""

import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

from app.adapters.vehicle.base import AdapterType, ComfortChange, ComfortState

TEMP_MIN_C: Final = 16.0
TEMP_MAX_C: Final = 30.0
TEMP_STEP_C: Final = 0.5
VOLUME_MIN: Final = 0
VOLUME_MAX: Final = 100
VOLUME_STEP_MIN: Final = 1
VOLUME_STEP_MAX: Final = 20
VOLUME_STEP_DEFAULT: Final = 5
MAX_STORED_ACTION_LEN: Final = 64


class ActionType(StrEnum):
    CLIMATE_ON = "CLIMATE_ON"
    CLIMATE_OFF = "CLIMATE_OFF"
    CLIMATE_SET_TEMPERATURE = "CLIMATE_SET_TEMPERATURE"
    CLIMATE_GET_STATUS = "CLIMATE_GET_STATUS"
    MEDIA_VOLUME_UP = "MEDIA_VOLUME_UP"
    MEDIA_VOLUME_DOWN = "MEDIA_VOLUME_DOWN"
    MEDIA_SET_VOLUME = "MEDIA_SET_VOLUME"
    MEDIA_MUTE = "MEDIA_MUTE"
    MEDIA_UNMUTE = "MEDIA_UNMUTE"


# Allowed parameter names per action (anything else => REJECTED).
ACTION_PARAMETERS: Final[dict[ActionType, frozenset[str]]] = {
    ActionType.CLIMATE_ON: frozenset(),
    ActionType.CLIMATE_OFF: frozenset(),
    ActionType.CLIMATE_SET_TEMPERATURE: frozenset({"temperature_c"}),
    ActionType.CLIMATE_GET_STATUS: frozenset(),
    ActionType.MEDIA_VOLUME_UP: frozenset({"step"}),
    ActionType.MEDIA_VOLUME_DOWN: frozenset({"step"}),
    ActionType.MEDIA_SET_VOLUME: frozenset({"volume"}),
    ActionType.MEDIA_MUTE: frozenset(),
    ActionType.MEDIA_UNMUTE: frozenset(),
}

# Level 4: never supported, whatever the adapter.
SAFETY_CRITICAL_KEYWORDS: Final = (
    "BRAKE",
    "THROTTLE",
    "ACCELERAT",
    "STEER",
    "ENGINE",
    "IGNITION",
    "GEAR",
    "TRANSMISSION",
    "AIRBAG",
    "ABS",
    "STABILITY",
    "TRACTION",
    "CRUISE",
    "AUTOPILOT",
    "SPEED",
)


class Decision(StrEnum):
    ALLOWED = "ALLOWED"
    REJECTED = "REJECTED"


class Reason(StrEnum):
    SAFETY_CRITICAL_FORBIDDEN = "SAFETY_CRITICAL_FORBIDDEN"
    ACTION_NOT_ALLOWED = "ACTION_NOT_ALLOWED"
    ADAPTER_NOT_SUPPORTED = "ADAPTER_NOT_SUPPORTED"
    UNKNOWN_PARAMETER = "UNKNOWN_PARAMETER"
    MISSING_PARAMETER = "MISSING_PARAMETER"
    INVALID_PARAMETER_TYPE = "INVALID_PARAMETER_TYPE"
    OUT_OF_RANGE = "OUT_OF_RANGE"


@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    action: ActionType | None = None
    reason: Reason | None = None
    message: str = ""
    # Validated parameters (only set when ALLOWED by the request check).
    params: dict[str, Any] = field(default_factory=dict)
    # Absolute change to apply (None for read-only actions).
    change: ComfortChange | None = None

    @property
    def allowed(self) -> bool:
        return self.decision is Decision.ALLOWED

    @property
    def read_only(self) -> bool:
        return self.action is ActionType.CLIMATE_GET_STATUS


def _reject(reason: Reason, message: str, action: ActionType | None = None) -> PolicyResult:
    return PolicyResult(Decision.REJECTED, action=action, reason=reason, message=message)


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def sanitize_parameters(action: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """What may be stored in history: only allowlisted keys of a known action,
    only finite numbers/booleans. Free text is never stored (could be personal
    data or a secret)."""
    try:
        allowed = ACTION_PARAMETERS[ActionType(action)]
    except ValueError:
        allowed = frozenset()
    clean: dict[str, Any] = {}
    unknown = 0
    for key, value in parameters.items():
        if key not in allowed:
            unknown += 1
        elif isinstance(value, bool) or (_is_number(value) and math.isfinite(value)):
            clean[key] = value
        elif _is_number(value):
            clean[key] = "<non-finite>"
        else:
            clean[key] = f"<{type(value).__name__}>"
    if unknown:
        clean["_unknown_parameters"] = unknown
    return clean


class SafetyPolicy:
    def check_request(
        self, adapter_type: AdapterType, action: str, parameters: dict[str, Any]
    ) -> PolicyResult:
        """Static checks: action allowlist, adapter, parameter names/types/ranges."""
        upper = action.upper()
        if any(word in upper for word in SAFETY_CRITICAL_KEYWORDS):
            return _reject(
                Reason.SAFETY_CRITICAL_FORBIDDEN,
                "Safety-critical vehicle controls are never supported.",
            )
        try:
            act = ActionType(action)
        except ValueError:
            return _reject(Reason.ACTION_NOT_ALLOWED, "Action is not in the allowed list.")
        if adapter_type is not AdapterType.SIMULATOR:
            return _reject(
                Reason.ADAPTER_NOT_SUPPORTED,
                "Only the SIMULATOR adapter accepts control actions in Phase A.",
                act,
            )
        unknown = set(parameters) - ACTION_PARAMETERS[act]
        if unknown:
            return _reject(Reason.UNKNOWN_PARAMETER, "Unknown parameter(s) for this action.", act)

        if act is ActionType.CLIMATE_SET_TEMPERATURE:
            if "temperature_c" not in parameters:
                return _reject(Reason.MISSING_PARAMETER, "temperature_c is required.", act)
            t = parameters["temperature_c"]
            if not _is_number(t) or not math.isfinite(t):
                return _reject(
                    Reason.INVALID_PARAMETER_TYPE, "temperature_c must be a finite number.", act
                )
            if not TEMP_MIN_C <= t <= TEMP_MAX_C:
                return _reject(
                    Reason.OUT_OF_RANGE,
                    f"temperature_c must be between {TEMP_MIN_C:g} and {TEMP_MAX_C:g} °C.",
                    act,
                )
            if (t / TEMP_STEP_C) != int(t / TEMP_STEP_C):
                return _reject(
                    Reason.OUT_OF_RANGE, "temperature_c must be a multiple of 0.5 °C.", act
                )
            return PolicyResult(Decision.ALLOWED, act, params={"temperature_c": float(t)})

        if act is ActionType.MEDIA_SET_VOLUME:
            if "volume" not in parameters:
                return _reject(Reason.MISSING_PARAMETER, "volume is required.", act)
            v = parameters["volume"]
            if not _is_int(v):
                return _reject(Reason.INVALID_PARAMETER_TYPE, "volume must be an integer.", act)
            if not VOLUME_MIN <= v <= VOLUME_MAX:
                return _reject(
                    Reason.OUT_OF_RANGE,
                    f"volume must be between {VOLUME_MIN} and {VOLUME_MAX}.",
                    act,
                )
            return PolicyResult(Decision.ALLOWED, act, params={"volume": v})

        if act in (ActionType.MEDIA_VOLUME_UP, ActionType.MEDIA_VOLUME_DOWN):
            step = parameters.get("step", VOLUME_STEP_DEFAULT)
            if not _is_int(step):
                return _reject(Reason.INVALID_PARAMETER_TYPE, "step must be an integer.", act)
            if not VOLUME_STEP_MIN <= step <= VOLUME_STEP_MAX:
                return _reject(
                    Reason.OUT_OF_RANGE,
                    f"step must be between {VOLUME_STEP_MIN} and {VOLUME_STEP_MAX}.",
                    act,
                )
            return PolicyResult(Decision.ALLOWED, act, params={"step": step})

        return PolicyResult(Decision.ALLOWED, act)

    def resolve(self, checked: PolicyResult, current: ComfortState) -> PolicyResult:
        """Turn an allowed request into an absolute ComfortChange using the
        adapter's current state; reject if the result would leave safe limits."""
        if not checked.allowed or checked.action is None:
            return checked
        act, p = checked.action, checked.params
        change: ComfortChange | None
        match act:
            case ActionType.CLIMATE_ON:
                change = ComfortChange(climate_power=True)
            case ActionType.CLIMATE_OFF:
                change = ComfortChange(climate_power=False)
            case ActionType.CLIMATE_SET_TEMPERATURE:
                change = ComfortChange(climate_target_c=p["temperature_c"])
            case ActionType.CLIMATE_GET_STATUS:
                change = None
            case ActionType.MEDIA_SET_VOLUME:
                change = ComfortChange(media_volume=p["volume"])
            case ActionType.MEDIA_VOLUME_UP | ActionType.MEDIA_VOLUME_DOWN:
                sign = 1 if act is ActionType.MEDIA_VOLUME_UP else -1
                target = current.media_volume + sign * p["step"]
                if not VOLUME_MIN <= target <= VOLUME_MAX:
                    return _reject(
                        Reason.OUT_OF_RANGE,
                        f"Resulting volume {target} would be outside {VOLUME_MIN}-{VOLUME_MAX}.",
                        act,
                    )
                change = ComfortChange(media_volume=target)
            case ActionType.MEDIA_MUTE:
                change = ComfortChange(media_muted=True)
            case ActionType.MEDIA_UNMUTE:
                change = ComfortChange(media_muted=False)
        return PolicyResult(Decision.ALLOWED, act, params=p, change=change)

    @staticmethod
    def verify(change: ComfortChange | None, after: ComfortState) -> bool:
        """The adapter's read-back state must match every requested value."""
        if change is None:
            return True
        return all(
            getattr(after, name) == value
            for name, value in vars(change).items()
            if value is not None
        )
