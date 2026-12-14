"""One in-memory VehicleSimulator per SIMULATOR vehicle profile.

State is process-local and resets on restart (it is a simulator). The initial
connection state comes from the vehicle's last known ``connection_status``.
"""

import threading
import uuid

from app.adapters.vehicle.base import ConnectionState, VehicleInfo
from app.adapters.vehicle.simulator import Clock, VehicleSimulator, utc_now


class SimulatorRegistry:
    def __init__(self, clock: Clock = utc_now) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._items: dict[uuid.UUID, VehicleSimulator] = {}

    def get(
        self, vehicle_id: uuid.UUID, info: VehicleInfo, initial_connection: ConnectionState
    ) -> VehicleSimulator:
        with self._lock:
            sim = self._items.get(vehicle_id)
            if sim is None:
                sim = VehicleSimulator(clock=self._clock, info=info, connection=initial_connection)
                self._items[vehicle_id] = sim
            else:
                sim.update_info(info)  # profile edits (name, fuel type) apply immediately
            return sim

    def peek(self, vehicle_id: uuid.UUID) -> VehicleSimulator | None:
        with self._lock:
            return self._items.get(vehicle_id)

    def remove(self, vehicle_id: uuid.UUID) -> None:
        with self._lock:
            self._items.pop(vehicle_id, None)
