import streamlit as st
from controllers.loader import load_all_scenarios
from controllers.scheduler import assign_stations, run_simulation
from views import scenario_view, bus_timetable_view, station_view

st.set_page_config(page_title="Bus Charging Scheduler", layout="wide")
st.title("Bus Charging Scheduler")

scenarios = load_all_scenarios("scenarios/")
scenario_map = {s.name: s for s in scenarios}

selected_name = st.selectbox("Pick a scenario", list(scenario_map.keys()))
scenario = scenario_map[selected_name]
st.caption(scenario.description)

assignments = assign_stations(scenario)
timelines = run_simulation(scenario, assignments)

tab1, tab2, tab3 = st.tabs(["Scenario Input", "Per-Bus Timetable", "Per-Station Order"])

with tab1:
    scenario_view.render(scenario)

with tab2:
    bus_timetable_view.render(timelines, scenario)

with tab3:
    station_view.render(timelines, scenario)
