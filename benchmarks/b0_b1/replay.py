"""Create B1V1 inputs (.bin and .json) from protocol.json.
Example: python benchmarks/b0_b1/replay.py build/replay-check
"""
import argparse
import math
from pathlib import Path
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.session import P, SCENES, SUITES, hash_bytes, require, write_json

HEADER = struct.Struct("<I6f4BI")
OBJECT = struct.Struct("<12f")


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


MASS = f32(8.54e36)
RADIUS = f32(6.34194e10)


def initial():
    """Use the rounded mass stored by the constructor before computing r_s."""
    rs = 2 * 6.67430e-11 * MASS / (299792458.0 ** 2)
    camera = [0, 0, 0, RADIUS, 0, math.pi/2, 0, 0, 0, 0]
    objects = [
        [4e11, 0, 0, 4e10, 1, 1, 0, 1, 1.98892e30, 0, 0, 0],
        [0, 0, 4e11, 4e10, 1, 0, 0, 1, 1.98892e30, 0, 0, 0],
        [0, 0, 0, rs, 0, 0, 0, 1, MASS, 0, 0, 0],
    ]
    return camera, objects


def records(scene):
    require(scene in SUITES or scene in SCENES, f"Unknown scene {scene}")
    names = SUITES.get(scene, [scene] * P["frames"])
    cam, objects = initial()
    for frame, name in enumerate(names):
        # The diagnostic edits are cumulative. Original starts at S0 independently.
        if name == "orbit":
            cam[4:6] = [.25, 1.25]
        elif name == "zoom":
            cam[3] = 5.5e10
        elif name == "y_only":
            objects[0][1] = 1e10
        elif name == "radius_only":
            objects[0][3] = 5e10
        elif name == "color_only":
            objects[0][4:8] = [0, 1, 1, 1]
        elif name == "velocity_only":
            objects[0][9] = 1024
        elif name == "x_only":
            objects[2][0] = 1e10
        elif name == "z_only":
            objects[2][2] = 1e10
        elif name == "mass_only":
            objects[2][8] = .75 * MASS
        elif name == "reorder":
            objects.reverse()
        elif name == "add":
            objects.append(objects[1].copy())
            objects[-1][0] = -4e11
        elif name == "remove":
            objects.pop()
        elif name == "empty":
            objects.clear()
        elif name == "restore":
            cam, objects = initial()
        elif scene == "camera":
            r = frame % 60
            u = min(r, 60-r) / 30
            cam[3:5] = [RADIUS * (1 - .125*u), .5*u]
            cam[6] = cam[8] = 1
        elif scene in SCENES:
            j = frame * SCENES[scene] // 10
            objects[2][8] = MASS if j % 2 == 0 else .75 * MASS
        record = HEADER.pack(frame, *cam, len(objects))
        for obj in objects:
            record += OBJECT.pack(*obj)
        yield name, record


def decode(data, scene):
    """Check exact records, including flags, object count, finiteness and order.
    Compute the ordered cache key from serialized floats, including frame 59.
    """
    expected = list(records(scene))
    require(data[:8] == struct.pack("<4sI", b"B1V1", len(expected)), "B1V1 header/count")
    offset = 8
    previous = None
    index = []
    for frame, (name, record) in enumerate(expected):
        raw = data[offset:offset+len(record)]
        require(raw == record, f"REPLAY_MISMATCH {scene}/{frame}")
        count = HEADER.unpack_from(raw)[-1]
        key = []
        for i in range(count):
            obj = OBJECT.unpack_from(raw, HEADER.size + OBJECT.size*i)
            key.append((obj[0], obj[2], obj[8]))
        index.append(dict(frame=frame, case_id=name, count=count, state_sha256=hash_bytes(raw),
                          changed=previous is not None and key != previous))
        previous = key
        offset += len(raw)
    require(offset == len(data), "Trailing bytes")
    return index


def create(out):
    out.mkdir(parents=True)
    for scene in [*SUITES, *SCENES]:
        rows = list(records(scene))
        data = struct.pack("<4sI", b"B1V1", len(rows)) + b"".join(raw for _, raw in rows)
        (out / (scene+".bin")).write_bytes(data)
        write_json(out / (scene+".json"), decode(data, scene))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New input directory")
    create(parser.parse_args().output)
