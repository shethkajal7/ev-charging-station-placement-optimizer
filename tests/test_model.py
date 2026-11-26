import pathlib
import sys

import numpy as np
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from evcore import data, paper  # noqa: E402
from evcore.model import Params, allocate, km_xyz, solve_county  # noqa: E402


def county(fips, **kw):
    c, e = data.county_centers(fips), data.county_chargers(fips)
    return c, solve_county(c.lat, c.lon, c["pop"], Params(**kw), e.lat, e.lon, e.ports)


def test_demand_matches_paper_ratio():
    assert 1 / Params().chargers_per_person() == pytest.approx(1310, rel=0.002)


def test_allocation_respects_capacity_and_conserves_demand():
    P = km_xyz([32.0, 32.001, 32.002], [-117.0, -117.0, -117.0])
    load, unmet, _ = allocate(P, np.ones(3), np.array([5.0, 5.0, 5.0]), P[:1], 6.0)
    assert load[0] <= 6 + 1e-6
    assert 15 - unmet.sum() <= load[0] + 1e-6      # served demand never exceeds supply used


@pytest.mark.parametrize("fips", ["06073", "06037", "31005", "02016", "72127"])
@pytest.mark.parametrize("existing", [False, True])
def test_county_plan_is_valid(fips, existing):
    c, r = county(fips, use_existing=existing)
    assert (r["site_load"] <= 12 + 1e-6).all()
    assert r["demand_unmet"] <= 0.01 * r["demand"]
    assert len(np.unique(r["site_index"])) == len(r["site_index"])
    assert ((r["served_share"] >= 0) & (r["served_share"] <= 1)).all()


def test_manual_count_and_more_sites_help():
    few = county("06073", n_sites=50)[1]
    more = county("06073", n_sites=200)[1]
    assert len(few["site_index"]) <= 50
    assert more["demand_unmet"] < few["demand_unmet"]


def test_existing_chargers_reduce_new_ones_and_are_not_overused():
    _, without = county("06073")
    _, with_ex = county("06073", use_existing=True)
    ports = data.county_chargers("06073").ports.sum()
    assert with_ex["site_chargers"].sum() < without["site_chargers"].sum()
    assert with_ex["existing_served"] <= with_ex["existing_used"] + 1e-6 <= ports + 1e-5


def test_zero_ev_share_needs_nothing():
    r = county("06073", ev_share=0.0)[1]
    assert len(r["site_index"]) == 0 and r["demand_unmet"] == 0


def test_paper_mode_constraints_hold():
    c = data.county_centers("06073")
    c = c[c.tract.isin(paper.CORONADO_TRACTS)]
    assert len(c) == 16
    o = c["pop"].to_numpy() * paper.PAPER_POPULATION / c["pop"].sum() / 20
    r = paper.solve(c.lat, c.lon, o, 6, starts=40)
    W = paper.weights(r["lat"], r["lon"], c.lat.to_numpy(), c.lon.to_numpy(), 1e-4)[0]
    assert (W @ r["x"] >= o - 1e-6).all()
    assert (W.sum(0) <= 1 + 1e-6).all()
    assert r["total"] >= o.sum()
    assert paper.solve(c.lat, c.lon, o, 1, starts=10) is None
