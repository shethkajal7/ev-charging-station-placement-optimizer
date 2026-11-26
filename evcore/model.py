"""Revised county-level model.

Keeps the paper's idea (Gaussian willingness to travel, minimise charger supply needed to meet
demand) and changes what is needed to run it for any US county:
  * demand is allocated by a linear program, so one charger is never counted twice;
  * the Gaussian width adapts to local population density;
  * sites are chosen among populated places (block group population centers);
  * only nearby center-site pairs are considered, so memory grows linearly.
"""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, hstack
from scipy.spatial import cKDTree

EARTH_KM = 6371.0
PAPER_SIGMA_KM = 1.11      # sqrt(beta = 0.0001 deg^2) expressed in km of latitude
SIGMA_MAX_KM = 25.0
W_MIN = 0.1                # pairs with lower willingness are treated as out of reach
UNMET_PENALTY = 25.0       # must exceed 1 / W_MIN so that serving beats not serving
NEAREST_SITES = 12


@dataclass(frozen=True)
class Params:
    ev_share: float = 1.0            # paper: 100 % of vehicles electric
    public_reliance: float = 0.5     # paper appendix A
    miles_per_day: float = 25.0
    charger_miles_per_hour: float = 1000.0
    cars_per_person: float = 2 / 2.73
    opportunity_factor: float = 1.25
    downtime_factor: float = 1.6
    max_per_site: int = 12
    reach: float = 1.0               # multiplier on the Gaussian width
    n_sites: int = 0                 # 0 = automatic
    use_existing: bool = False
    seed: int = 0

    def chargers_per_person(self) -> float:
        return (self.cars_per_person * self.ev_share * self.miles_per_day
                / (self.charger_miles_per_hour * 24)
                * self.public_reliance * self.opportunity_factor * self.downtime_factor)


def unit_xyz(lat, lon):
    """Points on the unit sphere (safe across the antimeridian, e.g. Alaska)."""
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def km_xyz(lat, lon):
    return unit_xyz(lat, lon) * EARTH_KM


def adaptive_sigma(P, reach=1.0, k=8):
    """Width = distance to the k-th nearest population center, clipped."""
    n = len(P)
    if n == 1:
        return np.array([PAPER_SIGMA_KM * reach])
    d = cKDTree(P).query(P, k=min(k + 1, n))[0][:, -1]
    return np.clip(d, PAPER_SIGMA_KM, SIGMA_MAX_KM) * reach


def allocate(P, sigma, demand, S, capacity):
    """Cheapest allocation of demand (in chargers) from centers P to sites S.

    Returns load per site, unmet demand per center and mean travel distance (km).
    """
    n, ns = len(P), len(S)
    if ns == 0 or demand.sum() <= 1e-12:
        return np.zeros(ns), demand.copy(), 0.0
    k = min(NEAREST_SITES, ns)
    d, i = cKDTree(S).query(P, k=k)
    d, i = d.reshape(n, k), i.reshape(n, k)
    w = np.exp(-(d / sigma[:, None]) ** 2)
    ok = (w >= W_MIN) & (demand[:, None] > 0)
    rows = np.nonzero(ok)[0]
    cols, dist, cost = i[ok], d[ok], 1.0 / w[ok]
    m = len(rows)
    if m == 0:
        return np.zeros(ns), demand.copy(), 0.0
    arcs = np.arange(m)
    load = csr_matrix((cost, (cols, arcs)), (ns, m))
    served = csr_matrix((np.ones(m), (rows, arcs)), (n, m))
    unit = csr_matrix((np.ones(n), (np.arange(n), np.arange(n))), (n, n))
    res = linprog(
        np.r_[cost, np.full(n, UNMET_PENALTY)],
        A_ub=hstack([load, csr_matrix((ns, n))], format="csr"),
        b_ub=np.broadcast_to(capacity, ns),
        A_eq=hstack([served, unit], format="csr"), b_eq=demand,
        bounds=(0, None), method="highs",
    )
    if not res.success:
        raise RuntimeError(f"allocation failed: {res.message}")
    y, unmet = res.x[:m], np.maximum(res.x[m:], 0)
    mean_km = float(dist @ y / y.sum()) if y.sum() > 0 else 0.0
    return load @ y, unmet, mean_km


def _kmeans_sites(P, weight, n_sites, rng, iters=6):
    """Demand-weighted k-means, with every site kept on a population center."""
    live = np.flatnonzero(weight > 1e-12)
    if n_sites >= len(live):
        return live
    p = weight[live] / weight[live].sum()
    sites = rng.choice(live, n_sites, replace=False, p=p)
    for _ in range(iters):
        lab = cKDTree(P[sites]).query(P[live])[1]
        tot = np.bincount(lab, weight[live], len(sites))
        mean = np.column_stack([np.bincount(lab, weight[live] * P[live, c], len(sites))
                                for c in range(3)])
        used = tot > 0
        mean[used] /= tot[used, None]
        new = sites.copy()
        new[used] = live[cKDTree(P[live]).query(mean[used])[1]]
        new = np.unique(new)
        if np.array_equal(new, np.sort(sites)):
            break
        sites = new
    return np.unique(sites)


def _cover(P, radius, weight, tree, chosen, limit):
    """Greedily add sites that reach the most still-uncovered demand."""
    import heapq
    covers = [[] for _ in range(len(P))]       # covers[s] = centers that can reach site s
    for j in np.flatnonzero(weight > 1e-12):
        for s in tree.query_ball_point(P[j], radius[j]):
            covers[s].append(j)
    left = weight.copy()
    for s in chosen:
        left[covers[s]] = 0
    heap = [(-left[c].sum(), s) for s, c in enumerate(covers) if c]
    heapq.heapify(heap)
    added = []
    while heap and len(added) < limit:
        _, s = heapq.heappop(heap)
        gain = left[covers[s]].sum()
        if gain <= 1e-12:
            continue
        if heap and gain < -heap[0][0] - 1e-12:   # stale value: re-queue
            heapq.heappush(heap, (-gain, s))
            continue
        added.append(s)
        left[covers[s]] = 0
    return np.array(added, dtype=int)


def solve_county(lat, lon, pop, params=Params(), ex_lat=None, ex_lon=None, ex_ports=None):
    """Plan charger sites for one county. All returned demand figures are in chargers."""
    pop = np.asarray(pop, float)
    P = km_xyz(lat, lon)
    sigma = adaptive_sigma(P, params.reach)
    radius = sigma * np.sqrt(np.log(1 / W_MIN))
    demand = pop * params.chargers_per_person()
    total = demand.sum()

    residual, existing_used = demand.copy(), 0.0     # used = port capacity consumed
    if params.use_existing and ex_ports is not None and len(ex_ports):
        load, residual, _ = allocate(P, sigma, demand, km_xyz(ex_lat, ex_lon),
                                     np.asarray(ex_ports, float))
        existing_used = float(load.sum())
        residual[residual < 1e-7] = 0

    rng = np.random.default_rng(params.seed)
    tree = cKDTree(P)
    cap = float(params.max_per_site)
    empty = np.array([], dtype=int)

    def evaluate(sites):
        load, unmet, km = allocate(P, sigma, residual, P[sites], cap)
        return {"sites": sites, "load": load, "unmet": unmet, "km": km}

    if residual.sum() <= 1e-6:
        best = evaluate(empty)
    elif params.n_sites > 0:
        n = min(params.n_sites, int((residual > 0).sum()))
        km_sites = _kmeans_sites(P, residual, n, rng)
        cov = _cover(P, radius, residual, tree, [], n)
        if len(cov) < n:      # everything is reachable: use spare sites where demand is densest
            rest = np.setdiff1d(np.flatnonzero(residual > 0), cov)
            extra = rest[np.argsort(-residual[rest], kind="stable")][: n - len(cov)]
            cov = np.r_[cov, extra]
        options = [evaluate(km_sites), evaluate(cov)]
        best = min(options, key=lambda r: (round(r["unmet"].sum(), 3), r["load"].sum()))
    else:
        n0 = max(1, int(np.ceil(residual.sum() / (0.75 * cap))))
        sites = _kmeans_sites(P, residual, n0, rng)
        sites = np.r_[sites, _cover(P, radius, residual, tree, sites, len(P))]
        best = evaluate(sites)
        for _ in range(6):    # add capacity next to demand that is still unmet
            short = best["unmet"]
            if short.sum() <= 0.002 * residual.sum():
                break
            free = np.setdiff1d(np.arange(len(P)), best["sites"])
            if not len(free):
                break
            d, near = cKDTree(P[free]).query(P)
            need = np.flatnonzero((short > 1e-6) & (d <= radius))
            if not len(need):
                break
            gain = np.bincount(near[need], short[need], len(free))
            k = int(np.ceil(short[need].sum() / (0.6 * cap)))
            pick = np.argsort(-gain, kind="stable")[:k]
            best = evaluate(np.r_[best["sites"], free[pick[gain[pick] > 0]]])

    used = best["load"] > 1e-6
    sites, load = best["sites"][used], best["load"][used]
    unmet = np.where(best["unmet"] < 1e-7, 0, best["unmet"])
    with np.errstate(invalid="ignore", divide="ignore"):
        served_share = np.where(demand > 0, 1 - unmet / demand, 1.0)
    return {
        "site_index": sites,
        "site_load": load,
        "site_chargers": np.ceil(load - 1e-6).astype(int),
        "served_share": np.clip(served_share, 0, 1),
        "demand": float(total),
        "demand_unmet": float(unmet.sum()),
        "existing_used": existing_used,
        "existing_served": float(total - residual.sum()),   # baseline demand covered
        "mean_km_new": best["km"],
        "sigma_km": sigma,
    }
