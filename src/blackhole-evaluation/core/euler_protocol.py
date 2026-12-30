"""Validate directed B0 Forward Euler captures before interpolation."""
import math

from .files import ROOT, PROTOCOL, digest, number, read_csv, read_json, require
from .initial_protocol import LIMITS, fp32, seal

SPEC_FILE = ROOT / "configs/euler.json"
SPEC = read_json(SPEC_FILE, strict=True)
HEADER = ["case_id", "ray_id", "step", "lambda_raw", *SPEC["fp32"], "cpu_rs", "reason"]


def contract(rays):
    """Bind the step budget and ray order to the protocol digests."""
    return dict(
        schema=SPEC["version"],
        variant=SPEC["variant"],
        scene=SPEC["scene"],
        events=SPEC["events"],
        method=SPEC["method"],
        units=SPEC["units"],
        h=SPEC["h"],
        max_steps=SPEC["max_steps"],
        rays=rays,
        spec_sha256=seal(SPEC),
        protocol_sha256=digest(PROTOCOL),
    )


def validate(meta, rays):
    """Require a completed GPU run matching the directed B0 contract."""
    for key, value in contract(rays).items():
        require(meta[key] == value, "EULER_SCHEMA " + key)
    require(meta["source"] == "gpu" and meta["run_id"] == "B0_euler", "EULER_SOURCE")
    require(
        meta["status"] == "OK"
        and type(meta["exit_code"]) is int
        and meta["exit_code"] == 0,
        "EULER_INCOMPLETE",
    )


def read_payload(path, meta):
    """Check trace bytes, row order and coverage for every directed ray.

    Return decoded rows with normalized affine times. Each ray must
    start at step zero and stop on the first step that reaches or
    exceeds its endpoint, so interpolation never extrapolates.
    """
    expected = meta["artifacts"]["euler.csv"]
    require(
        path.resolve() == path
        and path.stat().st_size == expected["bytes"]
        and digest(path) == expected["sha256"],
        "EULER_HASH",
    )
    rows = read_csv(path)
    require(list(rows[0]) == HEADER, "EULER_HEADER")
    i = 0
    for ray_id, ray in enumerate(meta["rays"]):
        start = i
        while True:
            step = i - start
            require(i < len(rows) and step <= SPEC["max_steps"], "EULER_COVERAGE " + ray["case"])
            row = rows[i]
            require(
                [row[k] for k in HEADER[:3]] == [ray["case"], str(ray_id), str(step)],
                f"EULER_KEY {i}",
            )
            for key in SPEC["fp32"]:
                try:
                    row[key] = fp32(row[key])
                except (ValueError, OverflowError) as exc:
                    raise ValueError(f"EULER_NUMBER {i} {key}") from exc
                require(math.isfinite(row[key]), f"EULER_NUMBER {i} {key}")
            row["cpu_rs"] = number(row["cpu_rs"])
            rs = row["SagA_rs"]
            require(
                rs == fp32(SPEC["SagA_rs"])
                and row["cpu_rs"] == rows[0]["cpu_rs"] > 0,
                f"EULER_RS {i}",
            )
            require(
                row["h"] == SPEC["h"]
                and number(row["lambda_raw"]) == step * row["h"],
                f"EULER_STEP {i}",
            )
            require(
                row["E"] == rows[start]["E"] > 0
                and row["L"] == rows[start]["L"],
                f"EULER_CONSTANTS {i}",
            )
            require(
                row["r"] > rs
                and 1 - rs / row["r"] > LIMITS["domain"]
                and 0 < row["theta"] < math.pi
                and math.sin(row["theta"]) > LIMITS["domain"]
                and any(row[k] for k in ("dr", "dtheta", "dphi")),
                f"EULER_DOMAIN {i}",
            )
            direction = [row[k] for k in ("dx", "dy", "dz")]
            require(
                math.dist(direction, ray["direction"]) <= LIMITS["fp32"],
                f"EULER_DIRECTION {i}",
            )
            if not step:
                origin = [row[k] / rs for k in ("x", "y", "z")]
                require(math.dist(origin, ray["origin"]) <= LIMITS["fp32"], f"EULER_ORIGIN {i}")
            # Recompute raw distance from the step count, not a running
            # FP32 sum. Each ray has its own constant initial energy.
            row["lambda"] = step * row["h"] * row["E"] / rs
            reached = row["lambda"] >= ray["end"]
            require(row["reason"] == ("end" if reached else "running"), f"EULER_REASON {i}")
            i += 1
            if reached:
                break
    require(i == len(rows), "EULER_EXTRA")
    return rows
