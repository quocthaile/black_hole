"""B0 on the common affine grid. The historical solve starts at the measured GPU state."""
import math

import numpy as np
from scipy.integrate import solve_ivp

from .files import require, write_csv
from .reference import STATE, exact, spatial_geometry, spatial_invariants, turning

FIELDS = STATE[1:]
VARIABLES = ["r", "theta", "phi", "dr", "dtheta", "dphi"]


def historical_rhs(lam, y):
    """src/baseline/geodesic.comp::geodesicRHS in units rs = E0 = 1."""
    r, theta, _, dr, dtheta, dphi = y
    s, c = math.sin(theta), math.cos(theta)
    require(r > 1 and 0 < theta < math.pi, "HISTORICAL_DOMAIN")
    f = 1-1/r
    dt = 1/f
    angular = dtheta**2 + (s*dphi)**2
    return (dr, dtheta, dphi,
            -f*dt**2/(2*r*r) + dr**2/(2*r*r*f) + r*angular,
            -2*dr*dtheta/r + s*c*dphi**2,
            -2*dr*dphi/r - 2*c/s*dtheta*dphi)


def with_dt(y):
    # E is a constant parameter of B0. This is an algebraic reconstruction.
    require(np.isfinite(y).all() and np.all(y[:, 0] > 1), "EULER_STATE")
    return np.insert(y, 3, 1/(1-1/y[:, 0]), axis=1)


def historical(y0, grid, settings):
    sol = solve_ivp(historical_rhs, (0., grid[-1]), y0, method="DOP853", t_eval=grid, **settings)
    require(sol.success and sol.y.shape == (6, len(grid)), "HISTORICAL_DOP853")
    return with_dt(sol.y.T)


def interpolate(rows, grid):
    t = np.array([r["lambda"] for r in rows])
    require(t[0] == grid[0] == 0 and np.all(np.diff(t) > 0) and t[-2] < grid[-1] <= t[-1],
            "EULER_BRACKET")
    rs, energy = rows[0]["SagA_rs"], rows[0]["E"]
    y = np.array([[r[k] for k in VARIABLES] for r in rows], dtype=np.float64)
    y *= [1/rs, 1, 1, 1/energy, rs/energy, rs/energy]
    # rk4Step accumulates phi without wrapping. Interpolate before reducing angular differences.
    hi = np.searchsorted(t, grid, side="left")
    lo = np.maximum(0, hi-1)
    weight = np.zeros_like(grid)
    weight[1:] = (grid[1:]-t[lo[1:]])/(t[hi[1:]]-t[lo[1:]])
    samples = y[lo] + weight[:, None]*(y[hi]-y[lo])
    return with_dt(samples), y[0], lo, hi, weight


def difference(a, b):
    diff = a-b
    diff[:, 2] = np.arctan2(np.sin(diff[:, 2]), np.cos(diff[:, 2]))
    return np.abs(diff)


def errors(name, rows, ref, protocol):
    grid = np.array([r["lambda"] for r in ref], dtype=np.float64)
    gpu, y0, lo, hi, weight = interpolate(rows, grid)
    x, u = spatial_geometry(gpu)
    inv = spatial_invariants(gpu)
    drift = inv-inv[0]
    limits = protocol["limits"]
    hist = historical(y0, grid, protocol["tight"])
    control = historical(y0, grid, protocol["control"])
    hist_xyz, hist_u = spatial_geometry(hist)
    control_delta = np.linalg.norm(hist_xyz-spatial_geometry(control)[0], axis=1)
    require(control_delta.max() <= limits["control_xyz"], "HISTORICAL_CONTROL "+name)
    r0 = np.array([[p[k] for k in FIELDS] for p in ref])
    r0_xyz = np.array([[p[k] for k in ("x", "y", "z")] for p in ref])
    integration = difference(gpu, hist)
    model = difference(gpu, r0)
    int_xyz = np.linalg.norm(x-hist_xyz, axis=1)
    model_xyz = np.linalg.norm(x-r0_xyz, axis=1)
    angle = turning(u)
    int_angle = np.abs(angle-turning(hist_u))
    model_angle = np.abs(angle-[p["angle_rad"] for p in ref])
    analytic = exact(name, grid)
    exact_error = None if analytic is None else difference(gpu, analytic[:, 1:]).max(axis=1)
    # Keep R0's existing limits only on the quantities actually available.
    passed = (max(abs(inv[0, 0]), abs(inv[0, 1]-1)) <= limits["initial"]
              and max(abs(inv[:, 0]).max(), abs(drift[:, 1:]).max()) <= limits["invariant"]
              and model_xyz.max() <= limits["xyz"] and model_angle.max() <= limits["angle"]
              and model[0].max() <= limits["analytic"]
              and (exact_error is None or exact_error.max() <= limits["analytic"]))
    summary = dict(case=name, steps=len(rows)-1, checkpoints=len(grid),
                   E0=rows[0]["E"], h=rows[0]["h"], shader_rs_m=rows[0]["SagA_rs"],
                   cpu_rs_m=rows[0]["cpu_rs"], max_control_xyz=control_delta.max(),
                   max_integration_xyz=int_xyz.max(), max_integration_angle=int_angle.max(),
                   max_model_xyz=model_xyz.max(), max_model_angle=model_angle.max(),
                   max_exact=None if exact_error is None else exact_error.max(),
                   max_N=abs(inv[:, 0]).max(), max_dLz=abs(drift[:, 2]).max(),
                   max_dL=abs(drift[:, 3]).max(), physics_pass=bool(passed))
    details = []
    for i, t in enumerate(grid):
        point = {"case": name, "lambda": t, "step_lo": int(lo[i]), "step_hi": int(hi[i]),
                 "weight": weight[i], "control_xyz": control_delta[i],
                 "integration_xyz": int_xyz[i], "integration_angle": int_angle[i],
                 "model_xyz": model_xyz[i], "model_angle": model_angle[i],
                 "exact_error": None if exact_error is None else exact_error[i]}
        for prefix, values in [("", gpu), ("historical_", hist), ("R0_", r0),
                               ("integration_error_", integration), ("model_error_", model)]:
            point.update(zip([prefix+k for k in FIELDS], values[i]))
        point.update(zip(["N", "E", "Lz", "L"], inv[i]))
        point.update(zip(["dN", "dE", "dLz", "dL"], drift[i]))
        details.append(point)
    return summary, details


def evaluate(rows, rays, points, protocol, data, out):
    groups, details = [], []
    for ray in rays:
        name = ray["case"]
        group = [row for row in rows if row["case_id"] == name]
        ref = [p for p in points if p["case"] == name]
        require(len(ref) == ray["checkpoints"], "EULER_GRID")
        stats, values = errors(name, group, ref, protocol)
        groups.append(stats)
        details.extend(values)
    require(len(details) == 83, "EULER_CHECKPOINTS")
    write_csv(out/"euler_summary.csv", groups)
    write_csv(out/"euler_errors.csv", details)
    data["euler"] = dict(groups=groups, checkpoints=len(details), records=len(rows),
                         interpolation="linear", fields=FIELDS, dT="E/f rescaled by E0")
    return all(g["physics_pass"] for g in groups)
