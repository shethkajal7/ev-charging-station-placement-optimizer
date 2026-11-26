"""Solve every county with the default scenario, with and without existing chargers."""
import pathlib
import sys
import time
from multiprocessing import Pool

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evcore import data  # noqa: E402
from evcore.model import Params, solve_county  # noqa: E402


def one(fips):
    c, e = data.county_centers(fips), data.county_chargers(fips)
    row = {"fips": fips, "existing_ports": int(e.ports.sum())}
    for tag, use in (("all", False), ("gap", True)):
        r = solve_county(c.lat, c.lon, c["pop"], Params(use_existing=use), e.lat, e.lon, e.ports)
        row.update({f"{tag}_sites": len(r["site_index"]),
                    f"{tag}_chargers": int(r["site_chargers"].sum()),
                    f"{tag}_unmet": r["demand_unmet"]})
        row["demand"] = r["demand"]
        if use:
            row["existing_used"] = r["existing_used"]
            row["existing_served"] = r["existing_served"]
    return row


if __name__ == "__main__":
    t = time.time()
    ids = data.counties().fips.tolist()
    with Pool() as pool:
        rows = pool.map(one, ids, chunksize=4)
    out = pd.DataFrame(rows)
    out.to_parquet(data.DATA / "national_summary.parquet", index=False)
    print(len(out), "counties in", round(time.time() - t), "s")
    print(out.drop(columns="fips").sum().round(0).to_string())
    for tag in ("all", "gap"):
        print(tag, "worst unmet share", (out[f"{tag}_unmet"] / out.demand).max())
