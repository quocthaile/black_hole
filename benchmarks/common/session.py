"""Shared b1-v1 paths and byte identities. Used by python benchmarks/run.py prepare."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
EVALUATION = ROOT / "src/blackhole-evaluation"
sys.path.insert(0, str(EVALUATION))
from core import grid, timing
from core.files import digest, read_json, write_json, read_csv, write_csv, require, PROTOCOL

B1 = read_json(HERE / "b0_b1/protocol.json")
P = read_json(PROTOCOL)
SCENES = B1["scenes"]
SUITES = {"diagnostic": grid.DIAG, "original": grid.ORIG}
SOURCES = {"B0": ROOT / "src/baseline", "B1": ROOT / "src/cpu_hotpath"}
STAGES = ("quad.vert", "quad.frag", "grid.vert", "grid.frag", "geodesic.comp")


def historical_match(matches, diagnostic):
    """Historical pins are advisory only for explicitly relaxed benchmarks."""
    if not matches and os.environ.get("BLACK_HOLE_BENCHMARK_POLICY") == "integrity_relaxed":
        print(f"integrity_relaxed: {diagnostic}", file=sys.stderr)
    else:
        require(matches, diagnostic)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def lf(data):
    return data.replace(b"\r\n", b"\n")


def hash_bytes(data):
    return sha256(data).hexdigest()


def identity(data):
    return hash_bytes(json.dumps(data, sort_keys=True, ensure_ascii=False,
                                 separators=(",", ":"), allow_nan=False).encode())


def inventory(directory, exclude=()):
    """Include hidden files. Reject links before trusting a path in a manifest."""
    files = {}
    require(directory.is_dir() and not directory.is_symlink(), f"MISSING {directory}")
    for path in sorted(directory.rglob("*")):
        name = path.relative_to(directory).as_posix()
        require(not path.is_symlink(), f"LINK {path}")
        if path.is_file() and name not in exclude:
            files[name] = dict(bytes=path.stat().st_size, sha256=digest(path))
    return files


def safe_id(value):
    import re
    require(re.fullmatch("[A-Za-z0-9_-]{1,80}", value), f"Invalid ID {value}")
    return value


def session_path(value):
    base = (ROOT / "benchmarks/results").resolve()
    path = Path(value).resolve()
    require(path.parent == base, "Use benchmarks/results/<session_id>")
    safe_id(path.name)
    return path
