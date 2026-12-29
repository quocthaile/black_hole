"""Đọc khung hình thủ công. Mỗi lượt độc lập với các cặp B0/B1 và trace số học."""
from collections import defaultdict
from datetime import datetime
from statistics import mean, median
import math

from . import b2, provenance, timing
from .files import PROTOCOL, number, read_csv, read_json, require, write_csv, write_json
from .initial_protocol import seal
from .targets import B2_SOURCE, B2_TARGET, FRAME_SCHEMA, GPU_SCOPE, GPU_STAGES

PROTOCOL_DATA = read_json(PROTOCOL, strict=True)
WARMUP = PROTOCOL_DATA["warmup"]
FRAMES = PROTOCOL_DATA["frames"]
MIN_RUNS = 5
COMMON = ("frame warmup width height fb_width fb_height compute_width compute_height "
          "azimuth elevation radius horizontal_moves gravity event_flags").split()
CPU = "objects_ns grid_ns matrix_ns draw_grid_ns dispatch_cpu_ns quad_cpu_ns swap_ns poll_ns".split()
GPU = [f"gpu_{stage}_ns" for stage in GPU_STAGES]
WORK = "P M accepted rejected rhs sphere_tests errors budget".split()
COLUMNS = {"timing": ["frame_ns"], "profile": [*CPU, "rebuilt"], "workload": WORK}
METRICS = {"frame_ms": "ms/khung", "fps": "khung/s", "p99_ms": "ms"}


def check_source(meta):
    require(meta["schema"] == FRAME_SCHEMA, "FRAME_SCHEMA: phân tích hồ sơ cũ ở checkout đã thu")
    require(meta["target"] == B2_TARGET, "FRAME_TARGET")
    require(meta["variant"] == "B2" and meta["settings"]["configuration"] == "A"
            and all(meta["settings"][k] is False for k in b2.FLAGS), "FRAME_VARIANT")
    require(meta["source"] == "renderer" and meta["capture_mode"] == "manual"
            and meta["scene"] in ("static", "camera")
            and meta["mode"] in COLUMNS, "FRAME_SOURCE")
    require(meta["gpu_scope"] == (GPU_SCOPE if meta["mode"] == "profile" else "none"), "FRAME_GPU_SCOPE")


def check_events(rows, prepared):
    expected = [("READY", 0), ("F8", 0), ("READY_TO_SAVE", FRAMES), ("F9", FRAMES), ("END", FRAMES)]
    require([(r["event"], int(r["frame_count"])) for r in rows] == expected, "FRAME_F8_F9")
    times = [int(r["utc_ms"]) for r in rows]
    require(times == sorted(times) and times[0] >= int(datetime.fromisoformat(prepared).timestamp()*1000)
            and times[1] < times[2], "FRAME_UTC")


def startup(folder, meta):
    """Validate actual launch parameters against the archived host and shader contract."""
    fields = provenance.frame_adapter().evidence.startup_fields(folder)
    expected = {k: meta[k] for k in ("capture_id", "mode", "scene", "build_id", "target", "gpu_scope")}
    host = f"source/{B2_SOURCE.as_posix()}/black_hole.cpp"
    expected.update(image=f'{meta["schema"]}/{meta["target"]}/Release/{meta["build_id"]}',
                    host_sha256=meta["build_files"][host]["sha256"],
                    configuration="Release", window="800,600", framebuffer="800,600", viewport="0,0,800,600",
                    compute="200,150", local_size="16,16,1", steady="1", double_buffer="1",
                    ubo1="112,112", ubo2="16,16", ubo3="528,528", objects="3", fov_deg="60",
                    gravity="0", event_flags="0", gl_error="0", glfw_error="0", shader_spheres="2")
    for key, value in expected.items():
        require(fields.get(key) == value, f"FRAME_STARTUP {key}={fields.get(key)}")
    require(("counter_bits" in fields) == (meta["mode"] == "profile"), "FRAME_QUERY_MODE")
    for key in (*b2.FLAGS, "h", "captureRadius", "escapeRadius", "maxSteps", "maxObjects"):
        require(number(fields[key]) == b2.SPEC[key], "FRAME_SETTING "+key)
    controls = [b2.SPEC[k] for k in ("h", "maxSteps", "captureRadius", "escapeRadius")]
    require([number(v) for v in fields["shader_camera"].split(",")] == [*controls, 0, 0, 0, 0],
            "FRAME_SHADER_CONTROLS")
    for key, pair in (("shader_projection", [math.tan(math.pi/6), 4/3]), ("shader_disk", [2.2, 5.2])):
        values = [number(v) for v in fields[key].split(",")]
        require(len(values) == 2 and all(math.isclose(v, ref, rel_tol=1e-6) for v, ref in zip(values, pair)),
                "FRAME_"+key)
    require(number(fields["rs_m"]) > 0 and int(fields["msvc"]) > 0 and
            all(fields[k] for k in ("gl_vendor", "gl_renderer", "gl_version", "glsl_version")), "FRAME_GL")
    renderer = fields["gl_renderer"].lower()
    require(not any(tag in renderer for tag in ("llvmpipe", "softpipe", "swiftshader", "gdi generic",
            "basic render driver", "software rasterizer", "fixture", "mock")), "FRAME_SOFTWARE_GPU")
    require(number(fields["azimuth"]) == 0 and math.isclose(number(fields["elevation"]), math.pi/2, rel_tol=1e-7)
            and math.isclose(number(fields["radius"]), 6.34194e10, rel_tol=1e-7), "FRAME_DEFAULT_CAMERA")
    bodies = [[number(v) for v in fields[f"object.{i}"].split(",")] for i in range(3)]
    require(all(len(body) == 10 and body[1] > 0 and body[5] > 0 for body in bodies)
            and [body[0] for body in bodies] == [0, 0, 1], "FRAME_OBJECTS")
    return fields


def workload(row):
    """A partial failed stage can spend up to six RHS calls without accepting a step."""
    p, m, accepted, rejected, rhs, tests, errors, budget = [row[k] for k in WORK]
    require(p == row["compute_width"]*row["compute_height"] == 30000 and m == 2, "FRAME_RAYS")
    require(rejected == 0 and errors+budget <= p
            and budget*b2.SPEC["maxSteps"] <= accepted <= p*b2.SPEC["maxSteps"]
            and 6*accepted <= rhs <= 6*(accepted+errors)
            and m*accepted <= tests <= m*(accepted+p), "FRAME_WORK")
    row.update(steps_per_ray=accepted/p, rhs_per_ray=rhs/p)


def validate(rows, mode, scene, fields):
    """Validate warmup too. Only motion visible in a rendered frame counts."""
    require(len(rows) == FRAMES, "FRAME_COUNT")
    previous = number(fields["azimuth"])
    moves = changed = 0
    for i, row in enumerate(rows):
        require(list(row) == COMMON+COLUMNS[mode], "FRAME_COLUMNS")
        for key in row:
            if key in ("azimuth", "elevation", "radius"):
                row[key] = number(row[key])
            else:
                row[key] = int(row[key])
                require(0 <= row[key] < 2**63, f"FRAME_VALUE {i} {key}")
        require(row["frame"] == i and row["warmup"] == int(i < WARMUP), f"FRAME_ORDER {i}")
        require([row[k] for k in COMMON[2:8]] == [800, 600, 800, 600, 200, 150]
                and not row["gravity"] and not row["event_flags"], f"FRAME_WINDOW {i}")
        require(row["elevation"] == number(fields["elevation"]) and row["radius"] == number(fields["radius"])
                and row["horizontal_moves"] >= moves, f"FRAME_CAMERA {i}")
        if scene == "static" or i <= WARMUP:
            require(row["azimuth"] == previous and row["horizontal_moves"] == 0, f"FRAME_MOTION {i}")
        if row["azimuth"] != previous:
            require(row["horizontal_moves"] > moves, f"FRAME_DRAG {i}")
            changed += 1
        previous, moves = row["azimuth"], row["horizontal_moves"]
        if mode == "workload":
            workload(row)
        if mode == "profile":
            require(row["rebuilt"] in (0, 1), "FRAME_REBUILD")
    require(changed == int(fields["changed_frames"]) and (scene != "camera" or changed > 0), "FRAME_MOTION")
    return changed


def attach_gpu(rows, queries):
    """The shared reader already validated each pair; map by issue, not read frame."""
    for query in queries:
        i = int(query["frame"])
        key = "gpu_"+query["stage"]+"_ns"
        value = None
        if query["available"] == "1":
            value = int(query["elapsed_ns"])
        rows[i][key] = value
        rows[i][key+"_reason"] = query["reason"]


def summarize(rows, meta, fields, floor, changed):
    """Compute per-run statistics. There is no FPS criterion in this protocol."""
    mode = meta["mode"]
    scored = rows[WARMUP:]
    driver = meta["driver_override"]
    verified = bool(driver) and all(fields[k] == "0" for k in
                                    ("swap_requested", "swap_error", "swap_first", "swap_last", "glfw_error"))
    reasons = [] if verified else ["VSYNC_UNVERIFIED"]
    if not driver:
        reasons.append("Thiếu bằng chứng driver")
    conditions = seal([meta["schema"], meta["target"], meta["gpu_scope"], meta["build_id"],
                       meta["runtime_hash"], meta["checkout_sha"], meta["machine"],
                       meta["variant"], meta["settings"], meta["shader_sha256"], meta["scene"], mode,
                       driver and driver["vrr"], {k: v for k, v in fields.items()
                       if k not in ("capture_id", "changed_frames", "counter_bits")}])
    run = dict(session_id=meta["session_id"], capture_id=meta["capture_id"], variant=meta["variant"],
               schema=meta["schema"], target=meta["target"], gpu_scope=meta["gpu_scope"],
               mode=mode, scene=meta["scene"], samples=len(scored), changed_frames=changed,
               conditions=conditions, machine=meta["machine"]["machine_id"], gpu=fields["gl_renderer"],
               build_id=meta["build_id"], vrr=driver["vrr"] if driver else None, vsync_verified=verified,
               floor_ns=floor, **meta["settings"])
    metrics = []
    if mode == "timing":
        values = [r["frame_ns"] for r in scored]
        stats = timing.frame_stats(values)
        if floor is None or stats["fps"] is None or min(stats["frame_ms"], stats["p99_ms"])*1e6 <= floor:
            reasons.append("CLOCK_RESOLUTION")
        for key, unit in METRICS.items():
            metrics.append(dict(metric=key, value=stats[key], unit=unit, samples=len(values), reason=""))
    else:
        names = [*CPU, *GPU, "rebuilt"] if mode == "profile" else [*WORK, "steps_per_ray", "rhs_per_ray"]
        for key in names:
            values = [r[key] for r in scored if r[key] is not None]
            note = ""
            if len(values) < len(scored):
                note = ", ".join(sorted({r[key+"_reason"] for r in scored if r[key] is None}))
            value = mean(values) if values else None
            unit = "ns/khung" if key.endswith("_ns") else "trung bình/khung"
            if key in CPU and (floor is None or value <= floor):
                note = "CLOCK_RESOLUTION"
            if key == "rebuilt":
                value, unit = sum(values), "lần/lượt"
            if key.endswith("_per_ray"):
                unit = "bước/tia" if key == "steps_per_ray" else "RHS/tia"
            metrics.append(dict(metric=key, value=value, unit=unit, samples=len(values), reason=note))
            if key in GPU:
                run[key+"_samples"] = len(values)
                run[key+"_reason"] = note
    for metric in metrics:
        metric.update(target=run["target"], build_id=run["build_id"], gpu_scope=run["gpu_scope"])
    run.update({m["metric"]: m["value"] for m in metrics})
    run["units"] = ", ".join(m["metric"]+" ("+m["unit"]+")" for m in metrics)
    run.update(eligible=mode == "timing" and not reasons, reason=" · ".join(reasons),
               status="HỢP LỆ" if mode == "timing" and not reasons else "CHỈ CHẨN ĐOÁN")
    return run, metrics


def evaluate(config, track, data, out, batch):
    manifest = data["manifest"]
    meta = provenance.manual_frame(config, track, manifest, batch)
    check_source(meta)
    folder = config.parent
    fields = startup(folder, meta)
    check_events(read_csv(folder/"events.csv"), meta["utc"])
    rows = read_csv(folder/"frames.csv")
    changed = validate(rows, meta["mode"], meta["scene"], fields)
    evidence = provenance.frame_adapter().evidence
    calibration = evidence.calibration(folder)
    if meta["mode"] == "profile":
        attach_gpu(rows, evidence.query_intervals(folder, fields))
    run, metrics = summarize(rows, meta, fields, calibration["floor_ns"], changed)
    run.update(analysis_id=manifest["analysis_id"], raw_manifest=manifest["experiment"]["raw_manifest"],
               report="dashboard.html")
    data.update(frame_runs=[run], frame_metrics=metrics)
    manifest.update(startup=fields, calibration=calibration)
    if run["reason"]:
        data["issues"].append(run["reason"])
    # A detailed row remains interpretable when exported separately from the manifest.
    for row in rows:
        row.update(variant=meta["variant"], target=meta["target"], build_id=meta["build_id"],
                   gpu_scope=meta["gpu_scope"])
        for key in ("configuration", "solver", *b2.FLAGS, "h", "atol", "rtol", "h_min", "h_max", "maxSteps"):
            row[key] = meta["settings"][key]
    write_csv(out/"frames.csv", rows)
    write_csv(out/"summary.csv", [run])
    write_csv(out/"metrics.csv", metrics)
    entry = {k: manifest[k] for k in ("command", "variant", "session_id", "analysis_id",
                                      "checkout_sha", "index_sha256")}
    write_json(out/"batch_entry.json", entry)
    return True


def groups(runs):
    """Aggregate verified timings per condition, giving each capture exactly one vote."""
    by_condition = defaultdict(list)
    seen = set()
    for run in runs:
        require(run["capture_id"] not in seen, "DUPLICATE_CAPTURE")
        seen.add(run["capture_id"])
        require(run["schema"] == FRAME_SCHEMA and run["variant"] == "B2"
                and run["target"] == B2_TARGET and run["mode"] in COLUMNS, "FRAME_GROUP_SOURCE")
        require(run["gpu_scope"] == (GPU_SCOPE if run["mode"] == "profile" else "none"), "FRAME_GPU_SCOPE")
        if run["mode"] == "timing" and run["eligible"]:
            by_condition[run["conditions"]].append(run)
    result = []
    for key, group in by_condition.items():
        ready = len(group) >= MIN_RUNS
        for metric, unit in METRICS.items():
            values = [r[metric] for r in group]
            result.append(dict(conditions=key, scene=group[0]["scene"], variant=group[0]["variant"],
                               target=group[0]["target"], build_id=group[0]["build_id"],
                               gpu_scope=group[0]["gpu_scope"],
                               metric=metric, unit=unit, runs=len(values),
                               status="ĐỦ LƯỢT" if ready else "CHƯA ĐỦ LƯỢT",
                               median=median(values) if ready else None,
                               minimum=min(values) if ready else None, maximum=max(values) if ready else None))
    return result
