import heapq
import networkx as nx
from sortedcontainers import SortedList
from intervaltree import IntervalTree

from models.scenario import Scenario, BusTimeline, ChargingStop


def minutes_from_midnight(time_str):
    h, m = time_str.split(":")
    return int(h) * 60 + int(m)


def format_time(minutes):
    h = (minutes // 60) % 24
    m = minutes % 60
    day = minutes // (60 * 24)
    suffix = f" (+{day}d)" if day > 0 else ""
    return f"{h:02d}:{m:02d}{suffix}"


def build_route_graph(scenario):
    G = nx.DiGraph()
    for seg in scenario.segments:
        G.add_edge(seg["from"], seg["to"], distance_km=seg["distance_km"])
        G.add_edge(seg["to"], seg["from"], distance_km=seg["distance_km"])
    return G


def route_km(G, a, b):
    return nx.shortest_path_length(G, a, b, weight="distance_km")


def route_stops(G, a, b):
    return nx.shortest_path(G, a, b, weight="distance_km")


def travel_minutes(G, a, b, speed):
    return round(route_km(G, a, b) / speed * 60)


def find_valid_station_sets(bus, scenario, G):
    battery = scenario.physics["battery_range_km"]
    charging_ids = {s.id for s in scenario.stations}
    ordered = [s for s in route_stops(G, bus.origin, bus.destination) if s in charging_ids]

    def gap_ok(a, b):
        return route_km(G, a, b) <= battery

    valid = []
    n = len(ordered)
    for mask in range(1, 1 << n):
        chosen = [ordered[i] for i in range(n) if mask & (1 << i)]
        pts = [bus.origin] + chosen + [bus.destination]
        if all(gap_ok(pts[i], pts[i + 1]) for i in range(len(pts) - 1)):
            valid.append(chosen)

    valid.sort(key=lambda s: (len(s), s))
    return valid


def assign_stations(scenario):
    G = build_route_graph(scenario)
    load = {s.id: 0 for s in scenario.stations}
    assignments = {}

    for bus in scenario.buses:
        options = find_valid_station_sets(bus, scenario, G)
        if not options:
            raise ValueError(f"No valid charging plan for {bus.id}")

        min_stops = len(options[0])
        candidates = [s for s in options if len(s) == min_stops]
        best = min(candidates, key=lambda stops: sum(load[s] for s in stops))

        assignments[bus.id] = best
        for s in best:
            load[s] += 1

    return assignments


def make_rules(bus_map, charger_trees, assignments, next_idx, G, speed, charge_time):
    # Each rule: (bus_id, state, weights, now) -> float. Higher = charge first.

    def rule_individual(bus_id, state, weights, now):
        return weights.get("individual", 1.0) * state[bus_id]["total_wait"]

    def rule_operator(bus_id, state, weights, now):
        op = bus_map[bus_id].operator
        waits = [d["total_wait"] for d in state.values() if d["operator"] == op]
        avg = sum(waits) / len(waits) if waits else 0
        return weights.get("operator", 1.0) * avg

    def rule_overall(bus_id, state, weights, now):
        # Does delaying this bus by one charge cycle make its next stop busier?
        # If yes, get it out now before the downstream jam forms.
        idx = next_idx[bus_id]
        stops = assignments[bus_id]
        if idx + 1 >= len(stops):
            return 0.0

        next_stop = stops[idx + 1]
        travel = travel_minutes(G, state[bus_id]["current_station"], next_stop, speed)
        arrive_now = now + charge_time + travel
        arrive_late = arrive_now + charge_time

        congestion_delta = len(charger_trees[next_stop][arrive_late]) - len(charger_trees[next_stop][arrive_now])
        return weights.get("overall", 1.0) * max(0, congestion_delta)

    return [rule_individual, rule_operator, rule_overall]


def compute_priority(bus_id, state, weights, rules, now=0):
    return sum(rule(bus_id, state, weights, now) for rule in rules)


def run_simulation(scenario, assignments):
    G = build_route_graph(scenario)
    speed = scenario.physics["speed_kmh"]
    charge_time = scenario.physics["charge_duration_min"]
    capacity = {s.id: s.chargers for s in scenario.stations}
    bus_map = {b.id: b for b in scenario.buses}

    charger_slots = {s.id: IntervalTree() for s in scenario.stations}
    queues = {s.id: SortedList(key=lambda x: (x[0], x[1], x[2])) for s in scenario.stations}

    state = {
        bus.id: {
            "operator": bus.operator,
            "total_wait": 0,
            "charging_stops": [],
            "arrival_time": 0,
            "current_station": None,
        }
        for bus in scenario.buses
    }

    next_idx = {b.id: 0 for b in scenario.buses}
    arrived_at = {}  # (bus_id, station_id) -> time

    rules = make_rules(bus_map, charger_slots, assignments, next_idx, G, speed, charge_time)

    seq = 0
    events = []

    def push(t, kind, data):
        nonlocal seq
        heapq.heappush(events, (t, seq, kind, data))
        seq += 1

    def is_free(station_id, t):
        return len(charger_slots[station_id][t]) < capacity[station_id]

    def do_charge(bus_id, station_id, start):
        finish = start + charge_time
        arrival = arrived_at[(bus_id, station_id)]

        stop = ChargingStop(
            station=station_id,
            arrival_time=arrival,
            wait_minutes=start - arrival,
            charge_start=start,
            charge_end=finish,
        )
        state[bus_id]["charging_stops"].append(stop)
        state[bus_id]["total_wait"] += stop.wait_minutes
        charger_slots[station_id][start:finish] = True

        idx = next_idx[bus_id]
        next_idx[bus_id] = idx + 1
        plan = assignments[bus_id]

        if idx + 1 < len(plan):
            push(finish + travel_minutes(G, station_id, plan[idx + 1], speed), "arrive", (bus_id, plan[idx + 1]))
        else:
            dest = bus_map[bus_id].destination
            state[bus_id]["arrival_time"] = finish + travel_minutes(G, station_id, dest, speed)

        push(finish, "free", station_id)

    def dispatch(station_id, now):
        q = queues[station_id]
        if not q:
            return
        # Re-score live so cascade risk reflects what's already been booked
        best = max(q, key=lambda x: compute_priority(x[2], state, scenario.weights, rules, now))
        q.remove(best)
        do_charge(best[2], station_id, now)

    for bus in scenario.buses:
        t0 = minutes_from_midnight(bus.departure_time)
        first = assignments[bus.id][0]
        push(t0 + travel_minutes(G, bus.origin, first, speed), "arrive", (bus.id, first))

    while events:
        now, _, kind, data = heapq.heappop(events)

        if kind == "arrive":
            bus_id, station_id = data
            arrived_at[(bus_id, station_id)] = now
            state[bus_id]["current_station"] = station_id

            if is_free(station_id, now):
                do_charge(bus_id, station_id, now)
            else:
                score = compute_priority(bus_id, state, scenario.weights, rules, now)
                queues[station_id].add((-score, now, bus_id))

        elif kind == "free":
            station_id = data
            if is_free(station_id, now):
                dispatch(station_id, now)

    return {
        bus_id: BusTimeline(
            bus=bus_map[bus_id],
            charging_stops=d["charging_stops"],
            arrival_time=d["arrival_time"],
            total_wait=d["total_wait"],
        )
        for bus_id, d in state.items()
    }
