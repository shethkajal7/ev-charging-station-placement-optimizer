"""Read the data files; only the rows for one county are loaded at a time."""
import json
import pathlib

import pandas as pd

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


def meta():
    return json.loads((DATA / "meta.json").read_text())


def counties():
    return pd.read_parquet(DATA / "counties.parquet")


def county_centers(fips: str):
    return pd.read_parquet(DATA / "centers.parquet", filters=[("fips", "==", fips)])


def county_chargers(fips: str):
    return pd.read_parquet(DATA / "chargers.parquet", filters=[("fips", "==", fips)])


def national_summary():
    return pd.read_parquet(DATA / "national_summary.parquet")
