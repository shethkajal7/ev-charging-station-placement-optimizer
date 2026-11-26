import numpy as np
import streamlit as st

from evcore import ui

st.title("National overview")
st.caption("Precomputed with the default scenario: 100 % electric vehicles, 50 % public reliance, "
           "25 miles a day, 1,000 miles-per-hour chargers, sites of up to 12 chargers. "
           "Includes the 50 states, DC and Puerto Rico.")
df = ui.national_summary()
gap = st.toggle("Count existing public DC fast chargers", True)
tag = "gap" if gap else "all"

m = st.columns(4)
m[0].metric("Baseline demand (chargers)", f"{df.demand.sum():,.0f}")
m[1].metric("New sites", f"{df[f'{tag}_sites'].sum():,}")
m[2].metric("New chargers", f"{df[f'{tag}_chargers'].sum():,}")
m[3].metric("Existing DC fast ports", f"{df.existing_ports.sum():,}")

pts = df.assign(
    size=1500 + 900 * np.sqrt(df[f"{tag}_chargers"]),
    label=[f"{c}, {s}\n{n:,} new chargers at {k:,} sites" for c, s, n, k in
           zip(df.county, df.state, df[f"{tag}_chargers"], df[f"{tag}_sites"])])
ui.show_map([ui.dots(pts, ui.BLUE, "size", 1, 40, 0.6)], [24, 50], [-125, -67], zoom=3.1)
st.caption("One circle per county; area grows with the number of new chargers. Pan to see Alaska, "
           "Hawaii and Puerto Rico.")

by_state = (df.groupby("state")[["pop", "demand", "existing_ports", f"{tag}_sites", f"{tag}_chargers"]]
            .sum().reset_index()
            .rename(columns={"pop": "population", "demand": "baseline demand",
                             "existing_ports": "existing DC fast ports",
                             f"{tag}_sites": "new sites", f"{tag}_chargers": "new chargers"}))
by_state["new chargers per 10,000 people"] = (1e4 * by_state["new chargers"] / by_state.population).round(1)
by_state["baseline demand"] = by_state["baseline demand"].round().astype(int)
by_state = by_state.sort_values("new chargers", ascending=False)
st.dataframe(by_state, hide_index=True, width="stretch")
st.download_button("Download county results (CSV)", df.to_csv(index=False),
                   "ev_county_results.csv", "text/csv")
