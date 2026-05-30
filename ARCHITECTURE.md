# Architecture

## Scheduling approach

**Discrete-event simulation with weighted priority queues.**

Each bus generates timed events (arrive at station, charger free). The engine
processes events in chronological order using a min-heap. When a bus arrives and
the charger is free it charges immediately (always 25 minutes, always to full).
When the charger is busy the bus joins that station's waiting queue. When the
charger frees, the highest-priority waiting bus goes next.

Priority is a weighted sum of three soft rules — weights come from the scenario
JSON, never hardcoded:

```
score = w_individual × bus_accumulated_wait
      + w_operator   × average_wait_of_operator_fleet
      + w_overall    × cascade_risk_at_next_station
```

Higher score charges first.

**Why discrete-event simulation and not alternatives:**

| Alternative | Why it was ruled out |
|---|---|
| Greedy by arrival time | Pure FIFO — cannot weigh operator fairness or cascade risk at all |
| Constraint programming (OR-Tools, Z3) | Overkill for 20 buses; hard to make weights tunable; adding a new rule means reformulating the entire model |
| Linear programming | Soft rules become non-linear once queue dynamics enter — LP cannot capture "who is waiting when the charger frees" |
| Discrete-event simulation | Any rule is just a function of state at dispatch time. Add a rule = append a callable. Engine stays ~60 lines regardless of how many rules exist. Scales to thousands of buses at O(n log n). Mirrors reality. |

---

## Data structures used

| Where | Data structure | Why |
|---|---|---|
| Global event loop | `heapq` | O(log n) insert and pop by time — standard for event-driven simulation |
| Station waiting queue | `SortedList` (sortedcontainers) | O(log n) insert and remove by priority key; keeps queue ordered without full re-sort |
| Charger occupancy | `IntervalTree` (intervaltree) | Stores each charging slot as `[start, end)`. `tree[t]` returns all overlapping intervals in O(log n + k). Naturally handles N chargers — just count overlapping intervals vs. capacity |
| Bus state | `dict[str, dict]` | Mutable per-bus state. New fields (e.g. driver shift, priority flag) are added as dict keys with zero structural change |
| Route | `NetworkX DiGraph` | Distance and path queries between any two stops via `shortest_path`. Adding a new station = add edges to the graph |
| Rules | `list[Callable]` | Engine sums the score of every callable. Adding a rule = append a function. Engine never changes |

---

## MVC structure

| Layer | Files | Responsibility |
|---|---|---|
| Model | `models/scenario.py` | Plain dataclasses — Bus, Station, Scenario, BusTimeline, ChargingStop |
| Controller | `controllers/loader.py` | JSON → Scenario dataclass |
| Controller | `controllers/scheduler.py` | Station assignment + event simulation + rules |
| View | `views/scenario_view.py` | Render scenario input table |
| View | `views/bus_timetable_view.py` | Render per-bus timetable |
| Entry point | `app.py` | Wire MVC together, Streamlit shell |

---

## Data structure design

Every scenario is a self-contained JSON file. The scheduler reads only the file —
nothing about the route, physics, stations, or weights is hardcoded in Python.

```json
{
  "scenario_id": "scenario_1",
  "name": "Scenario 1 - Even Spacing",
  "description": "...",
  "route": {
    "stops": ["Bengaluru", "A", "B", "C", "D", "Kochi"],
    "segments": [
      { "from": "Bengaluru", "to": "A", "distance_km": 100 },
      { "from": "A", "to": "B", "distance_km": 120 }
    ]
  },
  "physics": {
    "battery_range_km": 240,
    "charge_duration_min": 25,
    "speed_kmh": 60
  },
  "stations": [
    { "id": "A", "chargers": 1 },
    { "id": "B", "chargers": 1 }
  ],
  "weights": {
    "individual": 1.0,
    "operator":   1.0,
    "overall":    1.0
  },
  "buses": [
    { "id": "bus-BK-01", "operator": "kpn", "origin": "Bengaluru",
      "destination": "Kochi", "departure_time": "19:00" }
  ]
}
```

---

## Anticipated future changes — handled without code changes

| Change | How the design handles it |
|---|---|
| New intermediate station | Add to `stops`, `segments`, `stations`. The NetworkX graph and station assignment algorithm auto-discover it. |
| Remove a station | Remove from those lists. |
| Change a segment distance | Edit `distance_km`. NetworkX path queries pick it up instantly. |
| Multiple chargers at a station | Change `"chargers": 1` to N. IntervalTree counts overlapping intervals — N chargers means `len(tree[t]) < N` is the free-slot check. |
| New operator | Any string in `bus.operator`. No enum or whitelist anywhere. |
| More buses | Append to `buses` array. |
| New scenario | Drop a new JSON file in `scenarios/`. Appears in the dropdown automatically. |
| Change speed | Edit `physics.speed_kmh`. |
| Change battery range | Edit `physics.battery_range_km`. Station assignment re-evaluates valid stop combinations automatically. |
| Change charge duration | Edit `physics.charge_duration_min`. |
| New soft rule with tunable weight | Add key to `weights` in JSON + one callable in `make_rules()`. |
| Multiple routes sharing a station | Station IDs are plain strings. Two different routes can reference the same station ID — the IntervalTree tracks real occupancy regardless of which route books it. |
| Time-of-day electricity costs | Add `"cost_schedule"` to a station definition. A new rule reads it and penalises charging during peak hours. |
| Priority buses | Add `"priority": true` to a bus object. A new rule gives it a scoring bonus. |
| Driver shift limits | Add `"max_trip_minutes"` to a bus. A pre-flight validator checks it before the simulation runs. |
| Different bus battery sizes | Add `"battery_range_km"` to individual bus objects. Station assignment reads per-bus range instead of global physics. |

---

## How to change a weight

Edit the `weights` block in the relevant scenario JSON file:

```json
"weights": { "individual": 1.0, "operator": 2.0, "overall": 1.0 }
```

Reload the app. That is the entire change.

---

## How to add a new rule

**Step 1** — add a weight key to the scenario JSON:

```json
"weights": {
  "individual":   1.0,
  "operator":     1.0,
  "overall":      1.0,
  "priority_bus": 2.0
}
```

**Step 2** — append one callable to `make_rules()` in `controllers/scheduler.py`:

```python
def make_rules(bus_map, charger_trees, assignments, next_idx, G, speed, charge_duration):

    # ... existing rules above ...

    def rule_priority_bus(bus_id, state, weights, current_time):
        is_priority = bus_map[bus_id].operator == "vip"
        return weights.get("priority_bus", 0.0) * (1 if is_priority else 0)

    return [rule_individual, rule_operator, rule_overall, rule_priority_bus]
```

Rule signature: `(bus_id, state, weights, current_time) -> float`

The engine calls every callable in the list and sums the scores. It never needs
to know what rules exist or how many there are.

---

## How rule_overall works (cascade-risk)

Since all charging takes exactly 25 minutes, the order at a single station does
not change that station's total wait — the sum is the same regardless of order.
True "minimize total network time" is a downstream problem: delaying a bus here
means it arrives at its next station 25 minutes later, potentially hitting a jam.

`rule_overall` uses the live `IntervalTree` to check downstream congestion:

```python
arrival_if_charged_now = current_time + charge_duration + travel_to_next_station
arrival_if_delayed     = arrival_if_charged_now + charge_duration

cascade_risk = max(0, len(tree[arrival_if_delayed]) - len(tree[arrival_if_now]))
```

**Known limitation:** With the current scenarios (2 charging stops per bus,
220 km travel between stops = 220 min), all committed charging intervals in the
IntervalTree end at or before `current_time + 25`. But `arrival_if_charged_now`
is at least `current_time + 50` (25 charge + travel). So the tree always shows
zero occupancy at future arrival times — `cascade_risk` is structurally 0 for
this data.

The rule activates naturally with denser networks: more stations, tighter battery
range (forcing 3+ stops per bus), or multiple chargers per station (where delta
can exceed 1). The architecture is correct; the current scenario data does not
create the conditions it needs.

---

## Bidirectional traffic on shared stations

The route is stored as a `NetworkX DiGraph` with edges added in **both directions**
for every segment:

```python
G.add_edge(seg["from"], seg["to"], distance_km=seg["distance_km"])
G.add_edge(seg["to"],   seg["from"], distance_km=seg["distance_km"])
```

This means KB buses (Kochi→Bengaluru) can path-find just as BK buses can.
`nx.shortest_path(G, "Kochi", "Bengaluru")` returns `[Kochi, D, C, B, A, Bengaluru]`
and station assignment correctly gives KB buses stops in that order (e.g. D→B or C→A).
All 5 scenarios with KB buses have been verified to produce sensible charging plans
and arrival times.

An undirected `nx.Graph` would behave identically here since distances are symmetric.
The DiGraph was chosen because the route has conceptual direction and a directed
model generalises better if one-way segments are added in future.

---

## Station assignment load spread (Scenario 5)

Pre-assignment uses greedy load balancing across all valid 2-stop combinations.
For Scenario 5 (worst-case, 20 buses):

```
BK buses: 5 × {A,C}  +  5 × {B,D}     — split evenly across both pairs
KB buses: 5 × {C,A}  +  5 × {D,B}     — mirrored for return direction
```

A and D are never idle while B and C are overloaded. The assignment is
pre-computed and not re-optimised after cascade delays — a deliberate trade-off
for simplicity. If a bus accumulates wait at its first stop, its second-stop
timing shifts, but the station choice does not change. This is documented and
defensible: re-optimisation would require iterative simulation which adds
significant complexity for marginal gain at 20 buses.

---

## Assumptions

- Speed is 60 km/h throughout (100 km = 100 min travel, 120 km = 120 min).
- Charging always fills the battery to full and always takes exactly 25 minutes.
- Station assignment is pre-computed before the simulation runs. It is not
  re-optimised after cascade delays — a deliberate trade-off for simplicity and
  speed. Defensible because the assignment already balances load across chargers.
- When priority scores are exactly equal, the bus that arrived earlier at the
  station charges first (fair FIFO fallback).
- Priority scores are recomputed at dispatch time (when the charger frees), not
  at arrival time, so waits accumulated at earlier stops are reflected correctly.
- Buses cannot skip a pre-assigned charging stop mid-trip even if their remaining
  range would allow it.
- Bengaluru and Kochi are origin/destination endpoints only and are not part of
  the charging scheduling problem.
