"""Validate manual captures separately from replay and solver traces."""
from collections import defaultdict
from datetime import datetime
from statistics import mean, median
import math

from . import b2, provenance, timing
from .development import config as af_config
from .files import PROTOCOL, number, read_csv, read_json, require, write_csv, write_json
from .initial_protocol import seal
from .targets import B2_SOURCE, B2_TARGET, FRAME_SCHEMA, GPU_SCOPE, GPU_STAGES

PROTOCOL_DATA = read_json(PROTOCOL, strict=True)
WARMUP = PROTOCOL_DATA["warmup"]
FRAMES = PROTOCOL_DATA["frames"]
MIN_RUNS = 5
COMMON = (
    "frame warmup width height fb_width fb_height compute_width compute_height "
    "azimuth elevation radius horizontal_moves gravity event_flags"
).split()
CPU = (
    "objects_ns grid_ns matrix_ns draw_grid_ns dispatch_cpu_ns quad_cpu_ns swap_ns poll_ns"
).split()
GPU = [f"gpu_{stage}_ns" for stage in GPU_STAGES]
WORK = "P M accepted rejected rhs sphere_tests errors budget".split()
STOPS = (
    "stop_capture stop_disk stop_object stop_escape stop_budget stop_bad_direction stop_horizon "
    "stop_pole stop_nonfinite stop_angular_step stop_end stop_error_too_large stop_step_underflow "
    "stop_no_progress stop_attempt_budget stop_invalid_parameters"
).split()
CAMERA_PATHS = {"static": "static", "camera": "manual", "path": af_config.SPEC["path_version"]}
COLUMNS = {"timing": ["frame_ns"], "profile": [*CPU, "rebuilt"], "workload": WORK}
METRICS = {"frame_ms": "ms/khung", "fps": "khung/s", "p99_ms": "ms"}


def check_source(meta):
    """Check schema, target and controls before reading rows."""
    if meta["schema"] == af_config.FRAME_SCHEMA:
        require(
            meta["target"] == af_config.TARGET
            and meta["variant"] == af_config.VARIANT
            and meta.get("executable") == af_config.TARGET + ".exe",
            "FRAME_TARGET",
        )
        expected = af_config.settings(meta["settings"]["configuration"])
        require(seal(meta["settings"]) == seal(expected), "FRAME_VARIANT")
        require(
            meta["scene"] in CAMERA_PATHS
            and meta.get("camera_path") == CAMERA_PATHS[meta["scene"]],
            "FRAME_PATH",
        )
    else:
        require(
            meta["schema"] == FRAME_SCHEMA,
            "FRAME_SCHEMA: phân tích hồ sơ cũ ở checkout đã thu",
        )
        require(meta["target"] == B2_TARGET, "FRAME_TARGET")
        require(
            meta["variant"] == "B2"
            and meta["settings"]["configuration"] == "A"
            and all(meta["settings"][k] is False for k in b2.FLAGS),
            "FRAME_VARIANT",
        )
        require(meta["scene"] in ("static", "camera"), "FRAME_SOURCE")
    require(
        meta["source"] == "renderer"
        and meta["capture_mode"] == "manual"
        and meta["mode"] in COLUMNS,
        "FRAME_SOURCE",
    )
    require(
        meta["gpu_scope"] == (GPU_SCOPE if meta["mode"] == "profile" else "none"),
        "FRAME_GPU_SCOPE",
    )


def check_events(rows, prepared, frames=FRAMES):
    expected = [
        ("READY", 0),
        ("F8", 0),
        ("READY_TO_SAVE", frames),
        ("F9", frames),
        ("END", frames),
    ]
    require([(r["event"], int(r["frame_count"])) for r in rows] == expected, "FRAME_F8_F9")
    times = [int(r["utc_ms"]) for r in rows]
    require(
        times == sorted(times)
        and times[0] >= int(datetime.fromisoformat(prepared).timestamp() * 1000)
        and times[1] < times[2],
        "FRAME_UTC",
    )


def startup(folder, meta):
    """Check launch parameters against the host and shader contract."""
    fields = provenance.frame_adapter().evidence.startup_fields(folder)
    expected = {
        k: meta[k]
        for k in ("capture_id", "mode", "scene", "build_id", "target", "gpu_scope")
    }
    host = f"source/{B2_SOURCE.as_posix()}/black_hole.cpp"
    development = meta["schema"] == af_config.FRAME_SCHEMA
    if development:
        host = "source/src/black_hole.cpp"
    expected.update(
        image=f'{meta["schema"]}/{meta["target"]}/Release/{meta["build_id"]}',
        host_sha256=meta["build_files"][host]["sha256"],
        configuration="Release",
        window="800,600",
        framebuffer="800,600",
        viewport="0,0,800,600",
        compute="200,150",
        local_size="16,16,1",
        steady="1",
        double_buffer="1",
        ubo1="112,112",
        ubo2="16,16",
        ubo3="528,528",
        objects="3",
        fov_deg="60",
        gravity="0",
        event_flags="0",
        gl_error="0",
        glfw_error="0",
        shader_spheres="2",
    )
    controls = b2.SPEC
    if development:
        controls = meta["settings"]
        expected.update(
            window=",".join(map(str, controls["window"])),
            framebuffer=",".join(map(str, controls["window"])),
            viewport="0,0," + ",".join(map(str, controls["window"])),
            compute=",".join(map(str, controls["compute"])),
            fov_deg=format(af_config.fp32(controls["fov_deg"]), ".17g"),
            ubo1="144,144",
            af_configuration=controls["configuration"],
            flags=controls["flags"],
            camera_path=meta["camera_path"],
        )
    for key, value in expected.items():
        require(fields.get(key) == value, f"FRAME_STARTUP {key}={fields.get(key)}")
    require(("counter_bits" in fields) == (meta["mode"] == "profile"), "FRAME_QUERY_MODE")
    for key in (*b2.FLAGS, "h", "captureRadius", "escapeRadius", "maxSteps", "maxObjects"):
        require(number(fields[key]) == controls[key], "FRAME_SETTING " + key)
    base = [controls[k] for k in ("h", "maxSteps", "captureRadius", "escapeRadius")]
    flags = [int(controls[k]) for k in b2.FLAGS]
    require(
        [number(v) for v in fields["shader_camera"].split(",")] == [*base, 0, *flags],
        "FRAME_SHADER_CONTROLS",
    )
    if development:
        # The host prints the promoted float with 17 digits. Round
        # planned decimals once to FP32 instead of using a tolerance.
        keys = ("atol", "rtol", "h_min", "h_max", "safety", "minFactor", "maxFactor")
        expected_controller = [
            controls["maxAttempts"],
            *(af_config.fp32(controls[k]) for k in keys),
            0,
        ]
        require(
            [number(v) for v in fields["shader_controller"].split(",")] == expected_controller,
            "FRAME_SHADER_CONTROLLER",
        )
    aspect = controls["compute"][0] / controls["compute"][1] if development else 4 / 3
    half_fov = math.radians(number(fields["fov_deg"])) / 2
    for key, pair in (
        ("shader_projection", [math.tan(half_fov), aspect]),
        ("shader_disk", [2.2, 5.2]),
    ):
        values = [number(v) for v in fields[key].split(",")]
        require(
            len(values) == 2
            and all(math.isclose(v, ref, rel_tol=1e-6) for v, ref in zip(values, pair)),
            "FRAME_" + key,
        )
    require(
        number(fields["rs_m"]) > 0
        and int(fields["msvc"]) > 0
        and all(fields[k] for k in ("gl_vendor", "gl_renderer", "gl_version", "glsl_version")),
        "FRAME_GL",
    )
    renderer = fields["gl_renderer"].lower()
    require(
        not any(
            tag in renderer
            for tag in (
                "llvmpipe",
                "softpipe",
                "swiftshader",
                "gdi generic",
                "basic render driver",
                "software rasterizer",
                "fixture",
                "mock",
            )
        ),
        "FRAME_SOFTWARE_GPU",
    )
    elevation = controls["camera_elevation"] if development else math.pi / 2
    radius = controls["camera_radius"] if development else 6.34194e10
    require(
        number(fields["azimuth"]) == (af_config.fp32(controls["camera_azimuth"]) if development else 0)
        and math.isclose(number(fields["elevation"]), elevation, rel_tol=1e-7)
        and math.isclose(number(fields["radius"]), radius, rel_tol=1e-7),
        "FRAME_DEFAULT_CAMERA",
    )
    bodies = [[number(v) for v in fields[f"object.{i}"].split(",")] for i in range(3)]
    require(
        all(len(body) == 10 and body[1] > 0 and body[5] > 0 for body in bodies)
        and [body[0] for body in bodies] == [0, 0, 1],
        "FRAME_OBJECTS",
    )
    return fields


def workload(row, controls=None):
    """Check work and termination counts for one rendered frame.

    Parameters
    ----------
    row : dict
        Integer counters for P rays and M candidate spheres. The
        per-ray step and RHS means are added in place.
    controls : dict or None, optional
        Development settings, or None for fixed-step B2 captures.

    Raises
    ------
    ValueError
        If the counts violate the grid, solver or budget bounds.

    Notes
    -----
    A complete fixed step costs six RHS evaluations; an accepted
    adaptive trial costs seven. Rejections and failures can stop
    partway through the stages, so the recorded RHS count matters.
    """
    p, m, accepted, rejected, rhs, tests, errors, budget = [row[k] for k in WORK]
    require(p == row["compute_width"] * row["compute_height"] and m == 2, "FRAME_RAYS")
    step_limit = controls["maxSteps"] if controls else b2.SPEC["maxSteps"]
    full_rays = math.prod(controls["compute"]) if controls else 30000
    require(
        p == full_rays
        or (controls and controls["lodEnabled"] and p == math.prod(controls["lod_compute"])),
        "FRAME_RAYS",
    )
    require(
        all(row[k] >= 0 for k in WORK)
        and errors + budget <= p
        and accepted <= p * step_limit
        and m * accepted <= tests <= m * (accepted + p),
        "FRAME_WORK",
    )
    if controls:
        require(
            sum(row[k] for k in STOPS) == p
            and all(row[k] >= 0 for k in STOPS)
            and row["stop_end"] == row["stop_error_too_large"] == 0,
            "FRAME_STOPS",
        )
        require(
            controls["earlyTerminationEnabled"]
            or row["stop_disk"] == row["stop_object"] == 0,
            "FRAME_EARLY_STOP",
        )
        require(
            row["stop_budget"] + row["stop_attempt_budget"] == budget
            and sum(row[k] for k in STOPS[:4]) == p - errors - budget,
            "FRAME_STOP_COUNTS",
        )
    if controls and controls["adaptiveEnabled"]:
        attempts = accepted + rejected
        require(
            accepted >= row["stop_budget"] * controls["maxSteps"]
            and row["stop_attempt_budget"] * controls["maxAttempts"]
            <= attempts
            <= p * controls["maxAttempts"]
            and 7 * accepted + max(0, rejected - errors) <= rhs <= 7 * attempts,
            "FRAME_ADAPTIVE_WORK",
        )
    else:
        require(
            rejected == 0
            and budget * step_limit <= accepted
            and 6 * accepted <= rhs <= 6 * (accepted + errors),
            "FRAME_WORK",
        )
        if controls:
            require(not any(row[k] for k in STOPS[10:]), "FRAME_FIXED_STOP")
    row.update(steps_per_ray=accepted / p, rhs_per_ray=rhs / p)


def check_distribution(bins, rows, controls):
    """Reconcile scored histograms with ray and work totals."""
    limits = {"accepted": controls["maxSteps"], "rhs": 7 * controls["maxAttempts"]}
    histograms = {"accepted": {}, "rhs": {}}
    for row in bins:
        require(
            list(row) == ["counter", "value", "rays"]
            and row["counter"] in histograms,
            "FRAME_DISTRIBUTION",
        )
        name, value, rays = row["counter"], int(row["value"]), int(row["rays"])
        histogram = histograms[name]
        require(
            value not in histogram
            and 0 <= value <= limits[name]
            and rays > 0,
            "FRAME_HISTOGRAM_BIN",
        )
        histogram[value] = rays
    scored = rows[WARMUP:]
    for name, counts in histograms.items():
        require(
            sum(counts.values()) == sum(r["P"] for r in scored)
            and sum(value * n for value, n in counts.items()) == sum(r[name] for r in scored),
            "FRAME_HISTOGRAM_TOTAL " + name,
        )


def validate(rows, mode, scene, fields, controls=None):
    """Validate all frames and return the number of pose changes.

    Parse CSV fields in place, including the warm-up prefix. Compare
    each pose with the preceding rendered pose (startup for frame 0),
    not the input event count. Only moving frames with LOD enabled
    use the coarse grid.
    """
    require(len(rows) == (controls["frames"] if controls else FRAMES), "FRAME_COUNT")
    previous = tuple(number(fields[k]) for k in ("azimuth", "elevation", "radius"))
    moves = changed = 0
    columns = COMMON + COLUMNS[mode]
    if controls and mode == "workload":
        columns += STOPS
    for i, row in enumerate(rows):
        require(list(row) == columns, "FRAME_COLUMNS")
        for key in row:
            if key in ("azimuth", "elevation", "radius"):
                row[key] = number(row[key])
            else:
                row[key] = int(row[key])
                require(0 <= row[key] < 2**63, f"FRAME_VALUE {i} {key}")
        require(row["frame"] == i and row["warmup"] == int(i < WARMUP), f"FRAME_ORDER {i}")
        pose = (row["azimuth"], row["elevation"], row["radius"])
        moved = pose != previous
        coarse = controls and controls["lodEnabled"] and moved
        window = controls["window"] if controls else [800, 600]
        grid = controls["compute"] if controls else [200, 150]
        if coarse:
            grid = controls["lod_compute"]
        require(
            [row[k] for k in COMMON[2:8]] == [*window, *window, *grid]
            and not row["gravity"]
            and not row["event_flags"],
            f"FRAME_WINDOW {i}",
        )
        require(
            row["elevation"] == number(fields["elevation"])
            and row["radius"] == number(fields["radius"])
            and row["horizontal_moves"] >= moves,
            f"FRAME_CAMERA {i}",
        )
        if scene == "path":
            require(
                controls
                and pose == af_config.path_pose(i)
                and row["horizontal_moves"] == 0,
                f"FRAME_PATH {i}",
            )
        elif scene == "static" or i <= WARMUP:
            require(not moved and row["horizontal_moves"] == 0, f"FRAME_MOTION {i}")
        elif moved:
            require(row["horizontal_moves"] > moves, f"FRAME_DRAG {i}")
        changed += int(moved)
        previous, moves = pose, row["horizontal_moves"]
        if mode == "workload":
            workload(row, controls)
        if mode == "profile":
            require(row["rebuilt"] in (0, 1), "FRAME_REBUILD")
        if controls:
            row.update(
                moving=int(moved),
                lod_level="coarse" if coarse else "full",
                groups_x=(grid[0] + 15) // 16,
                groups_y=(grid[1] + 15) // 16,
            )
    require(
        changed == int(fields["changed_frames"])
        and (scene != "camera" or changed > 0),
        "FRAME_MOTION",
    )
    return changed


def attach_gpu(rows, queries):
    """Attach GPU intervals by issue frame, not delayed read frame.

    An unavailable query has a reason but no duration. Omitting it
    from its own stage's mean must not discard the other stages.
    """
    for query in queries:
        i = int(query["frame"])
        key = "gpu_" + query["stage"] + "_ns"
        value = None
        if query["available"] == "1":
            value = int(query["elapsed_ns"])
        rows[i][key] = value
        rows[i][key + "_reason"] = query["reason"]


def pair_conditions(meta, fields, rows):
    """Identify comparable runs independently of the A–F label.

    Keep the executable, shader, machine, camera samples and fixed
    controls in the key. Exclude the three experimental switches
    but retain the validated UBO prefix (h, limits and trace mode).
    """
    switches = {"configuration", "flags", "solver", *b2.FLAGS}
    controls = {k: v for k, v in meta["settings"].items() if k not in switches}
    exclude = {"capture_id", "af_configuration", "flags", *b2.FLAGS}
    startup_fields = {k: v for k, v in fields.items() if k not in exclude}
    startup_fields["shader_camera"] = fields["shader_camera"].split(",")[:5]
    poses = [(r["azimuth"], r["elevation"], r["radius"]) for r in rows]
    identity = {
        k: meta[k]
        for k in (
            "schema",
            "variant",
            "target",
            "build_id",
            "gpu_scope",
            "runtime_hash",
            "checkout_sha",
            "machine",
            "shader_sha256",
            "scene",
            "camera_path",
            "mode",
        )
    }
    driver = meta["driver_override"]
    return seal([identity, controls, startup_fields, poses, driver and driver["vrr"]])


def summarize(rows, meta, fields, floor, changed):
    """Summarize one capture after the protocol warm-up.

    Parameters
    ----------
    rows : list of dict
        Validated frames, including warm-up and any GPU intervals.
    meta : dict
        Capture identity, settings, mode and driver evidence.
    fields : dict
        Startup and swap checks from the renderer.
    floor : int or None
        CPU clock floor in ns, or None if unresolved.
    changed : int
        Number of pose changes across the entire capture.

    Returns
    -------
    run : dict
        Summary with grouping keys, eligibility and exclusion reasons.
    metrics : list of dict
        Values, units and sample counts for the selected mode.

    Notes
    -----
    Timing covers the CPU render loop through swap and event polling,
    not display latency. Both mean and P99 must exceed the clock
    floor. Only timing can qualify for aggregation; profile and
    workload runs are diagnostic regardless of their sample counts.
    """
    mode = meta["mode"]
    scored = rows[WARMUP:]
    driver = meta["driver_override"]
    verified = bool(driver) and all(
        fields[k] == "0"
        for k in ("swap_requested", "swap_error", "swap_first", "swap_last", "glfw_error")
    )
    reasons = [] if verified else ["VSYNC_UNVERIFIED"]
    if not driver:
        reasons.append("Thiếu bằng chứng driver")
    development = meta["schema"] == af_config.FRAME_SCHEMA
    if development:
        if meta["scene"] == "camera":
            reasons.append("MANUAL_CAMERA_PATH")
        machine = meta["machine"]
        if machine.get("ac") not in ("Online", "Offline") or not machine.get("power_plan"):
            reasons.append("POWER_UNVERIFIED")
        shared = pair_conditions(meta, fields, rows)
        conditions = seal([shared, meta["settings"]["configuration"]])
    else:
        # Preserve the v2 grouping key for snapshot archives.
        conditions = seal(
            [
                meta["schema"],
                meta["target"],
                meta["gpu_scope"],
                meta["build_id"],
                meta["runtime_hash"],
                meta["checkout_sha"],
                meta["machine"],
                meta["variant"],
                meta["settings"],
                meta["shader_sha256"],
                meta["scene"],
                mode,
                driver and driver["vrr"],
                {
                    k: v
                    for k, v in fields.items()
                    if k not in ("capture_id", "changed_frames", "counter_bits")
                },
            ]
        )
    run = dict(
        session_id=meta["session_id"],
        capture_id=meta["capture_id"],
        variant=meta["variant"],
        schema=meta["schema"],
        target=meta["target"],
        gpu_scope=meta["gpu_scope"],
        mode=mode,
        scene=meta["scene"],
        samples=len(scored),
        changed_frames=changed,
        conditions=conditions,
        machine=meta["machine"]["machine_id"],
        gpu=fields["gl_renderer"],
        build_id=meta["build_id"],
        vrr=driver["vrr"] if driver else None,
        vsync_verified=verified,
        floor_ns=floor,
        **meta["settings"],
    )
    if development:
        run.update(
            pair_conditions=shared,
            camera_path=meta["camera_path"],
            executable=meta["executable"],
            driver=machine["driver"],
            power_source=machine.get("ac"),
            power_plan=machine.get("power_plan"),
            coarse_frames=sum(r["lod_level"] == "coarse" for r in scored),
        )
    metrics = []
    if mode == "timing":
        values = [r["frame_ns"] for r in scored]
        stats = timing.frame_stats(values)
        if (
            floor is None
            or stats["fps"] is None
            or min(stats["frame_ms"], stats["p99_ms"]) * 1e6 <= floor
        ):
            reasons.append("CLOCK_RESOLUTION")
        for key, unit in METRICS.items():
            metrics.append(
                dict(metric=key, value=stats[key], unit=unit, samples=len(values), reason="")
            )
    else:
        # CPU scopes include whole functions; GPU timestamps bracket
        # individual GL commands. The intervals are not additive.
        names = [*CPU, *GPU, "rebuilt"] if mode == "profile" else [
            *WORK,
            "steps_per_ray",
            "rhs_per_ray",
        ]
        if development and mode == "workload":
            names.extend(STOPS)
        for key in names:
            values = [r[key] for r in scored if r[key] is not None]
            note = ""
            if len(values) < len(scored):
                note = ", ".join(sorted({r[key + "_reason"] for r in scored if r[key] is None}))
            value = mean(values) if values else None
            unit = "ns/khung" if key.endswith("_ns") else "trung bình/khung"
            if key in CPU and (floor is None or value <= floor):
                note = "CLOCK_RESOLUTION"
            if key == "rebuilt":
                value, unit = sum(values), "lần/lượt"
            if key.endswith("_per_ray"):
                # Averaging frame ratios would give each ray on a
                # 7,500-ray grid four times the full-grid weight.
                counter = "accepted" if key == "steps_per_ray" else "rhs"
                value = sum(r[counter] for r in scored) / sum(r["P"] for r in scored)
                unit = "bước/tia" if key == "steps_per_ray" else "RHS/tia"
            metrics.append(
                dict(metric=key, value=value, unit=unit, samples=len(values), reason=note)
            )
            if key in GPU:
                run[key + "_samples"] = len(values)
                run[key + "_reason"] = note
    for metric in metrics:
        metric.update(target=run["target"], build_id=run["build_id"], gpu_scope=run["gpu_scope"])
        if development:
            metric.update(
                configuration=run["configuration"],
                flags=run["flags"],
                solver=run["solver"],
                session_id=run["session_id"],
                capture_id=run["capture_id"],
            )
    run.update({m["metric"]: m["value"] for m in metrics})
    run["units"] = ", ".join(m["metric"] + " (" + m["unit"] + ")" for m in metrics)
    run.update(
        eligible=mode == "timing" and not reasons,
        reason=" · ".join(reasons),
        status="HỢP LỆ" if mode == "timing" and not reasons else "CHỈ CHẨN ĐOÁN",
    )
    return run, metrics


def evaluate(config, track, data, out, batch):
    """Validate a manual session and export its rows and summary."""
    manifest = data["manifest"]
    meta = provenance.manual_frame(config, track, manifest, batch)
    require(
        manifest.get("requested_variant", meta["variant"]) == meta["variant"],
        "FRAME_CLI_VARIANT",
    )
    check_source(meta)
    folder = config.parent
    fields = startup(folder, meta)
    actions = read_csv(folder / "events.csv")
    rows = read_csv(folder / "frames.csv")
    controls = meta["settings"] if meta["schema"] == af_config.FRAME_SCHEMA else None
    check_events(actions, meta["utc"], controls["frames"] if controls else FRAMES)
    changed = validate(rows, meta["mode"], meta["scene"], fields, controls)
    if controls and meta["mode"] == "workload":
        distribution = read_csv(folder / "distribution.csv")
        check_distribution(distribution, rows, controls)
        write_csv(out / "distribution.csv", distribution)
    evidence = provenance.frame_adapter().evidence
    calibration = evidence.calibration(folder)
    if meta["mode"] == "profile":
        attach_gpu(rows, evidence.query_intervals(folder, fields, frames=len(rows)))
    run, metrics = summarize(rows, meta, fields, calibration["floor_ns"], changed)
    if controls:
        run.update(f8_utc_ms=int(actions[1]["utc_ms"]), f9_utc_ms=int(actions[3]["utc_ms"]))
    run.update(
        analysis_id=manifest["analysis_id"],
        raw_manifest=manifest["experiment"]["raw_manifest"],
        report="dashboard.html",
    )
    data.update(frame_runs=[run], frame_metrics=metrics)
    manifest.update(startup=fields, calibration=calibration)
    if run["reason"]:
        data["issues"].append(run["reason"])
    # Retain run identity even when rows travel without the manifest.
    for row in rows:
        row.update(
            variant=meta["variant"],
            target=meta["target"],
            build_id=meta["build_id"],
            gpu_scope=meta["gpu_scope"],
        )
        if controls:
            row.update(
                flags=controls["flags"],
                camera_path=meta["camera_path"],
                lod_policy=controls["lod_policy"],
                parameter_version=controls["parameter_version"],
                maxAttempts=controls["maxAttempts"],
                session_id=meta["session_id"],
                capture_id=meta["capture_id"],
            )
        for key in (
            "configuration", "solver", *b2.FLAGS, "h", "atol", "rtol", "h_min", "h_max", "maxSteps"
        ):
            row[key] = meta["settings"][key]
    write_csv(out / "frames.csv", rows)
    write_csv(out / "summary.csv", [run])
    write_csv(out / "metrics.csv", metrics)
    entry = {
        k: manifest[k]
        for k in (
            "command",
            "variant",
            "session_id",
            "analysis_id",
            "checkout_sha",
            "index_sha256",
        )
    }
    write_json(out / "batch_entry.json", entry)
    return True


def groups(runs):
    """Group eligible timings by conditions and configuration.

    Parameters
    ----------
    runs : iterable of dict
        Revalidated manual capture summaries with unique capture IDs.

    Returns
    -------
    list of dict
        One row per metric and group. Median and range are withheld
        below MIN_RUNS. Each run contributes one value, including
        its own P99 rather than frames pooled across runs.
    """
    by_condition = defaultdict(list)
    seen = set()
    for run in runs:
        require(run["capture_id"] not in seen, "DUPLICATE_CAPTURE")
        seen.add(run["capture_id"])
        require(run["mode"] in COLUMNS, "FRAME_GROUP_SOURCE")
        if run["schema"] == af_config.FRAME_SCHEMA:
            controls = af_config.settings(run["configuration"])
            require(
                run["variant"] == af_config.VARIANT
                and run["target"] == af_config.TARGET
                and all(run.get(k) == controls[k] for k in ("solver", "flags", *b2.FLAGS))
                and run.get("camera_path") == CAMERA_PATHS[run["scene"]],
                "FRAME_GROUP_SOURCE",
            )
        else:
            require(
                run["schema"] == FRAME_SCHEMA
                and run["variant"] == "B2"
                and run["target"] == B2_TARGET,
                "FRAME_GROUP_SOURCE",
            )
        require(
            run["gpu_scope"] == (GPU_SCOPE if run["mode"] == "profile" else "none"),
            "FRAME_GPU_SCOPE",
        )
        if run["mode"] == "timing" and run["eligible"]:
            by_condition[(run["conditions"], run["configuration"])].append(run)
    result = []
    for (key, label), group in by_condition.items():
        ready = len(group) >= MIN_RUNS
        for metric, unit in METRICS.items():
            values = [r[metric] for r in group]
            result.append(
                dict(
                    conditions=key,
                    scene=group[0]["scene"],
                    variant=group[0]["variant"],
                    target=group[0]["target"],
                    build_id=group[0]["build_id"],
                    gpu_scope=group[0]["gpu_scope"],
                    configuration=label,
                    flags=group[0].get("flags", "000"),
                    solver=group[0]["solver"],
                    metric=metric,
                    unit=unit,
                    runs=len(values),
                    status="ĐỦ LƯỢT" if ready else "CHƯA ĐỦ LƯỢT",
                    median=median(values) if ready else None,
                    minimum=min(values) if ready else None,
                    maximum=max(values) if ready else None,
                )
            )
    return result
