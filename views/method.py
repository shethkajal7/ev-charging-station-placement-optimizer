import streamlit as st

from evcore import ui

meta = ui.meta()
st.title("Method and limits")
st.markdown(f"""
Based on Sheth, K. and Patel, D. (2024), *Strategic Placement of Charging Stations for Enhanced
Electric Vehicle Adoption in San Diego, California*, Journal of Transportation Technologies 14, 64-81,
[doi:10.4236/jtts.2024.141005](https://doi.org/10.4236/jtts.2024.141005) (CC BY 4.0).
This app adapts the method and is not endorsed by the authors.

### Demand
Chargers needed = population × cars per person (2 / 2.73) × EV share × miles per day
÷ (charger speed × 24) × public reliance × 1.25 (opportunity charging) × 1.6 (downtime).
At the paper's defaults this is about one charger per 1,310 residents. The factors come from the
paper's San Diego assumptions and are applied to every county.

### Willingness to travel
A charger at distance *d* counts as w = exp(−(d/σ)²) of a charger. σ is the distance to the 8th
nearest population center, kept between 1.11 km (the paper's urban value) and 25 km, times the
slider. Pairs with w below 0.1 are treated as out of reach.

### Where this differs from the paper
| Paper | County explorer |
|---|---|
| Genetic algorithm and local solver over positions and sizes | Weighted clustering and coverage to pick sites, then a linear program for sizes |
| One β, tuned for Coronado | Width varies with population density |
| Constraint on each station's total willingness (g2) | Demand is allocated explicitly, so supply is not counted twice |
| Free positions, snapped to roads afterwards | Sites are chosen among population centers |
| Distances in degrees | Straight-line distances on the globe |
| Existing chargers ignored | Optionally counted |

The Coronado page keeps the paper's formulation (without road snapping).

### What is not modeled
- Roads, driving time, land availability, parking, zoning, cost and electrical grid capacity.
  A proposed point is a neighbourhood to investigate, **not a buildable site**.
- Commuters, visitors, highway travel and charging across county lines.
- Differences in home charging between neighbourhoods or counties.
- Each population center can host at most one new site, so a small site size combined with very
  high demand leaves some demand unserved (the app warns when this happens).
- Site selection is a fast heuristic, so plans are good candidates but not proven optimal.
- Existing DC fast ports of any power level are each counted as one full charger, which can
  overstate what slower ones deliver. Level 2 chargers are not counted.

### Data
- US Census Bureau, 2020 Centers of Population by block group:
  {meta['centers']:,} populated centers, {meta['population']:,} residents,
  {meta['counties']:,} counties and equivalents.
- Alternative Fuels Data Center (US Department of Energy station database), public, open DC fast
  sites: {meta['charger_sites']:,} sites and {meta['dc_fast_ports']:,} ports,
  snapshot {meta['charger_snapshot']}. Each is assigned to the county of its nearest population center.
""")
