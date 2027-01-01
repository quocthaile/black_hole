"""Read-only check of the frozen DP5 source. This is not the numerical b2_lock.json."""
import argparse
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.session import HERE, ROOT, git, hash_bytes, lf, read_json, require
from core.targets import B2_SOURCE

ORIGIN = "21fb040a204ef1fa14001efab0985b4d469171ee"
MANIFEST = HERE/"b2/b2_snapshot.json"
# Archive::open reads hashes in this order, not the display order of STAGES.
SHADERS = ("geodesic.comp", "grid.vert", "grid.frag")
HOST = B2_SOURCE/"black_hole.cpp"


def verify(root=ROOT):
    """Use the checked-in manifest even for archived or temporary copies."""
    spec = read_json(MANIFEST, strict=True)
    files = spec["sha256"]
    expected = {"black_hole.cpp", *SHADERS}
    require(spec["origin_sha"] == ORIGIN and spec["directory"] == B2_SOURCE.as_posix()
            and spec["normalize"] == "CRLF->LF" and set(files) == expected, "B2_SNAPSHOT_MANIFEST")
    folder = root/B2_SOURCE
    require(folder.is_dir() and folder.resolve() == folder, f"B2_SNAPSHOT_DIRECTORY {folder}")
    actual = {path.name for path in folder.iterdir()}
    require(actual == expected, f"B2_SNAPSHOT_FILES missing={expected-actual} extra={actual-expected}")
    for name, sha in files.items():
        path = folder/name
        require(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1,
                f"B2_SNAPSHOT_LINK {path}")
        require(hash_bytes(lf(path.read_bytes())) == sha, f"B2_SNAPSHOT_HASH {path}")
    return spec


def check_origin():
    # Compare to Git, never to the development shaders: they may change in B3.
    spec = verify()
    # The terminal-color fix postdates the split. Check its pre-fix digest
    # against Git; verify() checks the corrected working tree independently.
    origin_hashes = spec["sha256"] | spec["origin_shader_overrides"]
    for name in SHADERS:
        original = git("show", f"{ORIGIN}:shaders/{name}")
        require(hash_bytes(lf(original)) == origin_hashes[name], f"B2_ORIGIN_SHADER {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True, help="Verify only; never update hashes")
    parser.parse_args()
    try:
        check_origin()
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"BLOCKED {error}")
    print(f"B2 snapshot OK: {B2_SOURCE.as_posix()} (4 files, origin {ORIGIN})")
