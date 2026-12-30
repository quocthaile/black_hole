"""Check B0 rays in FP64 at the initRay hook, before integration.

Called by blackhole_evaluation.py initial --variant B0 --experiment inputs/.../experiment.json.
Write per-ray and grouped CSV tables without modifying raw inputs.
"""
from collections import Counter
import math

import numpy as np

from .files import require, write_csv
from .initial_protocol import SPEC, WIDTH, HEIGHT, LIMITS, fp32
from .reference import cartesian, to_spherical, STATE


def camera_ray(camera, x, y, rs):
    """Reconstruct a pixel-center ray from the UBO in FP64.

    Parameters
    ----------
    camera : dict
        Position in metres, camera basis and projection settings.
    x, y : int
        Zero-based column and row in the compute image.
    rs : float
        Schwarzschild radius in metres from the shader.

    Returns
    -------
    dict
        FP64 three-vectors: origin in units of rs and unit direction.
        B0 subtracts the vertical offset along the camera's up vector.
    """
    tan = camera["tanHalfFov"]
    u = (2 * (x + .5) / WIDTH - 1) * camera["aspect"] * tan
    v = (1 - 2 * (y + .5) / HEIGHT) * tan
    direction = u * np.array(camera["right"]) - v * np.array(camera["up"]) + camera["forward"]
    require(np.linalg.norm(direction) > 0, "ZERO_CAMERA_DIRECTION")
    return dict(
        origin=np.array(camera["position"]) / rs,
        direction=direction / np.linalg.norm(direction),
    )


def null_check(r, theta, dr, dtheta, dphi, dt, energy):
    """Test the measured tangent before rescaling by energy.

    Parameters
    ----------
    r, theta : float
        Radius in shader Schwarzschild radii and polar angle in radians.
    dr, dtheta, dphi, dt : float
        Derivatives of r, theta, phi and T = ct/r_s with respect to
        lambda_raw/r_s. The last value is measured, not inferred from E.
    energy : float
        Dimensionless energy reported by B0.

    Returns
    -------
    dict
        Null residual N0, relative errors and separate Boolean checks
        for reproducing B0 and satisfying the null condition.

    Raises
    ------
    ValueError
        At or inside the horizon, too near the horizon or polar axis,
        outside the polar range or for a zero spatial tangent.

    Notes
    -----
    For f = 1 - 1/r and spatial norm squared S, a future-directed
    null ray requires dT = sqrt(S/f). The historical sqrt(S) instead
    predicts eta = |S - f*dT**2|/S = 1/r. Reproducing that value
    does not establish that the tangent is null.
    """
    require(r > 1, "HORIZON")
    f = 1 - 1 / r
    require(f > LIMITS["domain"], "NEAR_HORIZON")
    require(0 < theta < math.pi and math.sin(theta) > LIMITS["domain"], "POLE")
    a = dtheta**2 + (math.sin(theta) * dphi)**2
    s = dr**2 / f + r * r * a
    require(s > 0, "ZERO_TANGENT")
    dt_null = math.sqrt(s / f)
    residual = s - f * dt**2
    eta = abs(residual) / s
    epsilon = abs(dt - dt_null) / dt_null
    from_e = energy / f
    # Identities are controls, never substitutes for measured residuals.
    control = max(
        abs(eta - 1 / r),
        abs(epsilon - (1 - math.sqrt(f))),
        abs(dt - math.sqrt(s)) / math.sqrt(s),
        abs(dt - from_e) / dt_null,
    )
    return dict(
        f=f,
        S=s,
        dT_null=dt_null,
        N0=residual,
        eta=eta,
        epsilon=epsilon,
        dT_from_E=from_e,
        dT_gap=abs(dt - from_e),
        predicted_eta=1 / r,
        predicted_epsilon=1 - math.sqrt(f),
        control_error=control,
        reproduced=control <= LIMITS["fp32"],
        null_pass=dt > 0 and eta <= LIMITS["eta"],
    )


def momenta(r, theta, dtheta, dphi):
    """Return signed Lz and total angular momentum magnitude L."""
    sin = math.sin(theta)
    return r * r * sin * sin * dphi, r * r * math.hypot(dtheta, sin * dphi)


def compare_ray(row, ray, stable=True):
    """Compare one initialization with the intended physical ray.

    Parameters
    ----------
    row : dict
        Decoded B0 sample at step zero, including the shader radius.
    ray : dict
        Independent origin in units of r_s and local unit direction.
    stable : bool, optional
        Whether the reference passed its self-checks.

    Returns
    -------
    dict
        Mapping and null diagnostics. Only a stable reference adds
        component errors and a combined physical verdict.

    Raises
    ------
    ValueError
        For an invalid direction or position, a failed domain check,
        or nonpositive energy when comparing with the reference.

    Notes
    -----
    The reference fixes E0 = 1. Rescale the measured tangent and
    momenta together, not the position. Compare azimuth modulo 2*pi.
    Keep the shader's historical L separate from the reconstructed L.
    """
    rs = row["SagA_rs"]
    origin = np.array([row[k] for k in ("x", "y", "z")]) / rs
    direction = np.array([row[k] for k in ("dx", "dy", "dz")])
    require(np.linalg.norm(direction) > 0, "ZERO_DIRECTION")
    require(np.linalg.norm(origin) > 1, "HORIZON")
    require(math.hypot(*origin[:2]) > LIMITS["domain"] * np.linalg.norm(origin), "POLE")
    # Both R and lambda_raw scale by rs, so dr stays unchanged.
    # Angular rates in rad/m need the factor rs.
    r, theta, phi = row["r"] / rs, row["theta"], row["phi"]
    dt, dr = row["dt_dL"], row["dr"]
    dtheta, dphi = row["dtheta"] * rs, row["dphi"] * rs
    energy = row["E"]
    result = null_check(r, theta, dr, dtheta, dphi, dt, energy)
    lz, angular = momenta(r, theta, dtheta, dphi)
    measured = dict(
        r=r,
        theta=theta,
        phi=phi,
        dT=dt,
        dr=dr,
        dtheta=dtheta,
        dphi=dphi,
        E=energy,
        Lz=lz,
        L=angular,
    )
    result.update(measured, historical_L_m=row["L"], historical_L=row["L"] / rs)
    result["origin_error"] = float(np.linalg.norm(origin - ray["origin"]))
    result["direction_error"] = float(np.linalg.norm(direction - ray["direction"]))
    result["mapping_pass"] = max(
        result["origin_error"],
        result["direction_error"],
    ) <= LIMITS["fp32"]
    if not stable:
        return result
    # T = 0 sets the reference origin; the hook measures only dT.
    x, velocity = cartesian(ray)
    q = to_spherical(np.array([[*x, *velocity, 0.]]))[0]
    ref = dict(zip(STATE[1:], map(float, q[1:])))
    ref["E"] = 1.
    ref["Lz"], ref["L"] = momenta(ref["r"], ref["theta"], ref["dtheta"], ref["dphi"])
    errors = []
    for key, target in ref.items():
        raw = measured[key]
        result[key + "_ref"] = target
        gap = raw - target
        if key == "phi":
            gap = math.remainder(gap, 2 * math.pi)
        result[key + "_error"] = abs(gap)
        if key in ("r", "theta", "phi"):
            errors.append(abs(gap))
        elif energy > 0:
            result[key + "_scaled"] = raw / energy
            result[key + "_scaled_error"] = abs(raw / energy - target)
            errors.append(result[key + "_scaled_error"])
    require(energy > 0, "NONPOSITIVE_ENERGY")
    result["state_error"] = max(errors)
    result["state_pass"] = result["state_error"] <= LIMITS["state"]
    result["physical_pass"] = (
        result["mapping_pass"] and result["null_pass"] and result["state_pass"]
    )
    return result


def summarize(case, rows):
    """Summarize valid rows; leave unevaluated group checks unset."""
    valid = [r for r in rows if not r["reason"]]
    invalid = len(rows) - len(valid)
    reasons = Counter(r["reason"] for r in rows if r["reason"])
    summary = dict(
        case=case,
        expected=WIDTH * HEIGHT if case == "camera" else 1,
        received=len(rows),
        valid=len(valid),
        invalid=invalid,
        reasons=dict(reasons),
    )
    for key in ("reproduced", "mapping_pass", "null_pass", "state_pass", "physical_pass"):
        checked = [r[key] for r in valid if key in r]
        summary[key] = all(checked) if checked and not invalid else None
        summary[key + "_failures"] = checked.count(False)
    for key in ("eta", "epsilon", "direction_error", "state_error", "control_error"):
        values = [r[key] for r in valid if key in r]
        if values:
            worst = valid[int(np.argmax(values))]
            summary.update(
                {
                    key + "_median": float(np.median(values)),
                    key + "_p95": float(np.percentile(values, 95)),
                    key + "_max": max(values),
                    key + "_pixel": (
                        f"{worst['pixel_x']},{worst['pixel_y']}" if case == "camera" else None
                    ),
                }
            )
    if valid and case != "camera":
        for key in ("dT", "dT_null", "dT_ref", "N0", "eta", "epsilon", "dT_gap", "state_error"):
            summary[key] = valid[0].get(key)
    return summary


def rectangular(rows):
    """Pad missing CSV fields with None in first-seen column order."""
    keys = dict.fromkeys(k for r in rows for k in r)
    return [dict(keys, **r) for r in rows]


def evaluate(rows, rays, stable, data, out):
    """Write diagnostics before rejecting invalid or unstable cases."""
    meta = data["manifest"]["experiment"]["raw"]
    camera = {
        k: [fp32(x) for x in value] if isinstance(value, list) else fp32(value)
        for k, value in meta["camera"].items()
    }
    groups = {r["case"]: [] for r in rays}
    groups["camera"] = []
    for row in rows:
        detail = {k: row[k] for k in SPEC["keys"]}
        detail["reason"] = ""
        try:
            if row["input"] == "camera":
                ray = camera_ray(camera, int(row["pixel_x"]), int(row["pixel_y"]), row["SagA_rs"])
            else:
                ray = rays[int(row["ray_id"])]
            detail.update(compare_ray(row, ray, stable))
        except (ArithmeticError, ValueError) as exc:
            detail["reason"] = str(exc)
        groups[row["case_id"]].append(detail)
    summaries = [summarize(k, v) for k, v in groups.items()]
    invalid = sum(s["invalid"] for s in summaries)
    checks = dict(
        integrity=not invalid,
        reference=stable,
        reproduction=None if invalid else all(s["reproduced"] for s in summaries),
        physics=None if invalid or not stable else all(s["physical_pass"] for s in summaries),
    )
    data["initial"] = dict(
        checks=checks,
        groups=summaries,
        limits=LIMITS,
        expected=meta["expected"],
        received=len(rows),
        valid=len(rows) - invalid,
        invalid=invalid,
        shader_rs_m=rows[0]["SagA_rs"],
        cpu_rs_m=rows[0]["cpu_rs"],
    )
    write_csv(out / "initial_summary.csv", rectangular(summaries))
    write_csv(
        out / "initial_errors.csv",
        rectangular([r for group in groups.values() for r in group]),
    )
    require(stable, "NOT RUN: nghiệm tham chiếu không qua tự kiểm tra; không chấm cùng tia.")
    require(not invalid, f"Không thể kết luận: {invalid} tia ngoài miền. Xem initial_summary.csv.")
    return checks["physics"]
