"""How late will a NYC capital project finish?

The IE 310 project's app (Streamlit + pydeck + PuLP). One question at the top, then five tabs:
Predict (a calculator), Map, Where to step in (the oversight optimizer), What's linked to delays,
and About the data. Each tab lives in its own module in app_tabs/.

It reads only the small files in app_data/ (built by code/10_build_app_data.py), so it runs
without MySQL and can be hosted free on Streamlit Community Cloud.

    streamlit run app.py
"""
import streamlit as st

from app_tabs import about, analysis, map_tab, oversight, predict
from app_tabs import common as c

TABS = ["Predict", "Map", "Where to step in", "What's linked to delays", "About the data"]


def header(p):
    st.title("How late will a NYC capital project finish?")
    st.markdown(f"Estimates how late a City capital project is likely to run, from {len(p):,} projects tracked "
                "May 2023 to May 2026, and suggests where extra oversight would help most.")
    plan = oversight.current_plan()
    if plan["feasible"]:
        st.caption(f":material/assignment: **Oversight recommendation:** with {plan['staff_hours']:,} staff hours, "
                   f"the model would watch {len(plan['chosen'])} projects first. See *Where to step in*.")


def main():
    st.set_page_config(page_title="NYC Capital Project Delays", page_icon=":material/apartment:", layout="wide")
    p = c.load_projects()
    calc = c.load_calculator()
    c.keep_widget_state({**predict.defaults(p, calc), **map_tab.DEFAULTS, **oversight.DEFAULTS,
                         **analysis.DEFAULTS})
    colors = c.theme()
    header(p)
    # on_change="rerun" + .open: only the open tab's code runs, so the map is never drawn in a
    # hidden tab; bind="query-params" puts the open tab in the URL, so each tab has its own link
    tabs = st.tabs(TABS, key="tab", on_change="rerun", bind="query-params")
    draw = [lambda: predict.render(p, calc), lambda: map_tab.render(p, colors),
            lambda: oversight.render(p, colors), lambda: analysis.render(p, calc, colors),
            lambda: about.render(p, calc)]
    for tab, draw_tab in zip(tabs, draw):
        if tab.open:
            with tab:
                draw_tab()


main()
