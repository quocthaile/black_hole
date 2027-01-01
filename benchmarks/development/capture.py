"""Capture one development configuration, never a timing or manual ticket.

Inputs: verified MSVC Release build, configuration and optional B2 trace session.
Outputs: build and raw/AF under a new benchmarks/results session, or verified
copies, analysis logs and reports under a fresh analysis ID. Examples:
python benchmarks/run.py af --config F --mode images --build build/af-release --session benchmarks/results/f
python benchmarks/run.py af-analyze --session benchmarks/results/f --analysis-id check --against benchmarks/results/d
"""
import argparse
import math
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

from common.session import (B1, EVALUATION, ROOT, digest, git, identity, inventory, lf,
                    read_json, require, safe_id, session_path, write_json)
from b2.build import checked_inventory, safe_path
from development import build as af_build
from b2 import build as b2_build
from b2 import capture as b2_capture
from common import evidence
from b0_b1 import generate
from core.development import config as af_config, trace as af_trace
from core.files import RAYS, number
from core.initial_protocol import fp32

ADAPTER = Path(__file__).resolve()
SCHEMA = "blackhole-evaluation.af.v1"


def configuration(label, mode, tolerance):
    require(label in af_config.FLAGS and mode in ("trace", "images"), "AF_CONFIG")
    require(tolerance in ("default", "loose", "tight") and
            (tolerance == "default" or mode == "trace" and af_config.FLAGS[label][0] == "1"),
            "AF_TOLERANCE: only adaptive traces can override the default")
    return af_config.settings(label, tolerance)


def startup(folder, build, meta):
    """Check the actual GLSL string, compile identity and values uploaded by the host."""
    fields = evidence.startup_fields(folder)
    settings = meta["settings"]
    expected = dict(configuration="Release", target=af_config.TARGET, build_id=meta["build_id"],
                    host_sha256=digest(build/"source"/af_build.HOST), capture_id=meta["capture_id"],
                    config=meta["config"], flags=settings["flags"], solver=settings["solver"],
                    parameter_version=settings["parameter_version"], lod_policy=settings["lod_policy"])
    for key, value in expected.items():
        require(fields[key] == value, "AF_STARTUP "+key)
    require(re.fullmatch("[0-9a-f]{32}", fields["capture_id"]) and number(fields["rs_m"]) > 0
            and all(fields[key] for key in ("gl_renderer", "gl_version", "gl_vendor")), "AF_GPU")
    for key in ("adaptiveEnabled", "earlyTerminationEnabled", "lodEnabled", "h", "maxSteps",
                "captureRadius", "escapeRadius", "maxObjects", "maxAttempts", "atol", "rtol", "h_min",
                "h_max", "safety", "minFactor", "maxFactor"):
        require(number(fields[key]) == fp32(settings[key]), "AF_SETTING "+key)
    require(fields["preset"] == meta["tolerance"], "AF_SETTING preset")
    require(fields["camera_path"] == settings["path_version"], "AF_SETTING camera_path")
    for key in ("window", "compute", "lod_compute"):
        require(fields[key] == ",".join(map(str, settings[key])), "AF_SETTING " + key)
    for key in ("fov_deg", "frames", "camera_radius", "camera_azimuth", "camera_elevation"):
        require(number(fields[key]) == fp32(settings[key]), "AF_SETTING " + key)
    require(number(fields["half_h"]) == fp32(settings["h"] / 2), "AF_SETTING half_h")
    require(fields["glsl_version"], "AF_GLSL")
    for key, size in dict(Camera=144, Disk=16, Objects=528, History_stride=96).items():
        require(int(fields[key]) == size, "AF_LAYOUT "+key)
    shader = lf((build/"runtime/geodesic.comp").read_bytes())
    if meta["mode"] == "images":
        shader = shader.replace(b"\n", b"\n#define FRAME_IMAGE\n", 1)
    require((folder/"loaded.comp").read_bytes() == shader, "AF_LOADED_SHADER")
    return fields


def snapshot_reference(session, machine):
    """Pin the B2 index, never a user-supplied binary or a historical dashboard."""
    meta, path = b2_capture.verify(session)
    for key in ("machine_id", "adapter_id", "gpu", "driver", "windows_build"):
        require(meta["machine"][key] == machine[key], "AF_SNAPSHOT_MACHINE "+key)
    controls = af_config.settings("A")
    for key in ("h", "maxSteps", "escapeRadius", "captureRadius", "maxObjects"):
        require(controls[key] == number(meta["startup"][key]), "AF_SNAPSHOT_SETTING " + key)
    for key, value in (("window", [800, 600]), ("compute", [200, 150]), ("fov_deg", 60),
                       ("camera_azimuth", 0), ("camera_elevation", math.pi / 2),
                       ("camera_radius", 6.34194e10)):
        require(controls[key] == value, "AF_SNAPSHOT_SETTING " + key)
    pin = dict(session_id=session.name, capture_id=meta["capture_id"], index_sha256=digest(session/"index.json"),
               manifest_sha256=digest(path), frame_id=meta["frame_id"], binary=meta["binary"])
    return pin, meta


def inspect(folder, archive, meta):
    """Recompute the provenance independently during capture and every analysis."""
    settings = configuration(meta["config"], meta["mode"], meta["tolerance"])
    # JSON numbers 0/1 compare equal to False/True in Python. Compare canonical
    # encodings so a relabelled flag or a changed parameter type is rejected.
    require(identity(meta["settings"]) == identity(settings) and meta["schema"] == SCHEMA
            and meta["target"] == af_config.TARGET and meta["executable"] == af_build.EXE, "AF_IDENTITY")
    build_id, hashes = af_build.inspect_archive(archive, meta["runtime"])
    require(build_id == meta["build_id"] and hashes == meta["runtime_hash"], "AF_BUILD_ID")
    require(digest(archive/"source"/RAYS.relative_to(ROOT)) == digest(RAYS), "AF_RAYS")
    fields = startup(folder, archive, meta)
    if meta["mode"] == "trace":
        rays = read_json(RAYS, strict=True)
        require((folder/"cases.txt").read_bytes() == af_trace.inputs(rays, settings), "AF_CASES")
        af_trace.read_traces(folder, rays, settings)
    else:
        from core.development import images as af_images
        af_images.frames(folder, settings)
    if meta["snapshot"] is not None:
        require(meta["config"] == "A" and meta["mode"] == "trace", "AF_SNAPSHOT_SCOPE")
        session = safe_path(ROOT/"benchmarks/results"/safe_id(meta["snapshot"]["session_id"]))
        pin, baseline = snapshot_reference(session, meta["machine"])
        require(meta["snapshot"] == pin and all(fields[key] == baseline["startup"][key]
                for key in ("gl_renderer", "gl_version", "gl_vendor")), "AF_SNAPSHOT_SOURCE")
        require((folder/"development.ppm").is_file() and (folder/"snapshot.ppm").is_file(), "AF_PPM")
    return dict(startup=fields, gl_renderer=fields["gl_renderer"], gl_version=fields["gl_version"],
                shader_sha256=digest(folder/"loaded.comp"), binary=hashes[af_build.EXE],
                scene="directed" if meta["mode"] == "trace" else "path",
                flags=settings["flags"], solver=settings["solver"])


def launch(binary, args, folder, name):
    with (folder/f"{name}.stdout.log").open("wb") as out, (folder/f"{name}.stderr.log").open("wb") as err:
        proc = subprocess.run([binary, *args], cwd=binary.parent, stdout=out, stderr=err)
    require(proc.returncode == 0, f"AF_PROCESS_EXIT {proc.returncode} {folder}/{name}.stderr.log")


def capture(session, build, label, mode, tolerance, snapshot):
    settings = configuration(label, mode, tolerance)
    require(snapshot is None or (mode == "trace" and label == "A"), "AF_SNAPSHOT_SCOPE")
    runtime = build/af_build.BIN
    inspected = af_build.inspect_build(ROOT, build, runtime)
    generate.verify()
    machine = evidence.machine()
    pin = None
    if snapshot:
        pin, baseline = snapshot_reference(snapshot, machine)
        # Execute only the verified *local* snapshot. Do not run code from supplied archives.
        snapshot_runtime = build/b2_build.BIN
        current = b2_build.inspect_build(ROOT, build, snapshot_runtime)
        require(current == (baseline["frame_id"], baseline["runtime_hash"]), "AF_SNAPSHOT_BUILD")
    session.mkdir(parents=True)
    folder = session/"raw/AF"
    folder.mkdir(parents=True)
    archive = session/"build"
    af_build.archive_build(build, archive, inspected)
    if mode == "trace":
        (folder/"cases.txt").write_bytes(af_trace.inputs(read_json(RAYS, strict=True), settings))
    meta = dict(session_id=session.name, run_id="AF", source="gpu", variant=af_config.VARIANT,
                schema=SCHEMA, target=af_config.TARGET, executable=af_build.EXE, capture_id=uuid4().hex,
                config=label, settings=settings, mode=mode, tolerance=tolerance, snapshot=pin,
                checkout_sha=git("rev-parse", "HEAD").decode().strip(), snapshot_sha=B1["snapshot_sha"],
                dirty_paths=git("status", "--short", "--untracked-files=all").decode().splitlines(),
                build="MSVC-Release", machine=machine, build_id=inspected[0], runtime=str(runtime),
                runtime_hash=inspected[1], build_files=checked_inventory(archive), status="INCOMPLETE",
                utc=datetime.now(timezone.utc).isoformat())
    path = folder/"manifest.json"
    write_json(path, meta)
    binary = archive/"runtime"/af_build.EXE
    args = ["--config", label]
    if tolerance != "default":
        args.extend(["--tolerance", tolerance])
    launch(binary, [*args, "--"+mode, folder, meta["capture_id"]], folder, mode)
    if snapshot:
        launch(binary, ["--config", "A", "--snapshot", folder/"development.ppm"], folder, "development")
        launch(snapshot_runtime/b2_build.EXE, ["--snapshot", folder/"snapshot.ppm"], folder, "snapshot")
        require(b2_build.inspect_build(ROOT, build, snapshot_runtime) == current, "AF_SNAPSHOT_CHANGED")
    meta.update(inspect(folder, archive, meta))
    meta.update(exit_code=0, status="OK", artifacts=checked_inventory(folder, ["manifest.json"]))
    write_json(path, meta)
    write_json(session/"index.json", dict(manifest_sha256=digest(path)))
    print(path, meta["gl_renderer"])


def verify(session):
    path = safe_path(session/"raw/AF/manifest.json")
    index = safe_path(session/"index.json")
    require(read_json(index, strict=True) == {"manifest_sha256": digest(path)}, "AF_MANIFEST_HASH")
    meta = read_json(path, strict=True)
    require(meta["source"] == "gpu" and meta["variant"] == af_config.VARIANT and meta["run_id"] == "AF"
            and meta["session_id"] == session.name and meta["status"] == "OK"
            and meta["build"] == "MSVC-Release" and meta["exit_code"] == 0, "AF_SOURCE")
    evidence.check_identity(meta)
    require(checked_inventory(path.parent, ["manifest.json"]) == meta["artifacts"], "AF_ARTIFACT_HASH")
    require(checked_inventory(session/"build") == meta["build_files"], "AF_BUILD_HASH")
    for key, expected in inspect(path.parent, session/"build", meta).items():
        require(meta[key] == expected, "AF_MANIFEST "+key)
    return meta, path


def experiment(session, analysis, meta, path, against):
    reference = None
    if against:
        other, manifest = verify(against)
        require(other["capture_id"] != meta["capture_id"], "AF_DUPLICATE")
        for key in ("build_id", "runtime_hash", "target", "mode", "tolerance", "gl_renderer", "gl_version",
                    "shader_sha256", "checkout_sha"):
            require(other[key] == meta[key], "AF_PAIR "+key)
        for key in ("machine_id", "adapter_id", "gpu", "driver", "windows_build"):
            require(other["machine"][key] == meta["machine"][key], "AF_PAIR "+key)
        pair = other["config"] + meta["config"]
        allowed = ("AC", "BD", "CE", "DF") if meta["mode"] == "images" else ("AC", "BD")
        require(pair in allowed, "AF_PAIR_CONFIG")
        reference = dict(session_id=against.name, capture_id=other["capture_id"],
                         manifest_sha256=digest(manifest), index_sha256=digest(against/"index.json"))
    return dict(raw=meta, raw_manifest=path.relative_to(ROOT).as_posix(), manifest_sha256=digest(path),
                analysis_id=analysis, adapter_sha256=digest(ADAPTER), index_sha256=digest(session/"index.json"),
                against=reference)


def analyze(session, analysis, against):
    meta, path = verify(session)
    exp = experiment(session, analysis, meta, path, against)
    relative = Path(session.name)/safe_id(analysis)/"af"
    folder = safe_path(EVALUATION/"inputs"/relative)
    report = safe_path(EVALUATION/"results"/relative)
    log = safe_path(session/"derived"/analysis)
    require(not folder.exists() and not report.exists(), "Use a new analysis ID")
    log.mkdir(parents=True)
    folder.mkdir(parents=True)
    for name in meta["artifacts"]:
        shutil.copyfile(path.parent/name, folder/name)
    write_json(folder/"experiment.json", dict(exp, experiment_sha256=identity(exp)))
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), "af", "--variant", af_config.VARIANT,
            "--experiment", (folder/"experiment.json").relative_to(EVALUATION).as_posix(),
            "--out", report.relative_to(EVALUATION).as_posix()]
    result = subprocess.run(args, cwd=ROOT, capture_output=True)
    (log/"stdout.log").write_bytes(result.stdout)
    (log/"stderr.log").write_bytes(result.stderr)
    write_json(log/"cli.json", dict(argv=args, exit_code=result.returncode, inputs=inventory(folder),
                                    results=inventory(report) if report.is_dir() else {}))
    print(result.stdout.decode("utf-8"), end="")
    require(result.returncode in (0, 1), f"INVALID {log}")
    return result.returncode


def cli(argv):
    capture_mode = argv[0] == "af"
    parser = argparse.ArgumentParser(prog="run.py "+argv[0], description=__doc__, allow_abbrev=False)
    parser.add_argument("--session", required=True, type=Path, help="benchmarks/results/<session-id>")
    if capture_mode:
        parser.add_argument("--build", type=Path, default=Path("build/msvc-vs2026"))
        parser.add_argument("--config", required=True, choices=tuple(af_config.FLAGS))
        parser.add_argument("--mode", choices=("trace", "images"), default="trace")
        parser.add_argument("--tolerance", choices=("loose", "default", "tight"), default="default")
        parser.add_argument("--snapshot-session", type=Path, help="Verified B2 session for A regression")
    else:
        parser.add_argument("--analysis-id", required=True, help="New offline analysis ID")
        parser.add_argument("--against", type=Path, help="Explicit same-build reference session for AC, BD, CE or DF")
    args = parser.parse_args(argv[1:])
    session = session_path(safe_path(args.session))
    if capture_mode:
        baseline = session_path(safe_path(args.snapshot_session)) if args.snapshot_session else None
        return capture(session, safe_path(args.build), args.config, args.mode, args.tolerance, baseline)
    against = session_path(safe_path(args.against)) if args.against else None
    return analyze(session, args.analysis_id, against)
