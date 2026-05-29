import pandas as pd
import streamlit as st
from models.scenario import Scenario


def render(scenario: Scenario):
    st.subheader("Route")
    st.markdown(f"**{' → '.join(scenario.stops)}**")

    seg_rows = [
        {"Segment": f"{s['from']} → {s['to']}", "Distance (km)": s["distance_km"]}
        for s in scenario.segments
    ]
    seg_df = pd.DataFrame(seg_rows)
    total = sum(s["distance_km"] for s in scenario.segments)
    total_row = pd.DataFrame([{"Segment": "Total", "Distance (km)": total}])
    st.dataframe(pd.concat([seg_df, total_row], ignore_index=True), use_container_width=True, hide_index=True)

    st.subheader("Physics & Weights")
    col1, col2 = st.columns(2)
    with col1:
        p = scenario.physics
        st.markdown(
            f"- Battery range: **{p['battery_range_km']} km**\n"
            f"- Charge time: **{p['charge_duration_min']} min** (always to full)\n"
            f"- Speed: **{p['speed_kmh']} km/h**"
        )
    with col2:
        w = scenario.weights
        st.markdown(
            f"- Individual weight: **{w.get('individual', 1.0)}**\n"
            f"- Operator weight: **{w.get('operator', 1.0)}**\n"
            f"- Overall weight: **{w.get('overall', 1.0)}**"
        )

    st.subheader("Buses")
    rows = [
        {
            "Bus ID": b.id,
            "Operator": b.operator,
            "Direction": f"{b.origin} → {b.destination}",
            "Departure": b.departure_time,
        }
        for b in scenario.buses
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
