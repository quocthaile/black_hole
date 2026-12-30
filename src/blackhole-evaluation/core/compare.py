"""Score common affine checkpoints separately from event diagnostics."""
import numpy as np

from .files import require, number
from .reference import STATE, XYZ, geometry, turning, delta, exact, stability

COLUMNS = ["case", "lambda", *STATE, "accepted", "rejected", "rhs", "reason", "object"]


def compare(variant, rows, points, limits):
    """Compare B2 or B3 states with the reference at identical lambda.

    Parameters
    ----------
    variant : {"B2", "B3"}
        Solver label. Fixed-step B2 must not report rejected steps.
    rows : list of dict
        Ordered checkpoint fields in COLUMNS, with cumulative counts
        and the eight spherical components in STATE order.
    points : list of dict
        Matching reference checkpoints, grouped by ray.
    limits : dict
        Protocol bounds for initial and analytic state errors,
        invariant stability, XYZ distance in r_s and angle in radians.

    Returns
    -------
    summary : list of dict
        Maxima, final counters and pass decision for each ray.
    details : list of dict
        Per-checkpoint absolute errors, invariant values and signed
        drifts from the first sample of that ray.

    Raises
    ------
    ValueError
        For an invalid variant, mismatched grid, inconsistent stop
        labels or counts, or invalid geometry.

    Notes
    -----
    Pair by case and affine parameter, not by solver step number.
    A variable-step solver can make many attempts between samples.
    Only rays with analytic solutions have an exact error; a missing
    value does not mean zero error.
    """
    require(variant in {"B2", "B3"}, "Cần chọn B2 hoặc B3")
    expected = [p["case"] for p in points]
    require([r["case"] for r in rows] == expected, "Thiếu, thừa hoặc sai thứ tự các mốc tia")
    details, summary = [], []
    for name in dict.fromkeys(expected):
        ref = [p for p in points if p["case"] == name]
        data = [r for r in rows if r["case"] == name]
        times = np.array([p["lambda"] for p in ref])
        require(
            all(number(row["lambda"]) == t for row, t in zip(data, times)),
            f"{name} • lệch λ, cần xuất lại trên lưới chung",
        )
        require(
            [r["reason"] for r in data] == ["running"] * (len(data) - 1) + ["end"]
            and all(r["object"] in ("", "-1") for r in data),
            f"{name} • sai nhãn dừng hoặc vật thể trên đoạn cơ sở",
        )
        counts = np.array([[int(r[c]) for c in ("accepted", "rejected", "rhs")] for r in data])
        require(
            np.all(counts[0] == 0)
            and np.all(np.diff(counts, axis=0) >= 0)
            and counts[-1, 0] > 0
            and counts[-1, 2] >= counts[-1, 0] + counts[-1, 1]
            and (variant != "B2" or counts[-1, 1] == 0),
            f"{name} • sai bộ đếm tích lũy",
        )
        q = np.array([[number(r[k]) for k in STATE] for r in data])
        x, u = geometry(q)
        x0 = np.array([[p[k] for k in XYZ] for p in ref])
        xyz_err = np.linalg.norm(x - x0, axis=1)
        angle_err = np.abs(turning(u) - np.array([p["angle_rad"] for p in ref]))
        analytic = exact(name, times)
        exact_err = None if analytic is None else delta(q, analytic).max(axis=1)
        inv, stats, ok = stability(q, limits)
        # An unsigned turning angle can hide a wrong orbital plane.
        # Check the entire initial state, including its direction.
        qref = np.array([[p[k] for k in STATE] for p in ref])
        state_errors = delta(q, qref)
        initial_err = state_errors[0].max()
        passed = (
            ok
            and xyz_err.max() <= limits["xyz"]
            and angle_err.max() <= limits["angle"]
            and initial_err <= limits["analytic"]
            and (exact_err is None or exact_err.max() <= limits["analytic"])
        )
        summary.append(
            dict(
                variant=variant,
                case=name,
                max_xyz=xyz_err.max(),
                max_angle=angle_err.max(),
                initial_state=initial_err,
                max_exact=None if exact_err is None else exact_err.max(),
                **stats,
                accepted=int(counts[-1, 0]),
                rejected=int(counts[-1, 1]),
                rhs=int(counts[-1, 2]),
                passed=bool(passed),
            )
        )
        for i, t in enumerate(times):
            row = {
                "variant": variant,
                "case": name,
                "lambda": t,
                "xyz_error": xyz_err[i],
                "angle_error": angle_err[i],
                "exact_error": None if exact_err is None else exact_err[i],
            }
            row.update(zip(["N", "E", "Lz", "L"], inv[i]))
            row.update(zip([k + "_error" for k in STATE], state_errors[i]))
            row.update(zip(["dN", "dE", "dLz", "dL"], inv[i] - inv[0]))
            details.append(row)
    return summary, details
