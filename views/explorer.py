from dataclasses import replace

import numpy as np
import pandas as pd
import streamlit as st

from evcore import ui
from evcore.model import Params

st.title("Where should public EV chargers go?")
st.caption("Pick any US county. Sites are planning estimates from a population model, "
           "not surveyed or buildable locations.")

co = ui.counties()
states = sorted(co.state.unique())
with st.sidebar:
    state = st.selectbox("State", states, index=states.index("California"))
    in_state = co[co.state == state].sort_values("county")
    names = in_state.county.tolist()
    county = st.selectbox("County or equivalent", names,
                          index=names.index("San Diego") if "San Diego" in names else 0)
    fips = in_state.loc[in_state.county == county, "fips"].iloc[0]

    with st.form("scenario"):
        st.subheader("Scenario")
        ev = st.slider("Vehicles that are electric (%)", 5, 100, 100, 5)
        public = st.slider("Reliance on public charging (%)", 10, 100, 50, 5,
                           help="The paper uses 50 %.")
        miles = st.slider("Miles driven per car per day", 10, 60, 25, 1)
        rate = st.select_slider("Charger speed (miles of range per hour)",
                                [250, 500, 750, 1000], 1000, help="The paper uses 1,000.")
        cap = st.slider("Largest site (chargers)", 4, 40, 12)
        reach = st.slider("Willingness to travel (multiplier)", 0.5, 2.0, 1.0, 0.1,
                          help="Scales the local Gaussian width.")
        existing = st.checkbox("Count existing public DC fast chargers", value=True)
        manual = st.number_input("Number of new sites (0 = automatic)", 0, 3000, 0, 10)
        st.form_submit_button("Update plan", type="primary", width="stretch")

params = Params(ev_share=ev / 100, public_reliance=public / 100, miles_per_day=float(miles),
                charger_miles_per_hour=float(rate), max_per_site=cap, reach=float(reach),
                n_sites=int(manual), use_existing=existing)
centers, chargers = ui.county_inputs(fips)
r = ui.run_county(fips, params)

served = 1 - r["demand_unmet"] / r["demand"] if r["demand"] else 1.0
m = st.columns(5)
m[0].metric("Population (2020)", f"{centers['pop'].sum():,}")
m[1].metric("New sites", f"{len(r['site_index']):,}")
m[2].metric("New chargers", f"{r['site_chargers'].sum():,}")
m[3].metric("Demand served", f"{served:.1%}")
m[4].metric("Avg. trip to a new site", f"{r['mean_km_new'] * 0.621371:.2f} mi",
            help="Straight-line distance, weighted by demand.")
text = (f"Baseline demand is **{r['demand']:,.0f} chargers** if distance did not matter. "
        "Plans need more, because a charger farther away counts for less and each site is "
        "rounded up to whole chargers.")
if existing:
    text += (f" The county's {chargers.ports.sum():,} existing DC fast ports cover "
             f"**{r['existing_served']:,.0f}** of that baseline, using the capacity of about "
             f"{r['existing_used']:,.0f} ports because some drivers are farther away.")
st.markdown(text)
if served < 0.99:
    fix = ("Allow more new sites or set the number back to 0 (automatic)." if manual else
           "Raise the largest site size or willingness to travel. Each population center "
           "can host only one site.")
    st.warning(f"{1 - served:.1%} of demand is not served. {fix}")

sites = centers.iloc[r["site_index"]][["lat", "lon", "tract"]].reset_index(drop=True)
sites["chargers"] = r["site_chargers"]
sites = sites.sort_values("chargers", ascending=False).reset_index(drop=True)

pts = centers[["lat", "lon", "pop"]].copy()
pts["served"] = r["served_share"]
pts["color"] = [ui.GREY if s >= 0.99 else ui.ORANGE for s in pts.served]
pts["label"] = [f"{p:,} residents\n{s:.0%} of demand served" for p, s in zip(pts["pop"], pts.served)]
new = sites.assign(label=[f"Proposed site: {c} chargers" for c in sites.chargers],
                   size=60 + 25 * sites.chargers)
old = chargers.assign(label=[f"Existing: {n}\n{p} DC fast ports ({w})"
                             for n, p, w in zip(chargers["name"], chargers.ports, chargers.network)])

show = st.multiselect("Map layers", ["Proposed sites", "Population centers", "Existing chargers"],
                      ["Proposed sites", "Population centers", "Existing chargers"])
layers = []
if "Population centers" in show:
    layers.append(ui.dots(pts, "color", 120, 2, 5, 0.45))
if "Existing chargers" in show:
    layers.append(ui.dots(old, [20, 20, 20], 100, 3, 7, 0.9))
if "Proposed sites" in show:
    layers.append(ui.dots(new, ui.BLUE, "size", 3, 18, 0.75))
ui.show_map(layers, centers.lat, centers.lon)
st.caption("Blue: proposed sites (larger = more chargers). Black: existing DC fast sites. "
           "Small grey: population centers served. Orange: population centers under 99 % served.")

st.subheader("Proposed sites")
if sites.empty:
    st.info("No new sites are needed under this scenario.")
else:
    table = sites.assign(map=ui.maps_link(sites.lat, sites.lon)).rename(columns={"tract": "census tract"})
    st.dataframe(table[["chargers", "lat", "lon", "census tract", "map"]], hide_index=True,
                 width="stretch", height=320,
                 column_config={"map": st.column_config.LinkColumn("map", display_text="open")})
    st.download_button("Download sites (CSV)", table.to_csv(index=False),
                       f"ev_sites_{fips}.csv", "text/csv")

st.subheader("How many sites are enough?")
auto_key = (fips, replace(params, n_sites=0))
if st.button("Compare site counts"):
    st.session_state["sweep"] = auto_key
if st.session_state.get("sweep") == auto_key:
    base = len(ui.run_county(*auto_key)["site_index"])
    if base == 0:
        st.info("Existing chargers already cover this scenario.")
    else:
        rows = []
        for share in (0.25, 0.5, 0.75, 1.0, 1.25):
            n = max(1, round(base * share))
            s = ui.run_county(fips, replace(params, n_sites=n))
            rows.append({"sites allowed": n, "demand served (%)": 100 * (1 - s["demand_unmet"] / s["demand"]),
                         "new chargers": int(s["site_chargers"].sum())})
        sweep = pd.DataFrame(rows).drop_duplicates("sites allowed")
        a, b = st.columns(2)
        a.line_chart(sweep, x="sites allowed", y="demand served (%)")
        b.line_chart(sweep, x="sites allowed", y="new chargers")
        st.dataframe(sweep.round(1), hide_index=True, width="stretch")
        st.caption("Manual site counts use a simpler placement than automatic mode, "
                   "so the two can differ slightly at the same count.")
