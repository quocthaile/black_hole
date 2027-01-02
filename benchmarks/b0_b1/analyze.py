"""Revalidate b1-v1 raw, write one blackhole-evaluation input per scene, invoke the real CLI.
python benchmarks/b0_b1/analyze.py --session benchmarks/results/first --analysis-id review
Outputs new src/blackhole-evaluation/{inputs,results}/<session>/<analysis>/<scene> and derived/<analysis>.
"""
import argparse
from datetime import datetime
from pathlib import Path
from statistics import median
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.session import (B1, HERE, P, ROOT, EVALUATION, SCENES, SOURCES, digest, identity,
                    inventory, read_csv, read_json, require, safe_id, session_path,
                    timing, write_csv, write_json)
from core.files import local
from core.targets import GPU_STAGES
from common import evidence
from run import checked_gate
from b0_b1.validation import ordered, write_template


def experiment(plan, gate, scene, inputs):
    machine = plan["machine"]
    shared = gate["context"]
    verified = shared["vsync_status"] == "VERIFIED"
    m = dict(protocol=P["version"], collector=B1["schema_version"], session_id=plan["session_id"],
             scene=scene, os="Windows "+machine["windows_build"], cpu=str(machine["cpu"]),
             driver=str(machine["driver"]), gpu=shared["gl_renderer"], build=plan["preset"],
             clock="steady_clock/ns", frame_scope="glClearColor through glfwPollEvents, including swap",
             compute=[200, 150], replay="B1V1/"+scene, checkout_sha=plan["checkout_sha"],
             input_sha256=plan["inputs"][scene+".bin"]["sha256"], shader_sha256=shared["shader_sha256"],
             vsync=False if verified else None, vsync_status=shared["vsync_status"],
             gl_status=shared["gl_status"], grid_valid=gate["timing_allowed"], frame_valid=gate["frame_valid"],
             validation_id=gate["validation_id"], raw_session="benchmarks/results/"+plan["session_id"],
             changes=[int(s["changed"]) for s in inputs], runs=[], csv_sha256={})
    m["config_sha256"] = identity([gate["plan_sha256"], shared, scene, m["frame_scope"], P,
                                   "timing", "primary", 0])
    for var, target in timing.TARGETS.items():
        info = dict(target=target, commit=plan["snapshot_sha"], config=gate["configs"][var],
                    generated_sha256=plan["sources"][var]["generated_sha256"], binaries={})
        for mode in ("validation", "timing"):
            name = var+"_"+mode
            info["binaries"][mode] = dict(target=name, mode=mode,
                                          exe_sha256=plan["binaries"][name]["exe_sha256"])
        m[var] = info
    return m


def convert_run(m, item, rows, calibration):
    """Convert integer ns to an exact six-place ms decimal, including zeros."""
    var = item["variant"]
    reasons = []
    if not m["grid_valid"]:
        reasons.append(m["vsync_status"])
    if m["gl_status"] != "OK":
        reasons.append(m["gl_status"])
    meta = dict(item, session_id=m["session_id"], validation_id=m["validation_id"],
                config_sha256=m["config_sha256"], exe_sha256=m[var]["binaries"]["timing"]["exe_sha256"],
                replaces_pair_id=item.get("replaces_pair_id"), floor_ns=calibration["floor_ns"],
                reasons=reasons, grid_valid=m["grid_valid"], frame_valid=m["frame_valid"])
    m["runs"].append(meta)
    converted = []
    for row in rows:
        whole, fraction = divmod(int(row["frame_ns"]), 1_000_000)
        converted.append(dict(pair_id=item["pair_id"], run_id=item["run_id"], variant=var,
                              scene=m["scene"], config=m[var]["config"], input_sha256=m["input_sha256"],
                              shader_sha256=m["shader_sha256"], frame=row["frame"], mode="timing", trace=0,
                              cpu_grid_ns=int(row["grid_ns"]), frame_ms=f"{whole}.{fraction:06d}",
                              gpu_ms="", grid_rebuilt=row["rebuilt"]))
    return converted


def invoke(relative, m, validation, frames, log, report_relative=None, *, test_only=False):
    folder = local(Path("inputs")/relative)
    out = local(Path("results")/(report_relative or relative))
    folder.mkdir(parents=True)
    tables = dict(validation)
    if frames:
        tables["frames"] = frames
    for key, rows in tables.items():
        path = write_template(folder, key, rows)
        m[key] = path.name
        m["csv_sha256"][key] = digest(path)
    write_json(folder/"experiment.json", m)
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), "benchmark", "--experiment",
            (folder/"experiment.json").relative_to(EVALUATION).as_posix(), "--out", out.relative_to(EVALUATION).as_posix()]
    if test_only:
        args.append("--test-only")
    proc = subprocess.run(args, cwd=ROOT, capture_output=True)
    (log/"stdout.log").write_bytes(proc.stdout)
    (log/"stderr.log").write_bytes(proc.stderr)
    write_json(log/"cli.json", dict(argv=args, exit_code=proc.returncode, report=str(out)))
    require(proc.returncode in (0, 1), f"blackhole-evaluation INVALID {log}")
    data = read_json(out/"dashboard.json")
    require(data["grid"]["passed"], "blackhole-evaluation validation failed")
    return data, proc.returncode


def checked_rows(session, plan, gate, index, item):
    folder = evidence.directory(session, item)
    manifest = evidence.verify_manifest(session, plan, item, index)
    require(manifest["validation_id"] == gate["validation_id"], "VALIDATION_ID")
    require(manifest["status"] == "OK", str(manifest["reasons"]))
    fields, cal, rows = evidence.inspect_run(session, plan, item, folder)
    require(evidence.context(fields) == gate["context"], "GL_CONFIG_MISMATCH")
    require(cal == manifest["calibration"] and fields == manifest["startup"], "CALIBRATION_OR_STARTUP")
    return rows, cal


def check_schedule(session, plan, index):
    """Walk actual launch order. Do not sort samples, pairs or manifests."""
    jobs = plan["schedule"]
    main = [j for j in jobs if j["role"] == "main"]
    retry = []
    seen = set()
    for pair in index.get("replacements", []):
        pid = pair[0]["replaces_pair_id"]
        originals = [j for j in main if j["pair_id"] == pid]
        require(pid not in seen and len(originals) == 2 and pair == evidence.replacement(originals),
                "INVALID_REPLACEMENT")
        failed = [read_json(evidence.directory(session, j)/"manifest.json") for j in originals]
        require(any(m["status"] != "OK" for m in failed), "RETRY_COMPLETE_PAIR")
        seen.add(pid)
        retry.extend(pair)
    jobs = main + retry + [j for j in jobs if j["role"] == "overhead"]
    attempted = index["manifests"]
    active = [j for j in jobs if j["run_id"] in attempted]
    timing_ids = {j["run_id"] for j in jobs}
    require([j["run_id"] for j in active] == [rid for rid in attempted if rid in timing_ids], "PLAN_ORDER")
    allowed = {j["run_id"] for j in plan["schedule"]+retry}
    require(set(attempted) <= allowed, "UNPLANNED_RUN")
    previous = None
    for item in active:
        m = read_json(evidence.directory(session, item)/"manifest.json")
        start = datetime.fromisoformat(m["start_utc"])
        end = datetime.fromisoformat(m["end_utc"])
        require(end >= start and (previous is None or (start-previous).total_seconds() >= B1["pause_seconds"]),
                "PROCESS_ORDER")
        previous = end
    return jobs if active else []


def overhead(pair, batches):
    stats = {}
    for item, (rows, cal) in zip(pair, batches):
        values = [int(row["frame_ns"]) for row in rows[P["warmup"]:]]
        stat = timing.frame_stats(values)
        require(cal["floor_ns"] and stat["frame_ms"]*1e6 > cal["floor_ns"], "OVERHEAD_CLOCK")
        stats[item["instrumentation"]] = stat
    return dict(pair_id=pair[0]["pair_id"], variant=pair[0]["variant"], scene=pair[0]["scene"],
                delta_frame_ms=stats["primary"]["frame_ms"]-stats["frame_only"]["frame_ms"],
                delta_p99_ms=stats["primary"]["p99_ms"]-stats["frame_only"]["p99_ms"])


def sensitive(controls, pairs):
    deltas = [p["delta_frame_ms"] for p in pairs if p["frame_valid"]]
    if len(deltas) < P["min_pairs"] or len(controls) != 4:
        return None
    for var in SOURCES:
        values = [r["delta_frame_ms"] for r in controls if r["variant"] == var]
        if abs(median(values)) >= abs(median(deltas)):
            return True
    return False


def profile_rows(session, plan, gate, index, item):
    rows, _ = checked_rows(session, plan, gate, index, item)
    folder = evidence.directory(session, item)
    states = read_json(session/f"inputs/{item['scene']}.json")
    queries = evidence.gpu_rows(folder, item, states)
    require(queries == read_csv(folder/"gpu.csv"), "GPU_RAW_MISMATCH")
    result = dict(scene=item["scene"], run_id=item["run_id"], variant=item["variant"],
                  target=item["target"], build_id=plan["sources"][item["variant"]]["build_id"],
                  gpu_queries=item["gpu_queries"], gpu_scope=item["gpu_scope"])
    for field in rows[0]:
        if field.endswith("_ns") and field != "frame_ns":
            values = [int(r[field]) for r in rows[P["warmup"]:] if r[field]]
            result[field] = sum(values)/len(values) if values else None
    for stage in GPU_STAGES:
        samples = [q for q in queries if q["stage"] == stage and int(q["frame"]) >= P["warmup"]]
        values = [int(q["elapsed_ns"]) for q in samples if q["available"] == "1"]
        result[stage+"_samples"] = len(values)
        result["gpu_"+stage+"_ns"] = sum(values)/len(values) if values else None
        result[stage+"_reason"] = ", ".join(sorted({q["reason"] for q in samples if q["reason"]}))
    return result


def interrupted_profile(session, plan, index, item):
    """Retain availability counts for interrupted profiles without publishing times."""
    m = evidence.verify_manifest(session, plan, item, index)
    if m["reasons"] != ["WINDOW_EVENT"] or m["exit_code"] != 0:
        return None
    folder = evidence.directory(session, item)
    states = read_json(session/f"inputs/{item['scene']}.json")
    queries = evidence.gpu_rows(folder, item, states)
    samples = read_csv(folder/"samples.csv")
    first = next(row for row in samples if row["event_flags"] != "0")
    counts = {}
    for stage in GPU_STAGES:
        counts[stage] = sum(q["available"] == "1" for q in queries
                            if q["stage"] == stage and int(q["frame"]) >= P["warmup"])
    return dict(frame=int(first["frame"]), event_flags=int(first["event_flags"]),
                available=counts, evidence_path=str(folder))


def rejected_pair(pair, reason, m):
    """Keep both IDs in the table even when neither member can be imported."""
    ids = {item["variant"]: item["run_id"] for item in pair}
    return dict(pair_id=pair[0]["pair_id"], scene=m["scene"], order=pair[0]["direction"],
                run_b0=ids["B0"], run_b1=ids["B1"], validation_id=m["validation_id"],
                config_sha256=m["config_sha256"], grid_valid=False, frame_valid=False,
                grid_reason=reason, frame_reason=reason, S_grid=None, S_frame=None,
                delta_grid_ms=None, delta_frame_ms=None, delta_fps=None, delta_p99_ms=None)


def scene_inputs(session, plan, index, gate, jobs, scene, issues, rejected):
    """Reconstruct the experiment and exact timing rows from archived process files."""
    states = read_json(session/f"inputs/{scene}.json")
    m = experiment(plan, gate, scene, states)
    scene_jobs = [j for j in jobs if j["scene"] == scene]
    frames, controls = [], []
    for i in range(0, len(scene_jobs), 2):
        pair = scene_jobs[i:i+2]
        try:
            batches = [checked_rows(session, plan, gate, index, j) for j in pair]
            if pair[0]["role"] == "main":
                for item, (rows, cal) in zip(pair, batches):
                    frames.extend(convert_run(m, item, rows, cal))
            else:
                controls.append(overhead(pair, batches))
        except (OSError, ValueError, KeyError) as exc:
            if pair[0]["role"] == "main":
                rejected.append(rejected_pair(pair, str(exc), m))
            issues.append(dict(scene=scene, scope=pair[0]["role"], pair_id=pair[0]["pair_id"],
                               code=str(exc), evidence_path=str(evidence.directory(session, pair[0]))))
    return m, frames, controls


def verified_session(session):
    plan = evidence.load_plan(session)
    index = read_json(session/"index.json", strict=True)
    gate, cases, details = checked_gate(session, plan, index)
    require(gate["equivalent"] is True, "VALIDATION_FAILED")
    jobs = check_schedule(session, plan, index)
    require(not jobs or gate["timing_allowed"], "VSYNC_UNVERIFIED")
    # Even excluded, interrupted or profile runs must match their indexed bytes.
    for item in [*jobs, *(j for j in plan["schedule"] if j["role"] == "profile")]:
        if item["run_id"] in index["manifests"]:
            evidence.verify_manifest(session, plan, item, index)
    return plan, index, gate, cases, details, jobs


def analyze(session, out, issues):
    if "gate_sha256" not in read_json(session/"index.json", strict=True):
        gate_file = session/"validation_gate.json"
        reasons = read_json(gate_file)["reasons"] if gate_file.exists() else ["MISSING validation_gate.json"]
        raise ValueError("VALIDATION_FAILED "+str(reasons))
    plan, index, gate, cases, details, jobs = verified_session(session)
    write_json(out/"cases.json", details)
    validation = []
    for detail in details:
        suite, frame = detail["suite"], detail["frame"]
        row = cases[suite][frame]
        validation.append(dict(row, validation_id=gate["validation_id"], frame=frame,
                               matrix_diff=detail["diffs"]["sent.bin"]["count"],
                               uniform_diff=detail["diffs"]["uniform.bin"]["count"],
                               artifacts=detail["artifacts"]))
    write_csv(out/"validation.csv", validation)
    tables = {"runs": [], "comparisons": [], "scenes": [], "overhead": [], "profile": []}
    summary = dict(session_id=session.name, analysis_id=out.name, validation_id=gate["validation_id"],
                   snapshot_sha=plan["snapshot_sha"], checkout_sha=plan["checkout_sha"],
                   machine=plan["machine"], context=gate["context"], controls=gate["controls"],
                   raw_session=str(session), reports={}, instrumentation_sensitive={},
                   index_sha256=digest(session/"index.json"), argv=sys.argv)
    for item in plan["schedule"]:
        if item["role"] == "profile" and item["run_id"] in index["manifests"]:
            try:
                tables["profile"].append(profile_rows(session, plan, gate, index, item))
            except (OSError, ValueError, KeyError) as exc:
                issue = dict(run_id=item["run_id"], code=str(exc), scope="profile")
                if "WINDOW_EVENT" in str(exc):
                    issue.update(interrupted_profile(session, plan, index, item) or {})
                issues.append(issue)
    for scene in SCENES:
        m, frames, controls = scene_inputs(session, plan, index, gate, jobs, scene, issues, tables["comparisons"])
        log = out/scene
        log.mkdir()
        relative = Path(session.name)/out.name/scene
        data, status = invoke(relative, m, cases, frames, log)
        summary["reports"][scene] = dict(exit_code=status, path=str(EVALUATION/"results"/relative/"dashboard.html"))
        if "timing" in data:
            t = data["timing"]
            tables["runs"].extend(t["runs"])
            tables["comparisons"].extend(t["pairs"])
            tables["scenes"].extend(t["metrics"])
            tables["overhead"].extend(controls)
            summary["instrumentation_sensitive"][scene] = sensitive(controls, t["pairs"])
            issues.extend(dict(scene=scene, scope="blackhole-evaluation", code=issue) for issue in t["issues"])
    for name, rows in tables.items():
        write_csv(out/(name+".csv"), rows)
    # Separate observation types instead of joining per-case counters to
    # every timing sample (which would multiply both counts and timings).
    complexity = []
    for item in plan["schedule"]:
        if item["role"] != "validation":
            continue
        folder = evidence.directory(session, item)
        for raw in ordered(folder, item["scene"]):
            complexity.append(dict(raw, source=str(folder/"validation.csv"),
                                   session_id=session.name, analysis_id=out.name,
                                   validation_id=gate["validation_id"]))
    for source, rows in {"validation": validation, **tables}.items():
        for row in rows:
            complexity.append(dict(row, source=source+".csv", session_id=session.name,
                                   analysis_id=out.name, validation_id=gate["validation_id"],
                                   equivalent=gate["equivalent"], timing_allowed=gate["timing_allowed"],
                                   index_sha256=summary["index_sha256"]))
    for row in complexity:
        row.update(model_initial_vertices=676, model_initial_indices=2500,
                   model_initial_objects=3, model_initial_contributions=2028,
                   gate_frame_valid=gate["frame_valid"], gate_equivalent=gate["equivalent"],
                   gate_timing_allowed=gate["timing_allowed"], index_sha256=summary["index_sha256"])
    columns = dict.fromkeys(key for row in complexity for key in row)
    write_csv(out/"complexity_cpu.csv", [columns | row for row in complexity])
    summary["code"] = {
        path.relative_to(HERE).as_posix(): digest(path)
        for group in ("", "common", "common/frame", "b0", "b0_b1", "b2", "development")
        for path in sorted((HERE / group).glob("*.py"))
    }
    write_json(out/"analysis.json", summary)
    return all(r["exit_code"] == 0 for r in summary["reports"].values()) and not any(
        issue["scope"] != "blackhole-evaluation" for issue in issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=session_path, required=True)
    parser.add_argument("--analysis-id", type=safe_id, required=True)
    args = parser.parse_args()
    out = args.session/"derived"/args.analysis_id
    if out.exists():
        parser.error("Use a new --analysis-id")
    out.mkdir()
    issues = []
    try:
        ok = analyze(args.session, out, issues)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        issues.append(dict(scope="session", code=str(exc)))
        print("BLOCKED", exc, file=sys.stderr)
        ok = False
    write_json(out/"issues.json", issues)
    write_json(out/"files.json", inventory(out))
    print(out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
