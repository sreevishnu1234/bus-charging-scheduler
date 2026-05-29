from dataclasses import dataclass, field


@dataclass
class Bus:
    id: str
    operator: str
    origin: str
    destination: str
    departure_time: str  # "19:00"


@dataclass
class Station:
    id: str
    chargers: int


@dataclass
class Scenario:
    scenario_id: str
    name: str
    description: str
    stops: list
    segments: list   # [{from, to, distance_km}, ...]
    physics: dict    # battery_range_km, charge_duration_min, speed_kmh
    stations: list
    weights: dict    # individual, operator, overall
    buses: list


@dataclass
class ChargingStop:
    station: str
    arrival_time: int    # minutes from midnight
    wait_minutes: int
    charge_start: int
    charge_end: int


@dataclass
class BusTimeline:
    bus: Bus
    charging_stops: list = field(default_factory=list)
    arrival_time: int = 0   # minutes from midnight
    total_wait: int = 0
