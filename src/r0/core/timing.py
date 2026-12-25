"""Tổng hợp thời gian đã thu từ renderer. Một tệp tương ứng một cảnh."""
from collections import defaultdict
from math import ceil
import re
from statistics import fmean, median

from .files import require, number

COLUMNS = ("pair_id run_id variant scene config input_sha256 shader_sha256 frame mode trace "
           "cpu_grid_ns frame_ms gpu_ms grid_rebuilt").split()
TARGETS = {"B0": "BlackHole3D_baseline", "B1": "BlackHole3D_cpu_hotpath"}


def validate_manifest(m, protocol):
    require(m["protocol"] == protocol["version"], "Sai phiên bản giao thức")
    for key in ("scene", "os", "cpu", "gpu", "driver", "build", "replay", "clock", "frame_scope"):
        require(isinstance(m[key], str) and m[key].strip() not in {"", "TODO", "?"}, f"Thiếu {key}")
    require(m["vsync"] is False and m["compute"] == [200, 150], "Kiểm tra VSync và miền compute")
    require(number(m["grid_floor_ns"]) > 0, "Thiếu mức nhiễu đồng hồ CPU")
    for key in ("input_sha256", "shader_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", m[key]) and m[key] != "0"*64, f"Sai {key}")
    for var, target in TARGETS.items():
        info = m[var]
        require(info["target"] == target and re.fullmatch("[0-9a-f]{40}", info["commit"])
                and info["commit"] != "0"*40, f"Sai target hoặc SHA của {var}")
        require(info["config"].strip() not in ("", "TODO"), f"Thiếu cấu hình {var}")
    require(m["B0"]["config"] != m["B1"]["config"], "Mã config phải phân biệt hai bản")


def optional_mean(rows, key, floor):
    try:
        values = [number(r[key]) for r in rows]
    except ValueError:
        return None
    if min(values) < 0 or (key == "gpu_ms" and min(values) == 0):
        return None
    result = fmean(values)
    return result if result > floor else None


def run_stats(rows, m, protocol):
    n = protocol["frames"]
    first = rows[0]
    var = first["variant"]
    require(var in TARGETS, "Sai phiên bản")
    require([r["frame"] for r in rows] == [str(i) for i in range(n)],
            "Thiếu, trùng hoặc sai thứ tự khung")
    require(first["run_id"].strip() and first["pair_id"].strip(), "Thiếu mã lượt hoặc cặp")
    expected = dict(variant=var, config=m[var]["config"], scene=m["scene"], mode="timing", trace="0",
                    input_sha256=m["input_sha256"], shader_sha256=m["shader_sha256"],
                    run_id=first["run_id"], pair_id=first["pair_id"])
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
    return dict(scene=m["scene"], pair_id=first["pair_id"], run_id=first["run_id"],
                variant=var, used=len(kept), first_frame_ms=number(first["frame_ms"]),
                rebuild_pct=100*rebuilt.count("1")/len(kept), frame_ms=avg,
                p99_ms=sorted(frames)[ceil(.99*len(kept))-1], fps=1000/avg,
                grid_ms=None if grid is None else grid/1e6, gpu_ms=gpu)


def analyze(rows, m, protocol, validated):
    """Giữ chẩn đoán khi thiếu số đo. Chỉ báo tỷ số cho nhóm đủ điều kiện."""
    validate_manifest(m, protocol)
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
    require(order == [(pid, var) for pid, group in pairs.items() for var in group], "Cặp bị xen giữa")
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
        comparisons.append(dict(scene=m["scene"], metric=field, pairs=len(values),
                                median=median(values) if values else None,
                                minimum=min(values, default=None), maximum=max(values, default=None)))
    return dict(runs=runs, comparisons=comparisons, ratios=ratios, issues=issues,
                passed=eligible and comparisons[0]["pairs"] > 0)
