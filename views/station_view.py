import pandas as pd
import streamlit as st
from controllers.scheduler import format_time
from models.scenario import Scenario


def render(timelines: dict, scenario: Scenario):
    st.subheader("Per-Station Charging Order")

    station_ids = [s.id for s in scenario.stations]

    for station_id in station_ids:
        stops_at_station = []
        for bus_id, tl in timelines.items():
            for stop in tl.charging_stops:
                if stop.station == station_id:
                    stops_at_station.append({
                        "Bus ID": bus_id,
                        "Operator": tl.bus.operator,
                        "Direction": f"{tl.bus.origin} → {tl.bus.destination}",
                        "Arrived": format_time(stop.arrival_time),
                        "Waited (min)": stop.wait_minutes,
                        "Charge Start": format_time(stop.charge_start),
                        "Charge End": format_time(stop.charge_end),
                        "_charge_start_raw": stop.charge_start,
                    })

        st.markdown(f"#### Station {station_id}")
        if stops_at_station:
            stops_at_station.sort(key=lambda r: r["_charge_start_raw"])
            df = pd.DataFrame(stops_at_station).drop(columns=["_charge_start_raw"])
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.caption("No buses charged here in this scenario.")
