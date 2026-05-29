import json
import os
from models.scenario import Bus, Station, Scenario


def load_scenario(filepath: str) -> Scenario:
    with open(filepath, "r") as f:
        data = json.load(f)

    buses = [
        Bus(
            id=b["id"],
            operator=b["operator"],
            origin=b["origin"],
            destination=b["destination"],
            departure_time=b["departure_time"],
        )
        for b in data["buses"]
    ]

    stations = [
        Station(id=s["id"], chargers=s["chargers"])
        for s in data["stations"]
    ]

    return Scenario(
        scenario_id=data["scenario_id"],
        name=data["name"],
        description=data["description"],
        stops=data["route"]["stops"],
        segments=data["route"]["segments"],
        physics=data["physics"],
        stations=stations,
        weights=data["weights"],
        buses=buses,
    )


def load_all_scenarios(folder: str) -> list:
    files = sorted(
        f for f in os.listdir(folder) if f.endswith(".json")
    )
    return [load_scenario(os.path.join(folder, f)) for f in files]
