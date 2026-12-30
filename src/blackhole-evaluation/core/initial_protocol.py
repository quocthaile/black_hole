"""Share the B0 initialization contract across capture and analysis."""
from hashlib import sha256
import json
import math
import re
import struct

from .files import ROOT, digest, number, read_csv, read_json, require

SPEC_FILE = ROOT / "configs/initial.json"
SPEC = read_json(SPEC_FILE, strict=True)
HEADER = SPEC["keys"] + SPEC["fp32"] + SPEC["tail"]
WIDTH, HEIGHT = SPEC["compute"]
LIMITS = SPEC["limits"]


def seal(fields):
    """Hash strict JSON with sorted keys and compact separators."""
    encoded = json.dumps(
        fields,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return sha256(encoded.encode()).hexdigest()


def contract(rays):
    """Bind the camera grid and ordered directed rays to the schema."""
    return dict(
        schema=SPEC["version"],
        variant=SPEC["variant"],
        coordinates=SPEC["coordinates"],
        units=SPEC["units"],
        compute=SPEC["compute"],
        rays=rays,
        limits=LIMITS,
        expected=WIDTH * HEIGHT + len(rays),
        spec_sha256=seal(SPEC),
    )


def validate(meta, rays, *, test_only=False):
    """Check camera and run metadata for a fixture or GPU capture."""
    for key, value in contract(rays).items():
        require(meta[key] == value, "INITIAL_SCHEMA " + key)
    for key in ("session_id", "run_id"):
        require(re.fullmatch("[A-Za-z0-9_-]{1,80}", meta[key]), "INITIAL_ID " + key)
    require(meta["source"] == ("fixture" if test_only else "gpu"), "INITIAL_SOURCE")
    require(
        meta["status"] == "OK"
        and type(meta["exit_code"]) is int
        and meta["exit_code"] == 0,
        "INITIAL_INCOMPLETE",
    )
    camera = meta["camera"]
    for key in ("position", "right", "up", "forward"):
        require(
            len(camera[key]) == 3
            and all(math.isfinite(x) for x in camera[key]),
            "CAMERA " + key,
        )
    require(
        abs(number(camera["aspect"]) - WIDTH / HEIGHT) <= LIMITS["fp32"]
        and abs(number(camera["tanHalfFov"]) - math.tan(math.pi / 6)) <= LIMITS["fp32"]
        and camera["fov_deg"] == 60,
        "CAMERA_FOV",
    )
    if meta["source"] == "gpu":
        for key in (
            "snapshot_sha", "checkout_sha", "machine", "build", "binary", "shaders",
            "build_id", "diff_sha256", "gl_renderer", "gl_version", "ubo", "gl_status", "image",
        ):
            require(meta[key], "GPU_METADATA " + key)
        require(meta["machine"]["driver"], "GPU_DRIVER")
        require(
            meta["gl_status"] in ("OK", "UBO_UNDERSIZED")
            and type(meta["image"]["different_pixels"]) is int
            and type(meta["image"]["diagnostic_only"]) is bool,
            "GPU_STATUS",
        )


def fp32(value):
    """Round through binary32 before doing arithmetic in binary64."""
    return struct.unpack("<f", struct.pack("<f", number(value)))[0]


def read_payload(path, meta):
    """Validate the original bytes, then decode the step-zero rows.

    Camera rows vary x fastest. Directed rays follow in configuration
    order with blank pixel coordinates. Only the CPU radius bypasses
    binary32 rounding among the physical fields.
    """
    expected = meta["artifacts"]["initial.csv"]
    require(
        path.is_file()
        and path.resolve() == path
        and path.stat().st_size == expected["bytes"]
        and digest(path) == expected["sha256"],
        "INITIAL_HASH",
    )
    rows = read_csv(path)
    require(list(rows[0]) == HEADER, "INITIAL_HEADER")
    require(len(rows) == meta["expected"], f"INITIAL_COUNT {len(rows)}/{meta['expected']}")
    for i, row in enumerate(rows):
        if i < WIDTH * HEIGHT:
            key = ["camera", str(i), "camera", str(i % WIDTH), str(i // WIDTH)]
        else:
            j = i - WIDTH * HEIGHT
            key = [meta["rays"][j]["case"], str(j), "directed", "", ""]
        require([row[k] for k in SPEC["keys"]] == key + ["0", "0"], f"INITIAL_KEY {i}")
        require(row["status"] == "OK" and not row["reason"], f"INITIAL_STATUS {i} {row['reason']}")
        for k in [*SPEC["fp32"], "cpu_rs"]:
            try:
                row[k] = number(row[k]) if k == "cpu_rs" else fp32(row[k])
            except (ValueError, OverflowError) as error:
                raise ValueError(f"INITIAL_NUMBER {i} {k}: {error}") from error
        require(
            row["SagA_rs"] > 0
            and row["cpu_rs"] > 0
            and all(row[k] == rows[0][k] for k in ("SagA_rs", "cpu_rs")),
            f"INITIAL_RS {i}",
        )
    return rows
