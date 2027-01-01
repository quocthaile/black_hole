"""Prepare and score B2 precision checkpoints without creating a snapshot lock.

The precision collector supplies typed GPU states, per-invocation work
counters and the B2 step. Reference inputs come from rays and protocol.
Run: python benchmarks/run.py precision-check --session benchmarks/results/precision-check
"""
import numpy as np

from .compare import compare
from .files import require
from .reference import STATE, cartesian, delta, geometry, to_spherical


def jobs(rays, h, dtype):
    """Pack independent initial states and fixed-step budgets for all checkpoints.

    Each row starts at lambda zero in the +z spherical chart. Only the
    final packing converts FP64 initial conditions to the target dtype.
    """
    initial, steps, labels = [], [], []
    for ray in rays:
        position, tangent = cartesian(ray)
        state = to_spherical(np.array([[*position, *tangent, 0.0]]))[0]
        for target in np.linspace(0.0, ray["end"], ray["checkpoints"]):
            count = target / h
            require(count.is_integer() and 0 <= count < 2**31 // 6, "PRECISION_GRID")
            initial.append(state)
            steps.append(int(count))
            labels.append((ray["case"], float(target)))
    return np.asarray(initial, dtype=dtype), np.asarray(steps, dtype=np.int32), labels


def score(label, labels, states, counters, steps, points, limits):
    """Score native GPU readback at the common affine checkpoints.

    Parameters
    ----------
    label : str
        Precision variant, independent of the fixed solver identity.
    labels : list of tuple
        Ray name and normalized affine parameter for each output row.
    states : ndarray, shape (N, 8)
        FP32 or FP64 spherical state in STATE order, including measured dT.
    counters : ndarray, shape (N, 4)
        Accepted steps, actual RHS calls, stop code and last stage.
    steps : ndarray, shape (N,)
        Requested steps from lambda zero.
    points, limits : list of dict, dict
        Independent DOP853 checkpoints and unchanged protocol gates.

    Returns
    -------
    tuple of lists
        Per-ray summaries and per-checkpoint errors, including lambda zero.
    """
    require(states.shape == (len(labels), 8) and np.isfinite(states).all(), "PRECISION_STATE")
    expected = np.column_stack((steps, 6 * steps, np.zeros_like(steps), np.where(steps, 7, 0)))
    require(np.array_equal(counters, expected), "PRECISION_WORK")
    rows = []
    for (name, target), state, (accepted, rhs, _, _) in zip(labels, states, counters, strict=True):
        rows.append({
            "case": name, "lambda": target, **dict(zip(STATE, state, strict=True)),
            "accepted": int(accepted), "rhs": int(rhs), "rejected": 0,
            "reason": "running", "object": "-1",
        })
    for i, row in enumerate(rows):
        if i + 1 == len(rows) or rows[i + 1]["case"] != row["case"]:
            row["reason"] = "end"
    summary, details = compare("B2", rows, points, limits)
    for row in [*summary, *details]:
        row["variant"] = label
    return summary, details


def paired(labels, fp32, mixed):
    """Compare matched states after widening FP32, never narrowing Mixed.

    Parameters
    ----------
    labels : list of tuple
        Ray names and affine checkpoints in capture order.
    fp32, mixed : ndarray, shape (N, 8)
        Native binary32 and binary64 readbacks, respectively.

    Returns
    -------
    list of dict
        XYZ separation in Schwarzschild radii and absolute spherical
        component differences. Azimuth uses the shortest angular gap.
    """
    wide = fp32.astype(np.float64)
    x1, _ = geometry(wide)
    x2, _ = geometry(mixed)
    distances = np.linalg.norm(x1 - x2, axis=1)
    return [
        {"case": name, "lambda": target, "distance_xyz": distance,
         **dict(zip(STATE, components, strict=True))}
        for (name, target), distance, components in zip(
            labels, distances, delta(wide, mixed), strict=True
        )
    ]
