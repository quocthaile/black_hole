"""Export measured work from verified development batch children, before rebuilding."""
from statistics import median

from .files import digest, read_csv, read_json, require, write_csv
from .frame import STOPS
from .provenance import seal

LEVELS = {(100, 75): "P1", (160, 120): "P2", (200, 150): "P3",
          (320, 240): "P4", (400, 300): "P5"}


def workload(rows):
    """Sum scored ray counters before division; padded invocations never count."""
    require([int(r["frame"]) for r in rows] == list(range(360)), "COMPLEXITY_FRAMES")
    scored = rows[60:]
    require(all(int(r["P"]) == int(r["compute_width"]) * int(r["compute_height"])
                and int(r["M"]) == 2 for r in scored), "COMPLEXITY_GRID")
    counts = {k: sum(int(r[k]) for r in scored)
              for k in ("P", "accepted", "rejected", "rhs", "sphere_tests", "errors",
                        "budget", *STOPS)}
    values = {k + "_total": v for k, v in counts.items()}
    for name, counter in (("steps", "accepted"), ("rejected", "rejected"),
                          ("rhs", "rhs"), ("tests", "sphere_tests")):
        values[name + "_per_ray"] = counts[counter] / counts["P"]
    return values


def export(out, runs, data):
    """Keep one observation per capture; attach report paths and byte digests."""
    rows, paths = [], set()
    for run in runs:
        if run["variant"] != "development" or run["scene"] != "path":
            continue
        folder = (out / run["report"]).parent
        grid = tuple(run["compute"])
        require(grid in LEVELS, "COMPLEXITY_GRID")
        row = dict(run, level=LEVELS[grid])
        child = read_json(folder / "manifest.json", strict=True)
        raw = child["experiment"]["raw"]
        settings = {k: v for k, v in raw["settings"].items() if k not in ("compute", "lod_compute")}
        row["trend_settings"] = seal(settings)
        row.update(checkout_sha=raw["checkout_sha"], gl_version=child["startup"]["gl_version"],
                   adapter_id=raw["machine"]["adapter_id"], windows_build=raw["machine"]["windows_build"])
        if run["mode"] == "workload":
            row.update(workload(read_csv(folder / "frames.csv")))
            require(row["steps_per_ray"] == run["steps_per_ray"]
                    and row["rhs_per_ray"] == run["rhs_per_ray"], "COMPLEXITY_METRICS")
            if row["level"] == "P3":
                expected = 6300000 if run["configuration"] in ("E", "F") else 9000000
                require(row["P_total"] == expected, "COMPLEXITY_P3")
            paths.add(folder / "distribution.csv")
        rows.append(row)
        paths.update(folder / name for name in ("manifest.json", "frames.csv", "metrics.csv"))
    if not rows:
        return
    require(len({r["capture_id"] for r in rows}) == len(rows), "COMPLEXITY_CAPTURE")
    require(len({(r["level"], r["build_id"], r["machine"], r["gpu"],
                  r["driver"], r["camera_path"]) for r in rows}) == 1, "COMPLEXITY_BUILD")
    columns = dict.fromkeys(k for row in rows for k in row)
    target = out / "complexity_captures.csv"
    write_csv(target, [columns | row for row in rows])
    paths.add(target)
    summaries = []
    for label in sorted({r["configuration"] for r in rows}):
        group = [r for r in rows if r["configuration"] == label]
        first = group[0]
        keys = ("level", "configuration", "build_id", "machine", "gpu", "driver", "camera_path",
                "adapter_id", "windows_build", "gl_version")
        summary = {k: first[k] for k in keys}
        summary["checkout_sha"] = ",".join(sorted({row["checkout_sha"] for row in group}))
        require(all(r[k] == first[k] for r in group for k in
                    (*keys, "evidence_key", "trend_settings", "power_plan", "power_source")),
                "COMPLEXITY_CONDITIONS")
        for mode, fields in (
            ("workload", [*workload_fields(group), "M"]),
            ("profile", ["grid_ns", "draw_grid_ns", "dispatch_cpu_ns", "gpu_grid_ns",
                         "gpu_compute_ns", "gpu_quad_ns"]),
            ("timing", ["frame_ms", "fps", "p99_ms"]),
        ):
            selected = [r for r in group if r["mode"] == mode]
            summary[mode + "_captures"] = len(selected)
            if mode == "timing":
                selected = [r for r in selected if r["eligible"]]
                summary["eligible_timings"] = len(selected)
            for field in fields:
                values = [r[field] for r in selected if r.get(field) is not None]
                summary[field] = median(values) if values else None
                if field.startswith("gpu_"):
                    summary[field + "_samples"] = sum(r[field + "_samples"] for r in selected)
        summaries.append(summary)
    target = out / "complexity_gpu.csv"
    keys = dict.fromkeys(k for row in summaries for k in row)
    write_csv(target, [keys | row for row in summaries])
    paths.add(target)
    for record in data.get("batch", []):
        if record["command"] == "af":
            paths.add((out / record["report"]).parent / "manifest.json")
    for name in ("pairs.csv", "speedups.csv", "accuracy.csv", "image_summary.csv", "batch.csv"):
        if (out / name).is_file():
            paths.add(out / name)
    data["manifest"]["complexity_sources"] = {
        p.relative_to(out).as_posix(): digest(p) for p in sorted(paths)
    }


def workload_fields(group):
    """Select totals and weighted per-ray quantities from scored captures."""
    return sorted({k for row in group for k in row if k.endswith(("_total", "_per_ray"))})
