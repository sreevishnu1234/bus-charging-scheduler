import pandas as pd
import streamlit as st
from controllers.scheduler import format_time
from models.scenario import Scenario


def render(timelines: dict, scenario: Scenario):
    st.subheader("Per-Station Charging Order")

    station_ids = sorted(s.id for s in scenario.stations)

    for station_id in station_ids:
        stops = []
        for bus_id, tl in timelines.items():
            for stop in tl.charging_stops:
                if stop.station == station_id:
                    stops.append({
                        "Order":        0,
                        "Bus ID":       bus_id,
                        "Operator":     tl.bus.operator,
                        "Direction":    f"{tl.bus.origin} → {tl.bus.destination}",
                        "Arrived":      format_time(stop.arrival_time),
                        "Waited (min)": stop.wait_minutes,
                        "Charged":      f"{format_time(stop.charge_start)} – {format_time(stop.charge_end)}",
                        "_sort":        stop.charge_start,
                    })

        st.markdown(f"#### Station {station_id}")

        if not stops:
            st.caption("No buses charged here.")
            continue

        stops.sort(key=lambda r: r["_sort"])
        for i, row in enumerate(stops, start=1):
            row["Order"] = i

        df = pd.DataFrame(stops).drop(columns=["_sort"])

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Order":        st.column_config.NumberColumn(width="small"),
                "Bus ID":       st.column_config.TextColumn(width="small"),
                "Operator":     st.column_config.TextColumn(width="small"),
                "Direction":    st.column_config.TextColumn(width="medium"),
                "Arrived":      st.column_config.TextColumn(width="small"),
                "Waited (min)": st.column_config.NumberColumn(width="small"),
                "Charged":      st.column_config.TextColumn(width="medium"),
            },
        )
