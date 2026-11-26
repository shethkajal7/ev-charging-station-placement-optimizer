import numpy as np
import pandas as pd
import streamlit as st

from evcore import paper, ui

PAPER_TABLE5 = {3: 3354.00, 4: 2692.10, 5: 1621.00, **{n: 1499.94 for n in range(6, 13)}}

st.title("Coronado: the paper's test case")
st.markdown("Sheth & Patel (2024), *Journal of Transportation Technologies* 14, 64-81, "
            "[doi:10.4236/jtts.2024.141005](https://doi.org/10.4236/jtts.2024.141005) (CC BY 4.0). "
            "Re-implemented in Python, so results are close in behaviour but not identical.")

centers, _ = ui.county_inputs("06073")
town = centers[centers.tract.isin(paper.CORONADO_TRACTS)].reset_index(drop=True)

with st.sidebar:
    with st.form("paper"):
        n = st.slider("Charging stations (N)", 1, 12, 6)
        beta = st.select_slider("Gaussian coefficient β (degrees²)",
                                [0.00005, 0.0001, 0.0002, 0.0005, 0.001], 0.0001,
                                format_func=lambda v: f"{v:g}")
        basis = st.radio("Population total", ["Paper (24,697)", f"2020 Census ({town['pop'].sum():,})"])
        g2 = st.checkbox("Apply the second constraint (g2)", True,
                         help="Limits each station's total willingness weight to 1.")
        starts = st.slider("Random starts", 10, 100, 60, 10)
        st.form_submit_button("Optimise", type="primary", width="stretch")

total_pop = paper.PAPER_POPULATION if basis.startswith("Paper") else int(town["pop"].sum())
demand = town["pop"].to_numpy() * total_pop / town["pop"].sum() / 20      # paper's unit: 20 people
args = (town.lat.to_numpy(), town.lon.to_numpy(), demand)
r = ui.run_paper(*args, n, beta, starts, g2)

if r is None:
    st.error(f"No feasible solution with N = {n} and these settings. The paper also found none for "
             "N = 1 or 2. Try more stations, a larger β or more random starts.")
else:
    chargers = np.ceil(r["x"] * 20 / 1300 - 1e-6).astype(int)
    m = st.columns(4)
    m[0].metric("Total supply f (paper units)", f"{r['total']:,.1f}")
    m[1].metric("Chargers (rounded up per station)", int(chargers.sum()))
    m[2].metric("Feasible starts", f"{r['feasible']} / {r['starts']}")
    m[3].metric("Starts reaching the best", r["hits"])
    if n == 6 and beta == 0.0001 and g2 and basis.startswith("Paper"):
        st.info(f"The paper reports f = {paper.PAPER_TOTAL:,} and 25 chargers for these settings. "
                "Differences are expected: 2020 block groups instead of 2018, a different optimiser, "
                "and the paper's demand file is not published.")
    if not g2:
        st.warning(f"Without g2, one unit of supply can count toward several areas at once. Total demand "
                   f"is {demand.sum():,.0f} units, so a total below that is double counting.")

    table = pd.DataFrame({"station": np.arange(1, n + 1), "lat": r["lat"], "lon": r["lon"],
                          "supply x": r["x"].round(1), "chargers": chargers})
    stations = table.assign(label=[f"Station {s}: {c} chargers" for s, c in zip(table.station, chargers)],
                            size=60 + 30 * chargers)
    people = town.assign(label=[f"Population center: {p:,} residents (2020)" for p in town["pop"]])
    ui.show_map([ui.dots(people, ui.GREY, 90, 4, 9), ui.dots(stations, ui.BLUE, "size", 5, 22, 0.75)],
                np.r_[town.lat, r["lat"]], np.r_[town.lon, r["lon"]], height=500)
    st.caption("Grey: 16 block group population centers. Blue: optimised stations. Stations are not "
               "snapped to roads, so some can fall in water, as the paper also observed.")
    st.dataframe(table, hide_index=True, width="stretch")

st.subheader("Station count study (the paper's Table 5)")
key = (beta, basis, g2, starts)
if st.button("Run N = 1 to 12"):
    st.session_state["paper_sweep"] = key
if st.session_state.get("paper_sweep") == key:
    bar = st.progress(0.0)
    rows = []
    for k in range(1, 13):
        s = ui.run_paper(*args, k, beta, starts, g2)
        rows.append({"N": k, "this app": None if s is None else round(s["total"], 1),
                     "paper": PAPER_TABLE5.get(k)})
        bar.progress(k / 12)
    bar.empty()
    sweep = pd.DataFrame(rows)
    st.line_chart(sweep, x="N", y=["this app", "paper"])
    st.dataframe(sweep, hide_index=True, width="stretch")
    st.caption("Blank means no feasible solution (the paper reports none for N = 1 and 2). "
               "Paper values apply to its default settings only.")
