"""Compare B0 Forward Euler with the historical equations and R0."""
import math

import numpy as np
from scipy.integrate import solve_ivp

from .files import require, write_csv
from .reference import STATE, exact, spatial_geometry, spatial_invariants, turning

FIELDS = STATE[1:]
VARIABLES = ["r", "theta", "phi", "dr", "dtheta", "dphi"]


def historical_rhs(lam, y):
    """Evaluate the historical B0 equations, not the R0 equations.

    Parameters
    ----------
    lam : float
        Normalized affine parameter. The system is autonomous.
    y : array_like, shape (6,)
        State (r, theta, phi, dr, dtheta, dphi) in units r_s = E0 = 1.
        Angles are in radians with the polar axis along +z.

    Returns
    -------
    tuple of float
        Six affine derivatives in the same order as the state.

    Raises
    ------
    ValueError
        If r <= 1 or theta lies outside the open interval (0, pi).

    Notes
    -----
    Keep the radial term r * angular from B0's geodesicRHS. Changing
    the equations here would confound the integration comparison.
    """
    r, theta, _, dr, dtheta, dphi = y
    s, c = math.sin(theta), math.cos(theta)
    require(r > 1 and 0 < theta < math.pi, "HISTORICAL_DOMAIN")
    f = 1 - 1 / r
    dt = 1 / f
    angular = dtheta**2 + (s * dphi)**2
    return (
        dr,
        dtheta,
        dphi,
        -f * dt**2 / (2 * r * r) + dr**2 / (2 * r * r * f) + r * angular,
        -2 * dr * dtheta / r + s * c * dphi**2,
        -2 * dr * dphi / r - 2 * c / s * dtheta * dphi,
    )


def with_dt(y):
    """Insert dT = 1/f after phi; B0 does not record accumulated T."""
    # B0 holds E fixed, so f*dT checks algebra, not energy drift.
    require(np.isfinite(y).all() and np.all(y[:, 0] > 1), "EULER_STATE")
    return np.insert(y, 3, 1 / (1 - 1 / y[:, 0]), axis=1)


def historical(y0, grid, settings):
    """Solve the B0 equations from the measured initial state.

    Parameters
    ----------
    y0 : array_like, shape (6,)
        Normalized step-zero state in VARIABLES order.
    grid : ndarray of float64, shape (N,)
        Ordered affine checkpoints starting at zero.
    settings : dict
        Tight or control options for DOP853.

    Returns
    -------
    ndarray of float64, shape (N, 7)
        Rows in FIELDS order with dT reconstructed from the radius.

    Raises
    ------
    ValueError
        If the trajectory leaves the domain or the solve fails to
        provide a complete finite state at each checkpoint.
    """
    sol = solve_ivp(
        historical_rhs,
        (0., grid[-1]),
        y0,
        method="DOP853",
        t_eval=grid,
        **settings,
    )
    require(sol.success and sol.y.shape == (6, len(grid)), "HISTORICAL_DOP853")
    return with_dt(sol.y.T)


def interpolate(rows, grid):
    """Sample a single B0 trace on the normalized reference grid.

    Parameters
    ----------
    rows : list of dict
        Consecutive GPU steps including step zero. Radii are in metres
        and angular derivatives are in radians per metre.
    grid : ndarray of float64, shape (N,)
        Checkpoints in lambda = E0 * lambda_raw / r_s.

    Returns
    -------
    samples : ndarray of float64, shape (N, 7)
        Rows (r, theta, phi, dT, dr, dtheta, dphi) after rescaling.
    y0 : ndarray of float64, shape (6,)
        Measured initial state for the historical solve, without dT.
    lo : ndarray of int, shape (N,)
        Lower step indices, starting at zero.
    hi : ndarray of int, shape (N,)
        First step at or beyond each checkpoint.
    weight : ndarray of float64, shape (N,)
        Fraction of the interval from lo to hi, zero at the origin.

    Raises
    ------
    ValueError
        If step times do not increase from zero, the last interval
        does not bracket the endpoint, or sampled states are invalid.
    """
    t = np.array([r["lambda"] for r in rows])
    require(
        t[0] == grid[0] == 0
        and np.all(np.diff(t) > 0)
        and t[-2] < grid[-1] <= t[-1],
        "EULER_BRACKET",
    )
    rs, energy = rows[0]["SagA_rs"], rows[0]["E"]
    y = np.array([[r[k] for k in VARIABLES] for r in rows], dtype=np.float64)
    y *= [1 / rs, 1, 1, 1 / energy, rs / energy, rs / energy]
    # B0 accumulates phi continuously. Wrap only differences, never
    # the endpoints of a linear interpolation across a branch cut.
    hi = np.searchsorted(t, grid, side="left")
    lo = np.maximum(0, hi - 1)
    weight = np.zeros_like(grid)
    weight[1:] = (grid[1:] - t[lo[1:]]) / (t[hi[1:]] - t[lo[1:]])
    samples = y[lo] + weight[:, None] * (y[hi] - y[lo])
    return with_dt(samples), y[0], lo, hi, weight


def difference(a, b):
    """Return absolute errors after wrapping only the phi difference."""
    diff = a - b
    diff[:, 2] = np.arctan2(np.sin(diff[:, 2]), np.cos(diff[:, 2]))
    return np.abs(diff)


def errors(name, rows, ref, protocol):
    """Separate numerical integration diagnostics from model errors.

    Parameters
    ----------
    name : str
        Directed ray case used to select an analytic solution, if any.
    rows : list of dict
        Validated B0 steps for that ray.
    ref : list of dict
        Independent R0 checkpoints in increasing affine order.
    protocol : dict
        Solver controls and acceptance limits.

    Returns
    -------
    summary : dict
        Per-ray maxima and the physics verdict.
    details : list of dict
        Errors, interpolation brackets and invariants per checkpoint.
        Position errors are in units of r_s; angles are in radians.

    Raises
    ------
    ValueError
        If sampling or integration fails, or the tight and control
        historical solutions disagree beyond the XYZ tolerance.

    Notes
    -----
    Both historical solves start from the same measured GPU state.
    Integration errors include Forward Euler, FP32 and interpolation.
    Errors against R0 also include initialization and model differences.
    Only the latter comparison, invariants and available analytic checks
    enter the physics verdict; there is no separate integration gate.
    """
    grid = np.array([r["lambda"] for r in ref], dtype=np.float64)
    gpu, y0, lo, hi, weight = interpolate(rows, grid)
    x, u = spatial_geometry(gpu)
    inv = spatial_invariants(gpu)
    drift = inv - inv[0]
    limits = protocol["limits"]
    hist = historical(y0, grid, protocol["tight"])
    control = historical(y0, grid, protocol["control"])
    hist_xyz, hist_u = spatial_geometry(hist)
    control_delta = np.linalg.norm(hist_xyz - spatial_geometry(control)[0], axis=1)
    require(control_delta.max() <= limits["control_xyz"], "HISTORICAL_CONTROL " + name)
    r0 = np.array([[p[k] for k in FIELDS] for p in ref])
    r0_xyz = np.array([[p[k] for k in ("x", "y", "z")] for p in ref])
    integration = difference(gpu, hist)
    model = difference(gpu, r0)
    int_xyz = np.linalg.norm(x - hist_xyz, axis=1)
    model_xyz = np.linalg.norm(x - r0_xyz, axis=1)
    angle = turning(u)
    int_angle = np.abs(angle - turning(hist_u))
    model_angle = np.abs(angle - [p["angle_rad"] for p in ref])
    analytic = exact(name, grid)
    exact_error = None if analytic is None else difference(gpu, analytic[:, 1:]).max(axis=1)
    # Compare only the seven available fields, excluding T.
    passed = (
        max(abs(inv[0, 0]), abs(inv[0, 1] - 1)) <= limits["initial"]
        and max(abs(inv[:, 0]).max(), abs(drift[:, 1:]).max()) <= limits["invariant"]
        and model_xyz.max() <= limits["xyz"]
        and model_angle.max() <= limits["angle"]
        and model[0].max() <= limits["analytic"]
        and (exact_error is None or exact_error.max() <= limits["analytic"])
    )
    summary = dict(
        case=name,
        steps=len(rows) - 1,
        checkpoints=len(grid),
        E0=rows[0]["E"],
        h=rows[0]["h"],
        shader_rs_m=rows[0]["SagA_rs"],
        cpu_rs_m=rows[0]["cpu_rs"],
        max_control_xyz=control_delta.max(),
        max_integration_xyz=int_xyz.max(),
        max_integration_angle=int_angle.max(),
        max_model_xyz=model_xyz.max(),
        max_model_angle=model_angle.max(),
        max_exact=None if exact_error is None else exact_error.max(),
        max_N=abs(inv[:, 0]).max(),
        max_dLz=abs(drift[:, 2]).max(),
        max_dL=abs(drift[:, 3]).max(),
        physics_pass=bool(passed),
    )
    details = []
    for i, t in enumerate(grid):
        point = {
            "case": name,
            "lambda": t,
            "step_lo": int(lo[i]),
            "step_hi": int(hi[i]),
            "weight": weight[i],
            "control_xyz": control_delta[i],
            "integration_xyz": int_xyz[i],
            "integration_angle": int_angle[i],
            "model_xyz": model_xyz[i],
            "model_angle": model_angle[i],
            "exact_error": None if exact_error is None else exact_error[i],
        }
        for prefix, values in [
            ("", gpu),
            ("historical_", hist),
            ("R0_", r0),
            ("integration_error_", integration),
            ("model_error_", model),
        ]:
            point.update(zip([prefix + k for k in FIELDS], values[i]))
        point.update(zip(["N", "E", "Lz", "L"], inv[i]))
        point.update(zip(["dN", "dE", "dLz", "dL"], drift[i]))
        details.append(point)
    return summary, details


def evaluate(rows, rays, points, protocol, data, out):
    """Score directed rays in order at all R0 checkpoints."""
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
    write_csv(out / "euler_summary.csv", groups)
    write_csv(out / "euler_errors.csv", details)
    data["euler"] = dict(
        groups=groups,
        checkpoints=len(details),
        records=len(rows),
        interpolation="linear",
        fields=FIELDS,
        dT="E/f rescaled by E0",
    )
    return all(g["physics_pass"] for g in groups)
