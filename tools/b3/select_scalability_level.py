"""Select the development compute grids for the P1-P5 study. No builds or captures.

Run from the repository root. Preview with
    python tools/b3/select_scalability_level.py P4
Add --apply to change only compute and lod_compute. Reconfigure and rebuild
BlackHole3D after any change. Finish all analyses before switching levels.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "src/blackhole-evaluation/configs/development.json"
LEVELS = {
    "P1": ((100, 75), (48, 36)),  # round down in units of 4 x 3
    "P2": ((160, 120), (80, 60)),
    "P3": ((200, 150), (100, 75)),
    "P4": ((320, 240), (160, 120)),
    "P5": ((400, 300), (200, 150)),
}


def select(raw, level):
    spec = json.loads(raw)
    current = tuple(tuple(spec[k]) for k in ("compute", "lod_compute"))
    if current not in LEVELS.values():
        raise ValueError("Unrecognized grid pair. Preserve the custom configuration.")
    expected = dict(window=[800, 600], frames=360, fov_deg=60, path_version="path-v1",
                    path_outbound=89, path_inbound=209, path_steps=60, path_divisor=128,
                    lod_policy="motion-v1", h=1/32, atol=1e-6, rtol=1e-5)
    if any(spec.get(k) != v for k, v in expected.items()):
        raise ValueError("Unexpected P1-P5 study settings. Review the protocol first.")
    updated = raw
    for key, values in zip(("compute", "lod_compute"), LEVELS[level], strict=True):
        pattern = rb'("' + key.encode() + rb'"\s*:\s*\[\s*)\d+(\s*,\s*)\d+(\s*\])'
        x, y = (str(v).encode() for v in values)
        updated, count = re.subn(
            pattern, lambda m: m[1] + x + m[2] + y + m[3], updated
        )
        if count != 1:
            raise ValueError("Missing or ambiguous " + key)
        spec[key] = list(values)
    if json.loads(updated) != spec:
        raise ValueError("Unexpected change outside the two grids.")
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", choices=LEVELS)
    parser.add_argument("--apply", action="store_true", help="write development.json")
    args = parser.parse_args()
    if CONFIG.is_symlink():
        parser.error("Expected a regular development.json file.")
    raw = CONFIG.read_bytes()
    updated = select(raw, args.level)
    full, lod = LEVELS[args.level]
    p, low = math.prod(full), math.prod(lod)
    print(args.level, "compute", full, "lod_compute", lod)
    print("Expected rays over 300 frames per run: A-D", 300*p, "E-F", 180*p + 120*low)
    print("Target SHA256", hashlib.sha256(updated).hexdigest())
    if not args.apply:
        print("Preview only. Add --apply to select this level.")
        return
    if raw == updated:
        print("Configuration already selected. Verify the build.")
        return
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(updated)
    try:
        temp.chmod(CONFIG.stat().st_mode & 0o777)
        if CONFIG.read_bytes() != raw:
            raise RuntimeError("Concurrent edit. No grid settings written.")
        temp.replace(CONFIG)
    finally:
        temp.unlink(missing_ok=True)
    print("Reconfigure and rebuild BlackHole3D before capture.")


if __name__ == "__main__":
    main()
