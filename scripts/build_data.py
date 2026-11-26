"""Build the compact data files in data/ from the public sources.

Usage:  python scripts/build_data.py [--raw DIR] [--api-key KEY]
Missing raw files are downloaded into DIR (default: raw/).
"""
import argparse, datetime as dt, json, pathlib, sys, urllib.request

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evcore.model import unit_xyz  # noqa: E402

CENSUS = "https://www2.census.gov/geo/docs/reference/cenpop2020/"
AFDC = ("https://developer.nlr.gov/api/alt-fuel-stations/v1.csv?fuel_type=ELEC&country=US"
        "&status=E&access=public&limit=all&api_key=")


def fetch(path, url):
    if not path.exists():
        print("downloading", path.name)
        urllib.request.urlretrieve(url, path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "raw"))
    ap.add_argument("--api-key", default="DEMO_KEY")
    a = ap.parse_args()
    raw = pathlib.Path(a.raw)
    raw.mkdir(parents=True, exist_ok=True)
    codes = dict(encoding="utf-8-sig", dtype={"STATEFP": str, "COUNTYFP": str})

    bg = pd.read_csv(fetch(raw / "bg.txt", CENSUS + "blkgrp/CenPop2020_Mean_BG.txt"),
                     **{**codes, "dtype": {**codes["dtype"], "TRACTCE": str, "BLKGRPCE": str}})
    co = pd.read_csv(fetch(raw / "co.txt", CENSUS + "county/CenPop2020_Mean_CO.txt"), **codes)
    st = pd.read_csv(fetch(raw / "afdc.csv", AFDC + a.api_key), low_memory=False)

    bg = bg[(bg.POPULATION > 0) & bg.LATITUDE.notna()]
    centers = pd.DataFrame({
        "fips": bg.STATEFP + bg.COUNTYFP, "tract": bg.TRACTCE, "bg": bg.BLKGRPCE,
        "pop": bg.POPULATION.astype("int32"),
        "lat": bg.LATITUDE.astype(float), "lon": bg.LONGITUDE.astype(float),
    }).sort_values(["fips", "tract", "bg"]).reset_index(drop=True)

    counties = pd.DataFrame({
        "fips": co.STATEFP + co.COUNTYFP, "county": co.COUNAME, "state": co.STNAME,
        "pop": co.POPULATION.astype("int32"),
        "lat": co.LATITUDE.astype(float), "lon": co.LONGITUDE.astype(float),
    })
    counties = counties[counties.fips.isin(centers.fips)].sort_values("fips").reset_index(drop=True)

    st = st[(st["EV DC Fast Count"].fillna(0) > 0) & st.Latitude.notna()].copy()
    tree = cKDTree(unit_xyz(centers.lat, centers.lon))
    chord, idx = tree.query(unit_xyz(st.Latitude, st.Longitude))
    # Each charger belongs to the county of its nearest population center (no double counting).
    chargers = pd.DataFrame({
        "fips": centers.fips.to_numpy()[idx], "name": st["Station Name"].astype(str),
        "network": st["EV Network"].fillna("Unknown").astype(str),
        "ports": st["EV DC Fast Count"].astype("int32"),
        "lat": st.Latitude.astype(float), "lon": st.Longitude.astype(float),
    })[chord * 6371.0 < 100].sort_values("fips").reset_index(drop=True)

    out = ROOT / "data"
    out.mkdir(exist_ok=True)
    centers.to_parquet(out / "centers.parquet", index=False, row_group_size=5000)
    counties.to_parquet(out / "counties.parquet", index=False)
    chargers.to_parquet(out / "chargers.parquet", index=False, row_group_size=3000)
    meta = {"charger_snapshot": dt.date.today().isoformat(), "centers": len(centers),
            "counties": len(counties), "population": int(centers["pop"].sum()),
            "charger_sites": len(chargers), "dc_fast_ports": int(chargers.ports.sum())}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    print(meta)


if __name__ == "__main__":
    main()
