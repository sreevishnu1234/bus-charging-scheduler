# Bus Charging Scheduler

Streamlit app that schedules electric bus charging across a 540 km route
(Bengaluru → A → B → C → D → Kochi).

Pick a scenario → see the input → see what the scheduler decided.

---

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501 — the scenario dropdown appears immediately.

---

## How to change a weight

Open any scenario file in `scenarios/` and edit the `weights` block:

```json
"weights": {
  "individual": 1.0,
  "operator":   2.0,
  "overall":    1.0
}
```

Save the file and reload the app. No Python changes needed — the engine reads
weights directly from the JSON at runtime.

---

## How to add a new rule

**Step 1** — add a weight key to the scenario JSON:

```json
"weights": {
  "individual":  1.0,
  "operator":    1.0,
  "overall":     1.0,
  "priority_bus": 2.0
}
```

**Step 2** — open `controllers/scheduler.py`, go to `make_rules()`, and append
one callable to the list it returns:

```python
def make_rules(bus_map, charger_trees, assignments, next_idx, G, speed, charge_duration):

    # ... existing rules above ...

    def rule_priority_bus(bus_id, state, weights, current_time):
        # Give a bonus to buses flagged as priority in their data
        is_priority = bus_map[bus_id].operator == "vip"   # or read from a bus field
        return weights.get("priority_bus", 0.0) * (1 if is_priority else 0)

    return [rule_individual, rule_operator, rule_overall, rule_priority_bus]
```

That is the entire change. The engine calls every callable in the list and sums
the scores — it never needs to know what rules exist.

Rule signature: `(bus_id, state, weights, current_time) -> float`

---

## How to add a new scenario

Create `scenarios/scenario_6.json` following the same structure as the existing
files. It appears in the dropdown on next reload — no code change required.

---

## How to extend the world without touching code

| Change | What to edit in JSON |
|---|---|
| New intermediate station | Add to `route.stops`, `route.segments`, and `stations` |
| More chargers at a station | `"chargers": 1` → `"chargers": N` |
| New operator | Any string in `bus.operator` — no whitelist |
| Change a segment distance | Edit `distance_km` in the relevant segment |
| Different speed | `physics.speed_kmh` |
| Different battery range | `physics.battery_range_km` |
| Different charge time | `physics.charge_duration_min` |
| More or fewer buses | Append or remove from `buses` array |
| New scenario | New JSON file in `scenarios/` |
