# EV Charger Planner

A Streamlit app based on Sheth & Patel (2024), *Strategic Placement of Charging Stations for
Enhanced Electric Vehicle Adoption in San Diego, California*, Journal of Transportation
Technologies 14, 64-81, https://doi.org/10.4236/jtts.2024.141005 (CC BY 4.0), extended to every
US county. It adapts the method; the "Method and limits" page lists the differences.

Pages: US county explorer, Coronado (paper mode), National overview, Method and limits.

## Deploy on Streamlit Community Cloud (free)
1. Create a GitHub repository and upload **the contents of this folder**, so `app.py` is at the top
   level. Include the hidden `.streamlit` folder.
2. Sign in at https://share.streamlit.io with GitHub and choose **Create app**.
3. Select the repository and branch, and set the main file to `app.py`.
4. Open **Advanced settings**, choose **Python 3.12**, then **Deploy**.

No API key or secret is needed: the data is included in `data/`.

## Run locally
    pip install -r requirements.txt
    streamlit run app.py

## Test
    pip install pytest
    python -m pytest -q tests

## Refresh the data
Get a free key at https://developer.nlr.gov/signup/, then:

    rm -rf raw
    python scripts/build_data.py --api-key YOUR_KEY
    python scripts/precompute.py

Commit the updated `data/` folder. Do not commit your key.

## Keeping within the free tier
Only the selected county is loaded, the national view is precomputed, caches are size-limited and
at most two optimisations run at the same time.

## Data sources
- US Census Bureau, 2020 Centers of Population (block group and county).
- Alternative Fuels Data Center, US Department of Energy station database.
