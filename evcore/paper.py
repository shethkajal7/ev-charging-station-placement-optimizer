"""The formulation in Sheth & Patel (2024), solved with SciPy instead of MATLAB.

    minimise   sum_i x_i
    g1_j:      (o_j - sum_i x_i w_ij) / 10 <= 0
    g2_i:      sum_j w_ij - 1 <= 0                 (can be switched off)
    w_ij = exp(-((dlat)^2 + (dlon)^2) / beta)      distances in degrees

MATLAB's genetic algorithm is replaced by random multi-start SLSQP. Road snapping is not done.
"""
import numpy as np
from scipy.optimize import linprog, minimize

BOUNDS_LAT = (32.58, 32.72)
BOUNDS_LON = (-117.23, -117.12)
CORONADO_TRACTS = ("010601", "010800", "010900", "011000", "011100", "011300",
                   "021600", "021800")
PAPER_POPULATION = 24697
PAPER_TOTAL = 1499.94


def weights(lat, lon, plat, plon, beta):
    dlat = lat[None, :] - plat[:, None]
    dlon = lon[None, :] - plon[:, None]
    return np.exp(-(dlat ** 2 + dlon ** 2) / beta), dlat, dlon


def _one_start(z0, plat, plon, o, beta, use_g2, bounds):
    n, m = len(z0) // 3, len(o)

    def split(z):
        return z[:n], z[n:2 * n], z[2 * n:]

    def cons(z):                       # SciPy convention: >= 0 is feasible
        lat, lon, x = split(z)
        W = weights(lat, lon, plat, plon, beta)[0]
        g1 = (W @ x - o) / 10
        return np.r_[g1, 1 - W.sum(0)] if use_g2 else g1

    def jac(z):
        lat, lon, x = split(z)
        W, dlat, dlon = weights(lat, lon, plat, plon, beta)
        Wa, Wo = -2 * dlat * W / beta, -2 * dlon * W / beta
        # positions are scaled by 100 inside the optimiser (see below)
        J1 = np.hstack([Wa * x, Wo * x, W]) / 10
        if not use_g2:
            return J1
        J2 = np.hstack([np.diag(-Wa.sum(0)), np.diag(-Wo.sum(0)), np.zeros((n, n))])
        return np.vstack([J1, J2])

    # optimise in scaled variables so positions and supplies have similar magnitudes
    centre = np.r_[np.full(n, plat.mean()), np.full(n, plon.mean()), np.zeros(n)]
    scale = np.r_[np.full(2 * n, 0.01), np.full(n, 100.0)]
    to_z = lambda u: centre + scale * u
    grad = np.r_[np.zeros(2 * n), np.full(n, scale[-1])] / o.sum()
    res = minimize(
        lambda u: to_z(u)[2 * n:].sum() / o.sum(), (z0 - centre) / scale,
        jac=lambda u: grad, method="SLSQP",
        bounds=[((lo - c) / s, (hi - c) / s) for (lo, hi), c, s in zip(bounds, centre, scale)],
        constraints={"type": "ineq", "fun": lambda u: cons(to_z(u)),
                     "jac": lambda u: jac(to_z(u)) * scale},
        options={"maxiter": 200, "ftol": 1e-9},
    )
    z = to_z(res.x)
    lat, lon, _ = split(z)
    W = weights(lat, lon, plat, plon, beta)[0]
    if use_g2 and (W.sum(0) - 1).max() > 1e-6:
        return None
    # For fixed locations the supplies are a linear program: solve it exactly.
    lp = linprog(np.ones(n), A_ub=-W, b_ub=-o, bounds=(0, 10 * o.sum()), method="highs")
    if not lp.success:
        return None
    return {"total": float(lp.fun), "lat": lat, "lon": lon, "x": lp.x}


def solve(plat, plon, o, n_stations, beta=1e-4, starts=60, use_g2=True, seed=0):
    plat, plon, o = (np.asarray(a, float) for a in (plat, plon, o))
    rng = np.random.default_rng(seed)
    n = n_stations
    bounds = [BOUNDS_LAT] * n + [BOUNDS_LON] * n + [(0, 10 * o.sum())] * n
    found = []
    for _ in range(starts):
        pick = rng.choice(len(o), n, replace=n > len(o))
        jitter = rng.normal(0, 0.008, (2, n))
        z0 = np.r_[np.clip(plat[pick] + jitter[0], *BOUNDS_LAT),
                   np.clip(plon[pick] + jitter[1], *BOUNDS_LON),
                   np.full(n, 1.5 * o.sum() / n)]
        r = _one_start(z0, plat, plon, o, beta, use_g2, bounds)
        if r is not None:
            found.append(r)
    if not found:
        return None
    best = min(found, key=lambda r: r["total"])
    totals = np.array([r["total"] for r in found])
    best.update(feasible=len(found), starts=starts, totals=totals,
                hits=int((totals <= best["total"] * 1.001).sum()))
    return best
