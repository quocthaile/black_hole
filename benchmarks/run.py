"""Prepare and execute a b1-v1 measurement session. Run from the repository root.
python benchmarks/run.py prepare --session benchmarks/results/first --with-profile
Use validate, timing or profile with the same --session. Outputs are append-only
process folders, a plan, the validation gate and a manifest index.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time

from common.session import (B1, HERE, P, SCENES, digest, inventory, read_json, require, session_path,
                    write_json)
from core.targets import B2_TARGET
from common import evidence
from b0_b1 import validation


def now():
    return datetime.now(timezone.utc).isoformat()


def launch(session, plan, item, index, gate=None):
    """Spawn one process. Preserve logs even on pre-main failure or interruption."""
    folder = evidence.directory(session, item)
    folder.mkdir()
    manifest = evidence.metadata(session, plan, item)
    exe = Path(manifest["binary"]["exe"])
    scene = item["scene"]
    args = [str(exe), "--input", str(session/f"inputs/{scene}.bin"), "--out", str(folder),
            "--scene", scene, "--run-id", item["run_id"]]
    if item["role"] == "profile":
        args.extend(["--gpu", item["gpu_queries"]])
    manifest.update(start_utc=now(), argv=args, pid=None, status="INCOMPLETE", exit_code=None,
                    reasons=[], validation_id=gate["validation_id"] if gate else None)
    path = folder/"manifest.json"
    write_json(path, manifest)
    print(manifest["start_utc"], item["run_id"], flush=True)
    try:
        require(evidence.machine() == plan["machine"], "MACHINE_CHANGED")
        require(evidence.target_files(Path(plan["build"]), item["target"]) == manifest["binary"],
                "BINARY_CHANGED")
        require(digest(session/f"inputs/{scene}.bin") == manifest["input_sha256"], "INPUT_HASH")
        with (folder/"stdout.log").open("wb") as stdout, (folder/"stderr.log").open("wb") as stderr:
            with subprocess.Popen(args, cwd=exe.parent, stdout=stdout, stderr=stderr) as proc:
                manifest["pid"] = proc.pid
                write_json(path, manifest)
                try:
                    manifest["exit_code"] = proc.wait()
                except KeyboardInterrupt:
                    proc.terminate()
                    raise
        require(manifest["exit_code"] == 0, "PROCESS_EXIT")
        fields, cal, _ = evidence.inspect_run(session, plan, item, folder, create=True)
        manifest.update(startup=fields, calibration=cal, gl_status=fields["gl_status"],
                        vsync_status=fields["vsync_status"], lookup_startup=int(fields["lookup_startup"]))
        if gate:
            require(evidence.context(fields) == gate["context"], "GL_CONFIG_MISMATCH")
        manifest["status"] = "OK"
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        manifest["reasons"].append(str(exc))
    finally:
        manifest.update(end_utc=now(), artifacts=inventory(folder, ["manifest.json"]))
        write_json(path, manifest)
        index["manifests"][item["run_id"]] = digest(path)
        write_json(session/"index.json", index)
    if manifest["reasons"]:
        print(item["run_id"], manifest["reasons"], file=sys.stderr)
    return manifest


def validate(session, plan, index):
    gate_path = session/"validation_gate.json"
    require(not gate_path.exists() and not index["manifests"], "Use a new session")
    try:
        for item in plan["schedule"]:
            if item["mode"] == "validation":
                if index["manifests"]:
                    time.sleep(B1["pause_seconds"])
                launch(session, plan, item, index)
        gate, _, _ = validation.evaluate(session, plan, index, create=True)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        write_json(gate_path, dict(equivalent=False, timing_allowed=False, reasons=[str(exc)]))
        raise
    write_json(gate_path, gate)
    index["gate_sha256"] = digest(gate_path)
    write_json(session/"index.json", index)
    print("Equivalent 19 + 3", gate["controls"], gate["context"]["gl_status"])
    require(gate["timing_allowed"], "VSYNC_UNVERIFIED: timing locked, validation data retained")


def checked_gate(session, plan, index):
    path = session/"validation_gate.json"
    require(path.exists() and "gate_sha256" in index, "Missing or incomplete validation")
    require(digest(path) == index["gate_sha256"], "GATE_HASH")
    gate, results, details = validation.evaluate(session, plan, index)
    require(gate == read_json(path), "GATE_MISMATCH")
    return gate, results, details


def capture(session, plan, index, mode, gpu, scene_filter=None):
    gate, _, _ = checked_gate(session, plan, index)
    if mode == "timing":
        require(gate["timing_allowed"], "VSYNC_UNVERIFIED")
    else:
        require(plan["with_profile"], "Prepare with --with-profile")
    jobs = [item for item in plan["schedule"] if item["mode"] == mode]
    if scene_filter:
        require(mode == "profile", "--scene is only available for profile")
        jobs = [item for item in jobs if item["scene"] == scene_filter]
    if mode == "profile" and gpu != "if-supported":
        jobs = [item for item in jobs if item["gpu_queries"] == gpu]
    require(not any(j["run_id"] in index["manifests"] for j in jobs), "Already attempted")
    failed = []

    def run_one(item):
        time.sleep(B1["pause_seconds"])
        manifest = launch(session, plan, item, index, gate)
        if manifest["status"] != "OK":
            failed.append(item["run_id"])
            for reason in manifest["reasons"]:
                require(reason in ("WINDOW_EVENT", "PROCESS_EXIT", "FRAME_COUNT"), reason)
        return manifest["status"] == "OK"

    if mode == "profile":
        for item in jobs:
            run_one(item)
    else:
        main = [j for j in jobs if j["role"] == "main"]
        interrupted = {scene: [] for scene in SCENES}
        for i in range(0, len(main), 2):
            pair = main[i:i+2]
            valid = [run_one(item) for item in pair]
            if not all(valid):
                interrupted[pair[0]["scene"]].append(pair)
        # Replace both members, only for an acquisition failure. Never retry
        # a clock below resolution or a slow but complete pair.
        for scene, broken in interrupted.items():
            complete = B1["pairs"] - len(broken)
            for pair in broken:
                if complete >= P["min_pairs"]:
                    break
                retry = evidence.replacement(pair)
                index.setdefault("replacements", []).append(retry)
                write_json(session/"index.json", index)
                valid = [run_one(item) for item in retry]
                if all(valid):
                    complete += 1
        for item in jobs:
            if item["role"] == "overhead":
                run_one(item)
    require(not failed, "Interrupted runs: "+str(failed))


def trace_cli(argv):
    """Do not silently accept replay, scene or profiling switches on a numerical trace."""
    from b2 import capture as b2_capture
    from b2.build import safe_path

    capture = argv[0] == "b2"
    action = f"Launch {B2_TARGET}.exe --trace (Release)" if capture else "Verify a B2 trace offline"
    parser = argparse.ArgumentParser(prog="run.py "+argv[0], description=action, allow_abbrev=False)
    parser.add_argument("--session", required=True, type=Path, help="benchmarks/results/<session-id>")
    parser.add_argument("--configuration", choices=["Release"], default="Release")
    if capture:
        parser.add_argument("--build", type=Path, default=Path("build/msvc-vs2026"))
    else:
        parser.add_argument("--analysis-id", required=True, help="New offline analysis ID")
    args = parser.parse_args(argv[1:])
    session = session_path(safe_path(args.session))
    if capture:
        return b2_capture.capture(session, safe_path(args.build))
    return b2_capture.analyze(session, args.analysis_id)


def main():
    # Separate parsers keep the manual and numerical modes out of the B1 scheduler.
    if len(sys.argv) > 1:
        if sys.argv[1] == "precision-timing":
            from b2.precision import timing
            return timing.cli(sys.argv[2:])
        if sys.argv[1] == "precision-check":
            from b2.precision import capture as precision_capture
            return precision_capture.cli(sys.argv[2:])
        if sys.argv[1] in ("af", "af-analyze"):
            from development import capture as af_capture
            return af_capture.cli(sys.argv[1:])
        if sys.argv[1] in ("frame-prepare", "frame-analyze"):
            from common.frame import capture as frame_capture
            return frame_capture.cli(sys.argv[1:])
        if sys.argv[1] in ("b2", "b2-analyze"):
            return trace_cli(sys.argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "B2 precision preflight: precision-check --session PATH (no formal timing). "
        "Paired MX230 kernel measurements: precision-timing --help. "
        "Development: af --config A..F --mode trace|images --session PATH --build PATH; "
        "af-analyze --session PATH --analysis-id ID [--against PATH]. "
        "For manual A-F use frame-prepare --variant development --config A..F, including --scene path. "
        "Manual B2/A: frame-prepare --session PATH --build PATH --variant B2 "
        "--mode timing|profile|workload --scene static|camera [--driver JSON]. "
        "After manual F8/F9: frame-analyze --session PATH --analysis-id ID. "
        "Neither command starts the renderer. Numerical B2: b2 --session PATH --build PATH "
        f"launches {B2_TARGET}.exe --trace. Offline: b2-analyze --session PATH --analysis-id ID."))
    parser.add_argument("command", choices=("prepare", "validate", "timing", "profile",
                                            "initial", "initial-analyze", "euler", "euler-analyze"))
    parser.add_argument("--analysis-id", help="New offline analysis ID")
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release",
                        help="B0 probes. Debug captures are diagnostic only.")
    parser.add_argument("--session", required=True, type=session_path)
    parser.add_argument("--build", type=Path, default=Path("build/msvc-vs2026"))
    parser.add_argument("--protocol", type=Path, default=HERE/"b0_b1/protocol.json")
    parser.add_argument("--with-profile", action="store_true")
    parser.add_argument("--driver", type=Path, help="Driver settings JSON with screenshot/export")
    parser.add_argument("--gpu", choices=("off", "on", "if-supported"), default="if-supported")
    parser.add_argument("--scene", choices=SCENES, help="Optional single profile scene")
    args = parser.parse_args()
    session = args.session
    require(args.protocol.resolve() == HERE/"b0_b1/protocol.json", "Use the checked-in B1 protocol")
    if args.command in ("initial", "initial-analyze", "euler", "euler-analyze"):
        from b0 import capture as initial_capture
        kind = args.command.split("-")[0]
        if args.command == kind:
            initial_capture.capture(session, args.build.resolve(), args.configuration, kind)
            return
        require(args.analysis_id, "Missing --analysis-id")
        return initial_capture.analyze(session, args.analysis_id, kind)
    if args.command == "prepare":
        evidence.prepare(session, args.build.resolve(), args.with_profile, args.driver)
        print(session/"plan.json")
        return
    plan = evidence.load_plan(session, live=True)
    index = read_json(session/"index.json")
    if args.command == "validate":
        validate(session, plan, index)
    else:
        capture(session, plan, index, args.command, args.gpu, args.scene)


if __name__ == "__main__":
    # Redirected Windows streams may default to a legacy code page. A Vietnamese
    # diagnostic must not turn a successful offline analysis into exit code 2.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as exc:
        print("BLOCKED", exc, file=sys.stderr)
        sys.exit(2)
