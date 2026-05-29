import pandas as pd
import streamlit as st
from controllers.scheduler import format_time, minutes_from_midnight
from models.scenario import Scenario


def _fmt_stop(stop) -> str:
    wait = f"{stop.wait_minutes} min wait" if stop.wait_minutes > 0 else "no wait"
    return f"{stop.station} @ {format_time(stop.charge_start)}  ({wait})"


def render(timelines: dict, scenario: Scenario):
    st.subheader("Per-Bus Timetable")

    rows = []
    for bus in scenario.buses:
        tl = timelines[bus.id]
        departure_min = minutes_from_midnight(bus.departure_time)
        trip_time = tl.arrival_time - departure_min if tl.arrival_time else 0

        charging_stops = "  →  ".join(_fmt_stop(s) for s in tl.charging_stops) if tl.charging_stops else "—"

        rows.append({
            "Bus ID":              bus.id,
            "Operator":            bus.operator,
            "Direction":           f"{bus.origin} → {bus.destination}",
            "Departure":           bus.departure_time,
            "Charging Stops":      charging_stops,
            "Arrival":             format_time(tl.arrival_time) if tl.arrival_time else "—",
            "Total Wait (min)":    tl.total_wait,
            "Trip Time (min)":     trip_time,
        })

    df = pd.DataFrame(rows)

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Charging Stops": st.column_config.TextColumn(width="large"),
            "Bus ID":         st.column_config.TextColumn(width="small"),
            "Operator":       st.column_config.TextColumn(width="small"),
            "Direction":      st.column_config.TextColumn(width="medium"),
            "Departure":      st.column_config.TextColumn(width="small"),
            "Arrival":        st.column_config.TextColumn(width="small"),
            "Total Wait (min)":  st.column_config.NumberColumn(width="small"),
            "Trip Time (min)":   st.column_config.NumberColumn(width="small"),
        },
    )

    total_wait = sum(tl.total_wait for tl in timelines.values())
    max_wait   = max(tl.total_wait for tl in timelines.values())
    avg_trip   = sum(
        (tl.arrival_time - minutes_from_midnight(b.departure_time))
        for b, tl in ((b, timelines[b.id]) for b in scenario.buses)
        if tl.arrival_time
    ) // len(scenario.buses)

    c1, c2, c3 = st.columns(3)
    c1.metric("Total Network Wait", f"{total_wait} min")
    c2.metric("Max Single Bus Wait", f"{max_wait} min")
    c3.metric("Avg Trip Time", f"{avg_trip} min")
