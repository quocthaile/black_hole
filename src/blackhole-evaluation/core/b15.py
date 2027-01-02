"""Compare three CPU FP64 solvers: blackhole_evaluation.py b15 --out results/run-b15.

Uses configured directed rays and verified R0 checkpoints. Writes checkpoint,
summary and paired comparison CSVs. Invalid stages abort the comparison.
"""
import math

import numpy as np
from scipy.integrate import RK45

from .convergence import slope
from .euler import difference, historical_rhs, with_dt
from .files import require, write_csv
from .reference import (
    STATE, XYZ, cartesian, spatial_geometry, spatial_invariants, to_spherical, turning,
)

METHODS = ("B1_legacy_cpu", "B15_corrected_cpu", "B2_dp5_cpu")


def initial(ray, legacy):
    """Project the local ray; normalize the historical tangent exactly once."""
    x, u = cartesian(ray)
    if not legacy:
        return to_spherical(np.array([[*x, *u, 0.0]]))[0]
    n = np.asarray(ray["direction"], dtype=float)
    dx, dy, dz = n / np.linalg.norm(n)
    r = np.linalg.norm(x)
    theta = math.acos(x[2] / r)
    phi = math.atan2(x[1], x[0])
    s, c = math.sin(theta), math.cos(theta)
    require(0 < theta < math.pi, "B15_DOMAIN")
    # Project onto the shader's spherical basis before normalizing lambda.
    dr = s * math.cos(phi) * dx + s * math.sin(phi) * dy + c * dz
    dtheta = (c * math.cos(phi) * dx + c * math.sin(phi) * dy - s * dz) / r
    dphi = (-math.sin(phi) * dx + math.cos(phi) * dy) / (r * s)
    f = 1 - 1 / r
    energy = f * math.sqrt(dr**2 / f + r**2 * (dtheta**2 + (math.sin(theta) * dphi)**2))
    return np.array([r, theta, phi, dr / energy, dtheta / energy, dphi / energy])


def checked(y, legacy):
    """Reject nonfinite states and singular spherical coordinates."""
    r, theta = y[:2] if legacy else y[1:3]
    require(np.isfinite(y).all() and r > 1 and 0 < theta < math.pi, "B15_DOMAIN")
    return y


def step(y, h, method):
    """Advance one simultaneous Euler update or six-stage fixed DP5 trial."""
    legacy = method == METHODS[0]
    checked(y, legacy)
    if legacy:
        update = np.asarray(historical_rhs(0, y))
    elif method == METHODS[1]:
        update = slope(y)
    else:
        stages = np.empty((6, 8))
        for j in range(6):
            stage = y + h * (RK45.A[j, :j] @ stages[:j])
            stages[j] = slope(checked(stage, False))
        update = RK45.B @ stages
    return checked(y + h * update, legacy)


def score(ray, ref, method, h):
    """Score one trajectory at integer step indices, including both endpoints.

    Parameters
    ----------
    ray : dict
        Cartesian origin in Schwarzschild radii, local direction and grid.
    ref : list of dict
        Independent reference states at the requested affine checkpoints.
    method : str
        Historical Euler, corrected Euler or corrected fixed DP5 label.
    h : float
        Step in normalized affine parameter, exactly dividing the grid.

    Returns
    -------
    list of dict, dict
        Checkpoints (XYZ in Schwarzschild radii, angles in radians)
        and per-ray extrema over the checkpoints, not all trials.

    Raises
    ------
    ValueError
        If the grid is incomplete or a stage leaves the physical domain.
    """
    legacy = method == METHODS[0]
    cost = 6 if method == METHODS[2] else 1
    indices = [int(p["lambda"] / h) for p in ref]
    require(indices and indices == sorted(set(indices)) and indices[0] == 0
            and indices[-1] * h == ray["end"] and len(indices) == ray["checkpoints"]
            and all(i * h == p["lambda"] for i, p in zip(indices, ref)), "B15_GRID")
    y = initial(ray, legacy)
    samples = [y]
    for i in range(1, indices[-1] + 1):
        y = step(y, h, method)
        if i in indices:
            samples.append(y)
    states = with_dt(np.array(samples)) if legacy else np.array(samples)[:, 1:]
    xyz, velocity = spatial_geometry(states)
    angle = turning(velocity)
    target = np.array([[p[k] for k in XYZ] for p in ref])
    error = np.linalg.norm(xyz - target, axis=1)
    angular = abs(angle - [p["angle_rad"] for p in ref])
    inv = spatial_invariants(states)
    drift = abs(inv - inv[0]).max(axis=0)
    key = dict(algorithm=method, h=h, case=ray["case"])
    details = []
    for j, i in enumerate(indices):
        row = dict(key, steps=i, rhs=i * cost, xyz_error=error[j], angle_rad=angle[j],
                   angle_error_rad=angular[j])
        row["lambda"] = i * h
        row.update(zip(XYZ, xyz[j]))
        row.update(zip(("ref_x", "ref_y", "ref_z"), target[j]))
        row.update(zip(("N", "E", "Lz", "L"), inv[j]))
        details.append(row)
    r, _, _, dt = states[0, :4]
    q0 = inv[0, 0] + (1 - 1 / r) * dt**2
    reference0 = np.array([[ref[0][k] for k in STATE[1:]]])
    common = initial(ray, False)
    historical_accel = historical_rhs(0, np.r_[common[1:4], common[5:]])[3]
    summary = dict(key, checkpoints=len(ref), steps=indices[-1], rhs=indices[-1] * cost,
                   initial_state_error=difference(states[:1], reference0).max(),
                   initial_null_fraction=abs(inv[0, 0]) / q0, initial_xyz=error[0],
                   common_legacy_d2r=historical_accel, common_corrected_d2r=slope(common)[5],
                   max_xyz=error.max(), max_angle_rad=angular.max(), max_abs_N=abs(inv[:, 0]).max(),
                   max_dE=None if legacy else drift[1], max_dLz=drift[2], max_dL=drift[3],
                   status="complete", reason="E reconstructed; T unavailable" if legacy else "")
    return details, summary


def evaluate(rays, points, data, out):
    """Write paired errors against one independent reference, never speedups."""
    checkpoints, summaries, comparisons = [], [], []
    for ray in rays:
        ref = [p for p in points if p["case"] == ray["case"]]
        for h in (1 / 32, 1 / 64):
            group = []
            for method in METHODS:
                rows, summary = score(ray, ref, method, h)
                checkpoints.extend(rows)
                summaries.append(summary)
                group.append(summary)
            for left, right in zip(group, group[1:]):
                row = dict(case=ray["case"], h=h, left=left["algorithm"], right=right["algorithm"])
                for field in ("max_xyz", "max_angle_rad", "rhs"):
                    row["left_" + field] = left[field]
                    row["right_" + field] = right[field]
                comparisons.append(row)
    for name, rows in (("checkpoints", checkpoints), ("summary", summaries),
                       ("comparison", comparisons)):
        write_csv(out / f"b15_{name}.csv", rows)
    data["b15_comparison"] = comparisons
    return True
