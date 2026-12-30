"""Analyze paired B0/B1 replay timings for a single scene."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from math import ceil
import re
from statistics import fmean, median

from .files import require, number

COLUMNS = (
    "pair_id run_id variant scene config input_sha256 shader_sha256 frame mode trace "
    "cpu_grid_ns frame_ms gpu_ms grid_rebuilt"
).split()
TARGETS = {"B0": "BlackHole3D_baseline", "B1": "BlackHole3D_cpu_hotpath"}


def validate_manifest(m, protocol):
    require(m["protocol"] == protocol["version"], "Sai phiên bản giao thức")
    for key in ("scene", "os", "cpu", "gpu", "driver", "build", "replay", "clock", "frame_scope"):
        require(
            isinstance(m[key], str)
            and m[key].strip() not in {"", "TODO", "?"},
            f"Thiếu {key}",
        )
    require(m["compute"] == [200, 150], "Sai miền compute")
    if "collector" in m or "csv_sha256" in m or "runs" in m:
        validate_collector(m)
    else:
        require(m["vsync"] is False, "Kiểm tra VSync")
        require(number(m["grid_floor_ns"]) > 0, "Thiếu mức nhiễu đồng hồ CPU")
    for key in ("input_sha256", "shader_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", m[key]) and m[key] != "0" * 64, f"Sai {key}")
    for var, target in TARGETS.items():
        info = m[var]
        require(
            info["target"] == target
            and re.fullmatch("[0-9a-f]{40}", info["commit"])
            and info["commit"] != "0" * 40,
            f"Sai target hoặc SHA của {var}",
        )
        require(info["config"].strip() not in ("", "TODO"), f"Thiếu cấu hình {var}")
    require(m["B0"]["config"] != m["B1"]["config"], "Mã config phải phân biệt hai bản")


def optional_mean(rows, key, floor):
    """Return a usable legacy mean or None, never a partial mean."""
    try:
        values = [number(r[key]) for r in rows]
    except ValueError:
        return None
    if min(values) < 0 or (key == "gpu_ms" and min(values) == 0):
        return None
    result = fmean(values)
    return result if result > floor else None


def run_stats(rows, m, protocol):
    """Score one legacy run in milliseconds after warm-up."""
    n = protocol["frames"]
    first = rows[0]
    var = first["variant"]
    require(var in TARGETS, "Sai phiên bản")
    require(
        [r["frame"] for r in rows] == [str(i) for i in range(n)],
        "Thiếu, trùng hoặc sai thứ tự khung",
    )
    require(first["run_id"].strip() and first["pair_id"].strip(), "Thiếu mã lượt hoặc cặp")
    expected = dict(
        variant=var,
        config=m[var]["config"],
        scene=m["scene"],
        mode="timing",
        trace="0",
        input_sha256=m["input_sha256"],
        shader_sha256=m["shader_sha256"],
        run_id=first["run_id"],
        pair_id=first["pair_id"],
    )
    for key, value in expected.items():
        require(all(r[key] == value for r in rows), f"{var} sai {key}")
    kept = rows[protocol["warmup"]:]
    frames = [number(r["frame_ms"]) for r in kept]
    require(min(frames) > 0, "frame_ms phải dương")
    avg = fmean(frames)
    grid = optional_mean(kept, "cpu_grid_ns", number(m["grid_floor_ns"]))
    gpu = optional_mean(kept, "gpu_ms", 0)
    rebuilt = [r["grid_rebuilt"] for r in kept]
    require(set(rebuilt) <= {"0", "1"}, "grid_rebuilt chỉ nhận 0 hoặc 1")
    return dict(
        scene=m["scene"],
        pair_id=first["pair_id"],
        run_id=first["run_id"],
        variant=var,
        used=len(kept),
        first_frame_ms=number(first["frame_ms"]),
        rebuild_pct=100 * rebuilt.count("1") / len(kept),
        frame_ms=avg,
        p99_ms=sorted(frames)[ceil(.99 * len(kept)) - 1],
        fps=1000 / avg,
        grid_ms=None if grid is None else grid / 1e6,
        gpu_ms=gpu,
    )


def analyze(rows, m, protocol, validated):
    """Compare B0 and B1 within the same replay pairs.

    The collector path checks the locked schedule and each run's
    clock floor. In the legacy fixture path, one incomplete metric
    suppresses its ratios across the scene, not the other metrics.
    """
    validate_manifest(m, protocol)
    if "collector" in m:
        return paired_analysis(rows, m, protocol, validated)
    groups, seen, order = defaultdict(list), set(), []
    for row in rows:
        key = (row["pair_id"], row["variant"])
        if not order or order[-1] != key:
            require(key not in groups, "Các lượt bị trộn, cần ghi trọn từng lượt")
            order.append(key)
        groups[key].append(row)
    pairs, runs, issues = defaultdict(dict), [], []
    for key in order:
        pid, var = key
        batch = groups[key]
        run_id = batch[0]["run_id"]
        require(run_id not in seen, f"Trùng run_id {run_id}")
        seen.add(run_id)
        stats = run_stats(batch, m, protocol)
        pairs[pid][var] = stats
        runs.append(stats)
    blocks = [list(v) for v in pairs.values()]
    require(all(set(v) == set(TARGETS) for v in blocks), "Thiếu một phía trong cặp")
    require(
        order == [(pid, var) for pid, group in pairs.items() for var in group],
        "Cặp bị xen giữa",
    )
    require(all(a != b for a, b in zip(blocks, blocks[1:])), "Chưa đảo thứ tự AB/BA")
    if not validated:
        issues.append("Đầu ra hoặc bộ đếm B0/B1 chưa đạt, khóa tỷ số")
    if len(pairs) < protocol["min_pairs"]:
        issues.append("Chưa đủ số cặp độc lập")
    eligible = not issues
    comparisons, ratios = [], []
    for field in ("grid_ms", "frame_ms", "gpu_ms"):
        complete = all(run[field] is not None for run in runs)
        if not complete:
            issues.append(f"{field} thiếu, sai hoặc dưới ngưỡng đo, bỏ tỷ số này")
        values = []
        if eligible and complete:
            for pid, pair in pairs.items():
                speed = pair["B0"][field] / pair["B1"][field]
                values.append(speed)
                ratios.append(dict(pair_id=pid, metric=field, speedup=speed))
        comparisons.append(
            dict(
                scene=m["scene"],
                metric=field,
                pairs=len(values),
                median=median(values) if values else None,
                minimum=min(values, default=None),
                maximum=max(values, default=None),
            )
        )
    return dict(
        runs=runs,
        comparisons=comparisons,
        ratios=ratios,
        issues=issues,
        passed=eligible and comparisons[0]["pairs"] > 0,
    )


def validate_collector(m):
    """Check collector identity and separate grid and frame gates."""
    require(
        m["collector"] == "b1-v1"
        and m["session_id"]
        and m["validation_id"],
        "Thiếu danh tính collector",
    )
    require(
        m["raw_session"] == "benchmarks/results/" + m["session_id"]
        and re.fullmatch("[0-9a-f]{40}", m["checkout_sha"]),
        "Thiếu nguồn phiên",
    )
    require(m["B0"]["commit"] == m["B1"]["commit"], "Khác mốc khóa snapshot")
    require(isinstance(m["csv_sha256"], dict) and isinstance(m["changes"], list), "Thiếu metadata")
    require(m["vsync_status"] in ("VERIFIED", "VSYNC_UNVERIFIED"), "Thiếu VSync")
    require(m["vsync"] is (False if m["vsync_status"] == "VERIFIED" else None), "VSync")
    require(m["gl_status"] in ("OK", "UBO_UNDERSIZED"), "GL status")
    require(
        m["frame_valid"] is (m["gl_status"] == "OK" and m["vsync"] is False),
        "Sai hiệu lực toàn khung",
    )
    require(m["grid_valid"] is (m["vsync"] is False), "Sai hiệu lực CPU grid")
    require(isinstance(m["runs"], list) and bool(m["runs"]) == ("frames" in m), "Thiếu lịch đo")
    for k in ("config_sha256", "validation_id"):
        require(re.fullmatch("[0-9a-f]{64}", m[k]), f"Sai {k}")
    for var in TARGETS:
        require(re.fullmatch("[0-9a-f]{64}", m[var]["generated_sha256"]), "Sai hash mã sinh")
        for mode in ("validation", "timing"):
            binary = m[var]["binaries"][mode]
            require(
                binary["target"] == var + "_" + mode
                and binary["mode"] == mode
                and re.fullmatch("[0-9a-f]{64}", binary["exe_sha256"]),
                "Sai binary",
            )


def frame_stats(values):
    """Compute mean frame time, throughput and P99 for one run.

    Parameters
    ----------
    values : sequence of int
        Scored frame durations in nanoseconds, including zeros.

    Returns
    -------
    dict
        Mean and nearest-rank P99 in ms, plus frames per second.
        Throughput is undefined (None) when the total is zero.

    Raises
    ------
    ValueError
        If the sequence is empty or a duration is negative.

    Notes
    -----
    Sum integer nanoseconds before conversion. FPS is the number of
    frames divided by elapsed seconds, not a mean of frame rates.
    P99 is the 297th sorted duration for 300 scored frames.
    """
    total = sum(values)
    n = len(values)
    require(n and min(values) >= 0, "INVALID_TIMESTAMP")
    return dict(
        frame_ms=total / (n * 1_000_000),
        fps=1_000_000_000 * n / total if total else None,
        p99_ms=sorted(values)[ceil(.99 * n) - 1] / 1_000_000,
    )


def clock_floor(before, after):
    """Estimate the CPU clock floor from two calibration batches.

    Parameters
    ----------
    before, after : iterable of int
        Clock increments in nanoseconds on either side of the run.

    Returns
    -------
    dict
        Per-batch nearest-rank statistics and the largest of both
        positive minima and both P99s. The floor is None if either
        batch has no positive increment.

    Raises
    ------
    ValueError
        If either batch is empty or contains a negative increment.

    Notes
    -----
    The floor gates publication; it is never subtracted from samples.
    """
    calibration = {}
    for label, values in (("before", before), ("after", after)):
        ordered = sorted(values)
        n = len(ordered)
        require(n and ordered[0] >= 0, "INVALID_CLOCK")
        positive = next((v for v in ordered if v > 0), None)
        calibration[label] = dict(
            min_positive=positive,
            zero_fraction=ordered.count(0) / n,
            p50=ordered[ceil(n * .5) - 1],
            p99=ordered[ceil(n * .99) - 1],
        )
    floor = None
    if all(part["min_positive"] for part in calibration.values()):
        floor = max(max(part["min_positive"], part["p99"]) for part in calibration.values())
    return dict(floor_ns=floor, batches=calibration)


def parse_ns(ms):
    """Convert decimal milliseconds to whole nanoseconds exactly."""
    try:
        value = Decimal(ms) * 1_000_000
        require(
            value.is_finite()
            and 0 <= value < 2**63
            and value == int(value),
            "INVALID_TIMESTAMP",
        )
        return int(value)
    except InvalidOperation as exc:
        raise ValueError("INVALID_TIMESTAMP") from exc


def measured_run(rows, meta, m, protocol):
    """Validate a primary collector run and score its steady frames.

    Parameters
    ----------
    rows : list of dict
        Ordered frame records with grid time in ns and frame time
        in decimal ms, including the warm-up prefix.
    meta : dict
        Scheduled run identity, validity flags and clock floor.
    m : dict
        Session manifest with replay changes and binary identities.
    protocol : dict
        Required frame count and warm-up length.

    Returns
    -------
    dict
        Durations, rebuild statistics and separate grid and frame
        eligibility. The first frame is retained as a diagnostic.

    Notes
    -----
    Check every record before dropping warm-up. Keep slow frames and
    sub-floor samples in the means. A zero frame duration invalidates
    frame timing, but need not invalidate the grid measurement.
    """
    var = meta["variant"]
    require(
        var in TARGETS
        and meta["target"] == var + "_timing"
        and meta["snapshot_target"] == TARGETS[var],
        "Sai danh tính lượt đo",
    )
    require(
        meta["session_id"] == m["session_id"]
        and meta["scene"] == m["scene"]
        and meta["validation_id"] == m["validation_id"]
        and meta["config_sha256"] == m["config_sha256"],
        "Khác phiên, cảnh hoặc cấu hình",
    )
    require(
        meta["role"] == "main"
        and meta["instrumentation"] == "primary"
        and meta["mode"] == "timing"
        and meta["trace"] == 0
        and meta["gpu_queries"] == "off"
        and "gpu_scope" not in meta,
        "Lượt ngoài timing chính",
    )
    require(meta["exe_sha256"] == m[var]["binaries"]["timing"]["exe_sha256"], "Sai binary timing")
    floor = meta["floor_ns"]
    require(floor is None or type(floor) is int and floor > 0, "Sai sàn đồng hồ")
    require(isinstance(meta["reasons"], list), "Thiếu lý do")
    for scope in ("grid", "frame"):
        require(type(meta[scope + "_valid"]) is bool, "Thiếu hiệu lực lượt")
        if not meta[scope + "_valid"]:
            require(meta["reasons"], "Thiếu lý do loại")
    n = protocol["frames"]
    start = protocol["warmup"]
    require(
        len(rows) == n
        and len(m["changes"]) == n
        and set(m["changes"]) <= {0, 1},
        "FRAME_COUNT",
    )
    expected = dict(
        variant=var,
        run_id=meta["run_id"],
        pair_id=meta["pair_id"],
        mode="timing",
        trace="0",
        scene=m["scene"],
        config=m[var]["config"],
        gpu_ms="",
        shader_sha256=m["shader_sha256"],
        input_sha256=m["input_sha256"],
    )
    frames, grids, flags = [], [], []
    for i, row in enumerate(rows):
        require(row["frame"] == str(i), "FRAME_ORDER")
        for key, value in expected.items():
            require(row[key] == value, f"{meta['run_id']} sai {key}")
        require(re.fullmatch("[0-9]+", row["cpu_grid_ns"]), "INVALID_TIMESTAMP")
        grid = int(row["cpu_grid_ns"])
        frame = parse_ns(row["frame_ms"])
        require(grid <= frame, "GRID_GT_FRAME")
        rebuild = int(var == "B0" or i == 0 or m["changes"][i])
        require(row["grid_rebuilt"] == str(rebuild), "REBUILD_MISMATCH")
        frames.append(frame)
        grids.append(grid)
        flags.append(rebuild)

    result = dict(meta, grid0_ns=grids[0], frame0_ns=frames[0], n_raw=n, used=n - start)
    frames, grids, flags = frames[start:], grids[start:], flags[start:]
    used = len(grids)
    result.update(frame_stats(frames))
    result.update(
        grid_ms=sum(grids) / (used * 1e6),
        gpu_ms=None,
        rebuild_pct=100 * sum(flags) / used,
        input_changes=sum(m["changes"][start:]),
        rebuilds=sum(flags),
        p=sum(flags) / used,
        q=sum(m["changes"][start:]) / used,
        grid_zero_fraction=grids.count(0) / used,
        below_fraction=None if floor is None else sum(x <= floor for x in grids) / used,
    )
    for flag, label in [(0, "reuse_ms"), (1, "rebuild_ms")]:
        subset = [x for x, rebuilt in zip(grids, flags) if rebuilt == flag]
        result[label] = sum(subset) / (len(subset) * 1e6) if subset else None

    for scope, values in (("grid", grids), ("frame", frames)):
        reasons = []
        if not meta[scope + "_valid"]:
            reasons.extend(meta["reasons"])
        if not m[scope + "_valid"]:
            reasons.append("VSYNC_UNVERIFIED" if m["vsync"] is None else m["gl_status"])
        if floor is None:
            reasons.append("CLOCK_UNRESOLVED")
        elif sum(values) <= used * floor:
            reasons.append("BELOW_RESOLUTION")
        result[scope + "_valid"] = not reasons
        result[scope + "_reason"] = " | ".join(dict.fromkeys(reasons))
    if floor is None or min(frames) == 0 or sum(frames) <= used * floor:
        result["fps"] = result["p99_ms"] = None
        if min(frames) == 0:
            result["frame_valid"] = False
            result["frame_reason"] = "ZERO_FRAME"
    return result


def summary(values, publish):
    if not publish or not values:
        return dict(median=None, minimum=None, maximum=None)
    return dict(median=median(values), minimum=min(values), maximum=max(values))


def paired_analysis(rows, m, protocol, validated):
    """Score scheduled B0/B1 pairs independently for grid and frame.

    Parameters
    ----------
    rows : list of dict
        Consecutive runs in acquisition order.
    m : dict
        Collector manifest with the locked run schedule.
    protocol : dict
        Frame counts, warm-up length and minimum eligible pairs.
    validated : bool
        Whether both replay outputs and counters passed.

    Returns
    -------
    dict
        Run and pair diagnostics, published ratios and summaries.

    Notes
    -----
    Round parity determines AB or BA order, including retries. Each
    ratio divides the B0 mean duration by its paired B1 mean. Report
    the median and range of ratios only for scopes with enough valid
    pairs, never the ratio of two pooled means.
    """
    plan = m["runs"]
    n = protocol["frames"]
    require(len(plan) % 2 == 0 and len(rows) == n * len(plan), "Thiếu cặp hoặc khung")
    seen = set()
    runs, pairs, issues = [], [], []
    for index, meta in enumerate(plan):
        rid = meta["run_id"]
        require(rid and rid not in seen and meta["order"] == index % 2, "RUN_ORDER")
        seen.add(rid)
        runs.append(measured_run(rows[index * n : (index + 1) * n], meta, m, protocol))

    ids = set()
    last_round = 0
    for index in range(0, len(runs), 2):
        first, second = runs[index : index + 2]
        pid = first["pair_id"]
        require(pid and pid == second["pair_id"] and pid not in ids, "PAIR_ID")
        ids.add(pid)
        replaced = first["replaces_pair_id"]
        require(second["replaces_pair_id"] == replaced, "REPLACEMENT_ID")
        if replaced is None:
            require(first["round"] > last_round, "ROUND_ORDER")
            last_round = first["round"]
        else:
            require(pid == replaced + "-retry" and replaced not in ids, "REPLACEMENT_ID")
        direction = first["direction"]
        expected = "AB" if first["round"] % 2 == 1 else "BA"
        require(
            direction == second["direction"] == expected
            and first["round"] == second["round"],
            "PAIR_ORDER",
        )
        a, b = (first, second) if direction == "AB" else (second, first)
        require(a["variant"] == "B0" and b["variant"] == "B1", "PAIR_ORDER")
        pair = dict(
            pair_id=pid,
            scene=m["scene"],
            order=direction,
            run_b0=a["run_id"],
            run_b1=b["run_id"],
            validation_id=m["validation_id"],
            config_sha256=m["config_sha256"],
        )
        for scope in ("grid", "frame"):
            reasons = [r[scope + "_reason"] for r in (a, b) if not r[scope + "_valid"]]
            if not validated:
                reasons.append("VALIDATION_FAILED")
            reason = " | ".join(dict.fromkeys(reasons))
            pair[scope + "_reason"] = reason
            pair[scope + "_valid"] = not reasons
            if reasons:
                issues.append(f"{pid} {scope} {reason}")
            field = scope + "_ms"
            pair["S_" + scope] = None if reasons else a[field] / b[field]
            pair["delta_" + field] = None if reasons else a[field] - b[field]
        pair["delta_fps"] = b["fps"] - a["fps"] if pair["frame_valid"] else None
        pair["delta_p99_ms"] = a["p99_ms"] - b["p99_ms"] if pair["frame_valid"] else None
        pairs.append(pair)

    comparisons, ratios, metrics = [], [], []
    for scope in ("grid", "frame"):
        eligible = [p for p in pairs if p[scope + "_valid"]]
        publish = len(eligible) >= protocol["min_pairs"]
        field = "S_" + scope
        if not publish:
            issues.append(f"{scope} INSUFFICIENT_PAIRS ({len(eligible)})")
        stats = summary([p[field] for p in eligible], publish)
        comparisons.append(
            dict(scene=m["scene"], metric=scope + "_ms", pairs=len(eligible), **stats)
        )
        keys = [field, "delta_" + scope + "_ms"]
        if scope == "frame":
            keys.extend(["delta_fps", "delta_p99_ms"])
        for key in keys:
            metrics.append(
                dict(
                    scene=m["scene"],
                    metric=key,
                    pairs=len(eligible),
                    status="OK" if publish else "INSUFFICIENT_PAIRS",
                    **summary([p[key] for p in eligible], publish),
                )
            )
        # Both variants use the same eligible pairs. Each P99 comes
        # from one run, not a pool of frames from multiple runs.
        eligible_ids = {p["pair_id"] for p in eligible}
        for var in TARGETS:
            group = [r for r in runs if r["variant"] == var and r["pair_id"] in eligible_ids]
            fields = ["grid_ms"] if scope == "grid" else ["frame_ms", "fps", "p99_ms"]
            for key in fields:
                metrics.append(
                    dict(
                        scene=m["scene"],
                        metric=var + "_" + key,
                        pairs=len(eligible),
                        status="OK" if publish else "INSUFFICIENT_PAIRS",
                        **summary([r[key] for r in group], publish),
                    )
                )
        for pair in eligible:
            if publish:
                ratios.append(
                    dict(pair_id=pair["pair_id"], metric=scope + "_ms", speedup=pair[field])
                )
            else:
                pair[field] = None
    return dict(
        runs=runs,
        pairs=pairs,
        ratios=ratios,
        comparisons=comparisons,
        metrics=metrics,
        issues=issues,
        passed=bool(ratios),
    )
