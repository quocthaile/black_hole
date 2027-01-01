"""Prepare one manual plan from a Release build, or verify raw evidence after F9.

Writes a pinned plan and a one-use ticket under benchmarks/results; frame-analyze
copies verified artifacts to inputs/<session>/<analysis>/frame and invokes the CLI.
Example: python benchmarks/run.py frame-prepare --variant development --config F
--build build/af-release --scene path --mode workload --session benchmarks/results/f01
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from common.session import (B1, EVALUATION, ROOT, STAGES, P, digest, git, hash_bytes, identity,
                    inventory, lf, read_json, require, safe_id, session_path, write_json)
from development import build as af_build
from b2 import build as b2_build
from b2.build import RUNTIME, checked_inventory, safe_path
from b2 import check_snapshot as check_b2
from core import b2
from core.development import config as af_config
from core.targets import B2_SOURCE, B2_TARGET, FRAME_SCHEMA as SCHEMA, GPU_SCOPE
from common import evidence
from common.frame import seal as frame_seal
from b0_b1 import generate

ADAPTER = Path(__file__).resolve()
MODES = ("timing", "profile", "workload")
SCENES = ("static", "camera")
CAMERA_PATHS = {"static": "static", "camera": "manual", "path": af_config.SPEC["path_version"]}


def settings():
    """The reserved controller parameters are not used by fixed-step DP5."""
    controls = {k: b2.SPEC[k] for k in (*b2.FLAGS, "h", "maxSteps", "captureRadius",
                                        "escapeRadius", "maxObjects", "configuration")}
    require(controls["configuration"] == "A" and all(controls[k] is False for k in b2.FLAGS)
            and [controls[k] for k in ("h", "maxSteps", "captureRadius", "escapeRadius", "maxObjects")]
            == [1/32, 8192, 1.0625, 40, 16] and (P["warmup"], P["frames"]) == (60, 360), "FRAME_B2_A")
    return dict(controls, solver="DP5", atol=None, rtol=None, h_min=None, h_max=None,
                window=[800, 600], compute=[200, 150], fov_deg=60, gravity=False)


def ticket(plan, plan_hash):
    """Fixed order consumed by Archive::open. The pin lives outside editable raw."""
    schema = plan.get("schema", SCHEMA)
    values = [schema, plan["session_id"], plan_hash, plan["capture_id"], plan["mode"], plan["scene"]]
    runtime_files = RUNTIME
    if schema == af_config.FRAME_SCHEMA:
        runtime_files = af_build.RUNTIME
        values.extend([plan["settings"]["configuration"], plan["settings"]["flags"], plan["camera_path"]])
    values.extend([plan["variant"], plan["target"], plan["gpu_scope"], plan["build_id"],
                   plan["machine"]["machine_id"], plan["runtime"],
                   *(plan["runtime_hash"][k] for k in runtime_files), plan["key_sha256"]])
    require(all(v and "\n" not in v and "\r" not in v for v in values), "FRAME_TICKET")
    return ("\n".join(values)+"\n").encode("utf-8")


def pin(session):
    return safe_path(session.parent/".frame-locks"/session.name)


def prepare(session, build, mode, scene, driver, variant="B2", configuration=None):
    """Select the target before looking at files; never infer a variant from an EXE name."""
    generate.verify()
    require(mode in MODES and scene in CAMERA_PATHS, "FRAME_OPTIONS")
    if variant == af_config.VARIANT:
        require(configuration in af_config.FLAGS, "Use --config A..F with --variant development")
        controls = af_config.settings(configuration)
        source, schema, target = af_build, af_config.FRAME_SCHEMA, af_config.TARGET
    else:
        require(variant == "B2" and configuration is None and scene in SCENES, "FRAME_B2_OPTIONS")
        controls = settings()
        source, schema, target = b2_build, SCHEMA, B2_TARGET
    require(not safe_path(session).exists() and not pin(session).exists(), "Use a new session ID")
    runtime = build/source.BIN
    build_id, runtime_hash = source.inspect_build(ROOT, build, runtime)
    machine = evidence.machine()
    if driver:
        driver = safe_path(driver)
        settings_file = read_json(driver, strict=True)
        evidence.validate_driver(settings_file, [target])
        proof = settings_file["evidence"]
        require(Path(proof).name == proof and ":" not in proof, "Use driver evidence beside the JSON")
        safe_path(driver.parent/proof)
    session.mkdir(parents=True)
    archive = session/"build"
    archive.mkdir()
    override = evidence.driver_evidence(driver, [target], archive)
    source.archive_build(build, archive, (build_id, runtime_hash))
    public, private = frame_seal.create_key()
    plan = dict(schema=schema, session_id=session.name, capture_id=uuid4().hex, variant=variant,
                target=target, gpu_scope=GPU_SCOPE if mode == "profile" else "none",
                b2_origin_sha=check_b2.ORIGIN, b2_snapshot_sha256=digest(check_b2.MANIFEST),
                capture_mode="manual", mode=mode, scene=scene, settings=controls,
                checkout_sha=git("rev-parse", "HEAD").decode().strip(), snapshot_sha=B1["snapshot_sha"],
                branch=git("branch", "--show-current").decode().strip(),
                dirty_paths=git("status", "--short").decode().splitlines(),
                diff_sha256=hash_bytes(git("diff", "--binary", "HEAD")),
                machine=machine, driver_override=override, utc=datetime.now(timezone.utc).isoformat(),
                build_id=build_id, preset="MSVC-Release", runtime=str(runtime), runtime_hash=runtime_hash,
                build_files=checked_inventory(archive), key_sha256=hash_bytes(private), public_key=public)
    if schema == af_config.FRAME_SCHEMA:
        plan.update(camera_path=CAMERA_PATHS[scene], executable=target+".exe")
    evidence.check_identity(plan)
    write_json(session/"plan.json", plan)
    with (session/"ready.key").open("xb") as key:
        key.write(private)
    lock = pin(session)
    lock.parent.mkdir(exist_ok=True)
    with lock.open("xb") as file:
        file.write(ticket(plan, digest(session/"plan.json")))
    if not override:
        print("VSYNC_UNVERIFIED - missing --driver, diagnostic only")
    print(session/"plan.json", "|", target, controls["configuration"], mode, scene, "|", session)


def verify(session):
    """Validate original signed bytes before using any copied data or batch entry."""
    safe_path(session)
    plan_path = safe_path(session/"plan.json")
    plan = read_json(plan_path, strict=True)
    require(plan.get("schema") in (SCHEMA, af_config.FRAME_SCHEMA),
            "FRAME_SCHEMA: use the original checkout for legacy sessions")
    plan_hash = digest(plan_path)
    require(pin(session).read_bytes() == ticket(plan, plan_hash), "FRAME_PLAN_HASH")
    development = plan["schema"] == af_config.FRAME_SCHEMA
    if development:
        source, target, variant = af_build, af_config.TARGET, af_config.VARIANT
        label = plan["settings"]["configuration"]
        require(label in af_config.FLAGS and plan["scene"] in CAMERA_PATHS and
                plan["camera_path"] == CAMERA_PATHS[plan["scene"]] and plan["executable"] == target+".exe",
                "FRAME_PLAN")
        # Hash canonical JSON too: Python's True == 1 must not relabel a plan.
        require(identity(plan["settings"]) == identity(af_config.settings(label)), "FRAME_PLAN_SETTINGS")
    else:
        source, target, variant = b2_build, B2_TARGET, "B2"
        require(plan["scene"] in SCENES and plan["settings"] == settings(), "FRAME_PLAN")
    require(plan["target"] == target and plan["session_id"] == session.name
            and plan["b2_origin_sha"] == check_b2.ORIGIN
            and plan["b2_snapshot_sha256"] == digest(check_b2.MANIFEST)
            and plan["gpu_scope"] == (GPU_SCOPE if plan["mode"] == "profile" else "none")
            and plan["variant"] == variant and plan["preset"] == "MSVC-Release"
            and plan["capture_mode"] == "manual" and plan["mode"] in MODES, "FRAME_PLAN")
    evidence.check_identity(plan)
    index_path = safe_path(session/"index.json")
    if not index_path.exists():
        error = safe_path(session/"raw/frame/error.txt")
        if error.is_file():
            raise ValueError("INCOMPLETE "+error.read_text(encoding="utf-8", errors="replace").strip())
    require(index_path.exists(), "INCOMPLETE - missing signed index, F8/F9 or interrupted renderer")
    frame_seal.verify(plan["public_key"], index_path.read_bytes(), safe_path(session/"index.sig").read_bytes())
    index = read_json(index_path, strict=True)
    raw = safe_path(session/"raw/frame")
    path = safe_path(raw/"manifest.json")
    require(index == dict(plan_sha256=plan_hash, manifest_sha256=digest(path)), "FRAME_MANIFEST_HASH")
    manifest = read_json(path, strict=True)
    require(manifest["source"] == "renderer" and all(manifest[k] == plan[k] for k in
            ("schema", "session_id", "capture_id", "capture_mode", "mode", "scene",
             "variant", "target", "build_id", "gpu_scope")), "FRAME_SOURCE")
    if development:
        require(manifest["configuration"] == label and manifest["flags"] == plan["settings"]["flags"]
                and manifest["camera_path"] == plan["camera_path"], "FRAME_MANIFEST_CONFIG")
    require(checked_inventory(raw, ["manifest.json"]) == manifest["artifacts"], "FRAME_ARTIFACT_HASH")
    require(manifest["status"] == "OK" and not manifest["reason"], "INCOMPLETE "+manifest["reason"])
    archive = session/"build"
    require(checked_inventory(archive) == plan["build_files"], "FRAME_BUILD_HASH")
    driver = plan["driver_override"]
    if driver is not None:
        evidence.validate_driver(driver, [target])
        proof = "driver"+Path(driver["evidence"]).suffix
        require(driver == read_json(archive/"driver.json", strict=True)
                and plan["build_files"][proof]["bytes"] > 0, "FRAME_DRIVER_EVIDENCE")
    require(source.inspect_archive(archive, plan["runtime"]) == (plan["build_id"], plan["runtime_hash"]),
            "FRAME_BUILD_ID")
    if development:
        expected = generate.shaders(archive/"source/src", archive/"source/shaders")
    else:
        expected = generate.shaders(archive/"source"/B2_SOURCE)
    if plan["mode"] == "workload":
        expected["geodesic.comp"] = lf(expected["geodesic.comp"]).replace(
            b"\n", b"\n#define FRAME_WORKLOAD\n", 1)
    loaded = evidence.check_loaded(raw/"loaded", expected)
    names = {"opened.txt", "startup.txt", "frames.csv", "events.csv", "clock.csv",
             *("loaded/"+name for name in STAGES)}
    if plan["mode"] == "profile":
        names.add("queries.csv")
    if development and plan["mode"] == "workload":
        names.add("distribution.csv")
    require(set(manifest["artifacts"]) == names and
            (raw/"opened.txt").read_text() == "INCOMPLETE until signed index\n"+plan["capture_id"]+"\n",
            "FRAME_FILES")
    startup = evidence.startup_fields(raw)
    for key in ("target", "build_id", "gpu_scope", "capture_id", "mode", "scene"):
        require(startup.get(key) == plan[key], "FRAME_STARTUP "+key)
    if development:
        require(startup.get("af_configuration") == label and startup.get("flags") == plan["settings"]["flags"]
                and startup.get("camera_path") == plan["camera_path"], "FRAME_STARTUP_CONFIG")
    return dict(plan, **loaded, artifacts=manifest["artifacts"], source=manifest["source"]), path


def experiment(session, analysis, meta, path):
    return dict(raw=meta, raw_manifest=path.relative_to(ROOT).as_posix(), analysis_id=analysis,
                manifest_sha256=digest(path), index_sha256=digest(session/"index.json"),
                adapter_sha256=digest(ADAPTER))


def analyze(session, analysis):
    """Only the common evaluator is invoked. A fresh ID never mutates original files."""
    relative = Path(session.name)/safe_id(analysis)/"frame"
    folder = safe_path(EVALUATION/"inputs"/relative)
    report = safe_path(EVALUATION/"results"/relative)
    log = safe_path(session/"derived"/analysis)
    require(session.is_dir() and not any(p.exists() for p in (folder, report, log)), "Use a new analysis ID")
    log.mkdir(parents=True)
    folder.mkdir(parents=True)
    variant = "B2"
    try:
        meta, path = verify(session)
        variant = meta["variant"]
        exp = experiment(session, analysis, meta, path)
        for name in meta["artifacts"]:
            dest = folder/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path.parent/name, dest)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        # Retain a failure report without treating an unverified file as input.
        exp = dict(invalid=str(exc), session_id=session.name, analysis_id=analysis)
        # A valid preparation ticket can identify the intended target even
        # if F9 is missing. Never use an unpinned label to classify the run.
        try:
            plan_path = safe_path(session/"plan.json")
            plan = read_json(plan_path, strict=True)
            if (plan.get("schema") == af_config.FRAME_SCHEMA
                    and pin(session).read_bytes() == ticket(plan, digest(plan_path))):
                variant = af_config.VARIANT
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass  # The original verification error is the relevant evidence.
    write_json(folder/"experiment.json", dict(exp, experiment_sha256=identity(exp)))
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), "frame", "--variant", variant,
            "--experiment", (folder/"experiment.json").relative_to(EVALUATION).as_posix(),
            "--out", report.relative_to(EVALUATION).as_posix()]
    result = subprocess.run(args, cwd=ROOT, capture_output=True, check=False)
    (log/"stdout.log").write_bytes(result.stdout)
    (log/"stderr.log").write_bytes(result.stderr)
    write_json(log/"cli.json", dict(argv=args, exit_code=result.returncode, inputs=inventory(folder),
                                    results=inventory(report) if report.exists() else {}))
    print(result.stdout.decode("utf-8", errors="replace"), end="")
    if result.stderr:
        print(result.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
    return result.returncode if result.returncode in (0, 1) else 2


def cli(argv):
    parser = argparse.ArgumentParser(prog="run.py "+argv[0], description=__doc__, allow_abbrev=False)
    parser.add_argument("--session", required=True, type=Path, help="benchmarks/results/<session-id>")
    if argv[0] == "frame-prepare":
        parser.add_argument("--build", required=True, type=Path)
        parser.add_argument("--variant", required=True, choices=["B2", af_config.VARIANT],
                            help=f"B2: {B2_TARGET}; development: {af_config.TARGET} Release")
        parser.add_argument("--config", choices=af_config.FLAGS, help="Required only for development")
        parser.add_argument("--mode", required=True, choices=MODES)
        parser.add_argument("--scene", required=True, choices=CAMERA_PATHS,
                            help="path: repeatable orbit, development only; camera: manual drag")
        parser.add_argument("--driver", type=Path, help="Driver JSON and evidence. Omit for diagnostics only.")
    else:
        parser.add_argument("--analysis-id", required=True, help="New offline analysis ID after F9")
    args = parser.parse_args(argv[1:])
    session = session_path(safe_path(args.session))
    if argv[0] == "frame-prepare":
        return prepare(session, safe_path(args.build), args.mode, args.scene, args.driver, args.variant, args.config)
    return analyze(session, args.analysis_id)
