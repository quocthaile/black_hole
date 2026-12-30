"""Development settings shared with the CMake-generated C++ table.

Read configs/af.json and configs/b2.json and return settings and
dispatch poses without writing files.
Example: python benchmarks/b1/run.py af --help
"""
import math
import struct

from . import b2, targets
from .files import ROOT, read_json, require

TARGET = targets.AF_TARGET
VARIANT = targets.AF_VARIANT
FRAME_SCHEMA = targets.AF_FRAME_SCHEMA
SPEC_FILE = ROOT / "configs/af.json"
SPEC = read_json(SPEC_FILE, strict=True)
FLAGS = SPEC["flags"]
IMAGE_FRAMES = tuple(SPEC["image_frames"])
TOLERANCES = {"loose": 10, "default": 1, "tight": 0.1}


def settings(label, tolerance="default"):
    """Resolve an A-F label to the controls recorded with a capture.

    Parameters
    ----------
    label : str
        Configuration key in af.json. The flag string encodes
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
        key: b2.SPEC[key]
        for key in ("h", "maxSteps", "captureRadius", "escapeRadius", "maxObjects")
    }
    controls.update(
        {key: value for key, value in SPEC.items() if key not in ("flags", "image_frames")}
    )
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
        0 < fp32(controls["h_min"]) <= controls["h"] <= fp32(controls["h_max"]) <= 0.25
        and 0 < fp32(controls["safety"]) < 1
        and 0 < fp32(controls["minFactor"]) < 1
        and 1 < fp32(controls["maxFactor"]) < math.inf
        and 0 < fp32(controls["atol"]) < math.inf
        and 0 < fp32(controls["rtol"]) < math.inf,
        "AF_CONTROLLER",
    )
    return dict(
        controls,
        configuration=label,
        flags=bits,
        solver="B3" if bits[0] == "1" else "B2",
        window=[800, 600],
        compute=[200, 150],
        fov_deg=60,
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
    require(type(frame) is int and 0 <= frame < 360, "AF_PATH_FRAME")
    outbound = min(60, max(0, frame - 89))
    inbound = min(60, max(0, frame - 209))
    return (outbound - inbound) / 128, fp32(math.pi / 2), fp32(6.34194e10)


def moving(frame):
    """Compare adjacent path frames, not the sparse saved images."""
    return frame > 0 and path_pose(frame) != path_pose(frame - 1)
