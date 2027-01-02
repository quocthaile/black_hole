"""Merge explicitly selected verified batch directories after restoring P3.

Run: python merge_complexity.py results/p3-batch results/p1-batch --out results/trend
Missing levels are reported, never estimated. Changed sources abort the merge.
"""
import argparse

from core.complexity import LEVELS
from core.files import ROOT, digest, local, read_csv, read_json, require, write_csv


def merge(folders, destination):
    """Verify saved products without comparing raw inputs to today's grid."""
    combined, levels, captures, conditions = [], set(), set(), set()
    settings = {}
    for folder in folders:
        manifest = read_json(folder / "manifest.json", strict=True)
        require(manifest["command"] == "batch" and manifest["verified"] is True
                and manifest["test_only"] is False, "COMPLEXITY_UNVERIFIED")
        sources = manifest["complexity_sources"]
        require({"complexity_gpu.csv", "complexity_captures.csv", "batch.csv", "pairs.csv",
                 "speedups.csv"} <= sources.keys(),
                "COMPLEXITY_INCOMPLETE")
        for name, checksum in sources.items():
            path = (folder / name).resolve()
            require(path.is_relative_to(folder) and digest(path) == checksum, "COMPLEXITY_HASH")
        rows = read_csv(folder / "complexity_gpu.csv")
        level = rows[0]["level"]
        require(level in LEVELS.values() and level not in levels, "COMPLEXITY_LEVEL")
        levels.add(level)
        require(len({r["build_id"] for r in rows}) == 1, "COMPLEXITY_BUILD")
        for row in read_csv(folder / "complexity_captures.csv"):
            require(row["level"] == level and row["capture_id"] not in captures,
                    "COMPLEXITY_CAPTURE")
            captures.add(row["capture_id"])
            label = row["configuration"]
            require(settings.setdefault(label, row["trend_settings"]) == row["trend_settings"],
                    "COMPLEXITY_SETTINGS")
            conditions.add(tuple(row[k] for k in ("machine", "gpu", "driver", "camera_path",
                                                  "power_source", "power_plan", "checkout_sha",
                                                  "adapter_id", "windows_build", "gl_version",
                                                  "path_version", "fov_deg", "window")))
        checksum = digest(folder / "manifest.json")
        combined.extend(dict(row, batch=str(folder), manifest_sha256=checksum) for row in rows)
    require(len(conditions) == 1, "COMPLEXITY_CONDITIONS")
    destination.mkdir(parents=True, exist_ok=False)
    columns = dict.fromkeys(k for row in combined for k in row)
    write_csv(destination / "complexity_gpu.csv", [columns | row for row in combined])
    print("Thiếu mức:", sorted(set(LEVELS.values()) - levels))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    paths = [local(p) for p in [*args.folders, args.out]]
    require(all(p.is_relative_to(ROOT / "results") for p in paths), "COMPLEXITY_PATH")
    merge(paths[:-1], paths[-1])
