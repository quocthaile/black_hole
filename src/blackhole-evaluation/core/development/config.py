"""Development settings shared with the CMake-generated C++ table.

Read configs/development.json and return settings and
dispatch poses without writing files.
Example: python benchmarks/run.py af --help
"""
import math
import struct

from .. import b2, targets
from ..files import ROOT, read_json, require

TARGET = targets.AF_TARGET
VARIANT = targets.AF_VARIANT
FRAME_SCHEMA = targets.AF_FRAME_SCHEMA
SPEC_FILE = ROOT / "configs/development.json"
SPEC = read_json(SPEC_FILE, strict=True)
FLAGS = SPEC["flags"]
IMAGE_FRAMES = tuple(SPEC["image_frames"])
TOLERANCES = SPEC["presets"]


def settings(label, tolerance="default"):
    """Resolve an A-F label to the controls recorded with a capture.

    Parameters
    ----------
    label : str
        Configuration key in development.json. The flag string encodes
        adaptation, early termination and motion LOD in that order.
    tolerance : {'loose', 'default', 'tight'}, optional
        Multiply both GPU tolerances by 10, 1 or 0.1, respectively.
        Fixed-step runs accept only the default.

    Returns
    -------
    dict
        Complete settings, including the inactive controller for B2.

    Raises
    ------
    ValueError
        If the configuration, attempt budget or controller fails
        validation. Limits are checked at shader precision.
    """
    require(isinstance(label, str) and label in FLAGS, "AF_CONFIGURATION")
    bits = FLAGS[label]
    require(
        isinstance(bits, str)
        and len(bits) == 3
        and set(bits) <= {"0", "1"}
        and bits not in ("001", "101"),
        "AF_FLAGS",
    )
    require(tolerance in TOLERANCES and (bits[0] == "1" or tolerance == "default"), "AF_TOLERANCE")
    controls = {
        key: value for key, value in SPEC.items()
        if key not in ("flags", "presets")
    }
    for key in ("h", "captureRadius", "escapeRadius"):
        controls[key] = fp32(controls[key])
    require(type(controls["maxObjects"]) is int and 0 < controls["maxObjects"] <= 16, "AF_OBJECT_LAYOUT")
    for key, bit in zip(b2.FLAGS, bits, strict=True):
        controls[key] = bit == "1"
    controls["atol"] *= TOLERANCES[tolerance]
    controls["rtol"] *= TOLERANCES[tolerance]
    # Check the controller after conversion to shader precision.
    # Seven RHS calls per trial must fit the signed 32-bit counter.
    require(
        type(controls["maxAttempts"]) is int
        and 0 < controls["maxAttempts"] <= (2**31 - 1) // 7,
        "AF_ATTEMPT_LIMIT",
    )
    require(
        type(controls["maxSteps"]) is int and 0 < controls["maxSteps"] <= controls["maxAttempts"],
        "AF_STEP_LIMIT",
    )
    require(
        0 < fp32(controls["h_min"]) <= controls["h"] <= fp32(controls["h_max"]) <= 0.25
        and 0 < fp32(controls["safety"]) < 1
        and 0 < fp32(controls["minFactor"]) < 1
        and 1 < fp32(controls["maxFactor"]) < math.inf
        and 0 < fp32(controls["atol"]) < math.inf
        and 0 < fp32(controls["rtol"]) < math.inf,
        "AF_CONTROLLER",
    )
    for key in ("atol", "rtol", "h_min", "h_max", "safety", "minFactor", "maxFactor"):
        controls[key] = fp32(controls[key])
    return dict(
        controls,
        configuration=label,
        flags=bits,
        solver="B3" if bits[0] == "1" else "B2",
        preset=tolerance,
        gravity=False,
    )


def fp32(value):
    """Round to the host's binary32 representation."""
    return struct.unpack("f", struct.pack("f", value))[0]


def path_pose(frame):
    """Return azimuth and elevation in radians and radius in metres.

    Absolute 1/128-radian increments avoid accumulated camera drift
    over the 360-frame path.
    """
    require(type(frame) is int and 0 <= frame < SPEC["frames"], "AF_PATH_FRAME")
    outbound = min(SPEC["path_steps"], max(0, frame - SPEC["path_outbound"]))
    inbound = min(SPEC["path_steps"], max(0, frame - SPEC["path_inbound"]))
    offset = fp32(fp32(outbound - inbound) / fp32(SPEC["path_divisor"]))
    azimuth = fp32(fp32(SPEC["camera_azimuth"]) + offset)
    return azimuth, fp32(SPEC["camera_elevation"]), fp32(SPEC["camera_radius"])


def moving(frame):
    """Compare adjacent path frames, not the sparse saved images."""
    return frame > 0 and path_pose(frame) != path_pose(frame - 1)
