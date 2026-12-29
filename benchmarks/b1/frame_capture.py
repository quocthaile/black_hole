"""Prepare exactly one manual session or verify it offline. Never start the renderer."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from common import (B1, EVALUATION, ROOT, STAGES, P, digest, git, hash_bytes, identity,
                    inventory, lf, read_json, require, safe_id, session_path, write_json)
from b2_build import (BIN, RUNTIME, archive_build, checked_inventory, inspect_archive, inspect_build,
                      safe_path)
import check_b2
from core import b2
from core.targets import B2_SOURCE, B2_TARGET, FRAME_SCHEMA as SCHEMA, GPU_SCOPE
import evidence
import frame_seal
import generate

ADAPTER = Path(__file__).resolve()
MODES = ("timing", "profile", "workload")
SCENES = ("static", "camera")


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
    values = [SCHEMA, plan["session_id"], plan_hash, plan["capture_id"], plan["mode"], plan["scene"],
              plan["variant"], plan["target"], plan["gpu_scope"], plan["build_id"],
              plan["machine"]["machine_id"], plan["runtime"],
              *(plan["runtime_hash"][k] for k in RUNTIME), plan["key_sha256"]]
    require(all(v and "\n" not in v and "\r" not in v for v in values), "FRAME_TICKET")
    return ("\n".join(values)+"\n").encode("utf-8")


def pin(session):
    return safe_path(session.parent/".frame-locks"/session.name)


def prepare(session, build, mode, scene, driver):
    generate.verify()
    require(mode in MODES and scene in SCENES, "FRAME_OPTIONS")
    require(not safe_path(session).exists() and not pin(session).exists(), "Use a new session ID")
    runtime = build/BIN
    build_id, runtime_hash = inspect_build(ROOT, build, runtime)
    machine = evidence.machine()
    if driver:
        driver = safe_path(driver)
        settings_file = read_json(driver, strict=True)
        evidence.validate_driver(settings_file, [B2_TARGET])
        proof = settings_file["evidence"]
        require(Path(proof).name == proof and ":" not in proof, "Use driver evidence beside the JSON")
        safe_path(driver.parent/proof)
    session.mkdir(parents=True)
    archive = session/"build"
    archive.mkdir()
    override = evidence.driver_evidence(driver, [B2_TARGET], archive)
    archive_build(build, archive, (build_id, runtime_hash))
    public, private = frame_seal.create_key()
    plan = dict(schema=SCHEMA, session_id=session.name, capture_id=uuid4().hex, variant="B2",
                target=B2_TARGET, gpu_scope=GPU_SCOPE if mode == "profile" else "none",
                b2_origin_sha=check_b2.ORIGIN, b2_snapshot_sha256=digest(check_b2.MANIFEST),
                capture_mode="manual", mode=mode, scene=scene, settings=settings(),
                checkout_sha=git("rev-parse", "HEAD").decode().strip(), snapshot_sha=B1["snapshot_sha"],
                branch=git("branch", "--show-current").decode().strip(),
                dirty_paths=git("status", "--short").decode().splitlines(),
                diff_sha256=hash_bytes(git("diff", "--binary", "HEAD")),
                machine=machine, driver_override=override, utc=datetime.now(timezone.utc).isoformat(),
                build_id=build_id, preset="MSVC-Release", runtime=str(runtime), runtime_hash=runtime_hash,
                build_files=checked_inventory(archive), key_sha256=hash_bytes(private), public_key=public)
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
    print(session/"plan.json", "|", mode, scene, "|", session)


def verify(session):
    """Validate original signed bytes before using any copied data or batch entry."""
    safe_path(session)
    plan_path = safe_path(session/"plan.json")
    plan = read_json(plan_path, strict=True)
    require(plan.get("schema") == SCHEMA, "FRAME_SCHEMA: use the original checkout for legacy sessions")
    plan_hash = digest(plan_path)
    require(pin(session).read_bytes() == ticket(plan, plan_hash), "FRAME_PLAN_HASH")
    require(plan["target"] == B2_TARGET and plan["session_id"] == session.name
            and plan["b2_origin_sha"] == check_b2.ORIGIN
            and plan["b2_snapshot_sha256"] == digest(check_b2.MANIFEST)
            and plan["gpu_scope"] == (GPU_SCOPE if plan["mode"] == "profile" else "none")
            and plan["variant"] == "B2" and plan["preset"] == "MSVC-Release"
            and plan["settings"] == settings() and plan["capture_mode"] == "manual"
            and plan["mode"] in MODES and plan["scene"] in SCENES, "FRAME_PLAN")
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
    require(checked_inventory(raw, ["manifest.json"]) == manifest["artifacts"], "FRAME_ARTIFACT_HASH")
    require(manifest["status"] == "OK" and not manifest["reason"], "INCOMPLETE "+manifest["reason"])
    archive = session/"build"
    require(checked_inventory(archive) == plan["build_files"], "FRAME_BUILD_HASH")
    driver = plan["driver_override"]
    if driver is not None:
        evidence.validate_driver(driver, [B2_TARGET])
        proof = "driver"+Path(driver["evidence"]).suffix
        require(driver == read_json(archive/"driver.json", strict=True)
                and plan["build_files"][proof]["bytes"] > 0, "FRAME_DRIVER_EVIDENCE")
    require(inspect_archive(archive, plan["runtime"]) == (plan["build_id"], plan["runtime_hash"]),
            "FRAME_BUILD_ID")
    expected = generate.shaders(archive/"source"/B2_SOURCE)
    if plan["mode"] == "workload":
        expected["geodesic.comp"] = lf(expected["geodesic.comp"]).replace(
            b"\n", b"\n#define FRAME_WORKLOAD\n", 1)
    loaded = evidence.check_loaded(raw/"loaded", expected)
    names = {"opened.txt", "startup.txt", "frames.csv", "events.csv", "clock.csv",
             *("loaded/"+name for name in STAGES)}
    if plan["mode"] == "profile":
        names.add("queries.csv")
    require(set(manifest["artifacts"]) == names and
            (raw/"opened.txt").read_text() == "INCOMPLETE until signed index\n"+plan["capture_id"]+"\n",
            "FRAME_FILES")
    startup = evidence.startup_fields(raw)
    for key in ("target", "build_id", "gpu_scope", "capture_id", "mode", "scene"):
        require(startup.get(key) == plan[key], "FRAME_STARTUP "+key)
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
    try:
        meta, path = verify(session)
        exp = experiment(session, analysis, meta, path)
        for name in meta["artifacts"]:
            dest = folder/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path.parent/name, dest)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        # Retain a failure report without treating an unverified file as input.
        exp = dict(invalid=str(exc), session_id=session.name, analysis_id=analysis)
    write_json(folder/"experiment.json", dict(exp, experiment_sha256=identity(exp)))
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), "frame", "--variant", "B2",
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
        parser.add_argument("--variant", required=True, choices=["B2"], help=f"Requires {B2_TARGET} Release")
        parser.add_argument("--mode", required=True, choices=MODES)
        parser.add_argument("--scene", required=True, choices=SCENES)
        parser.add_argument("--driver", type=Path, help="Driver JSON and evidence. Omit for diagnostics only.")
    else:
        parser.add_argument("--analysis-id", required=True, help="New offline analysis ID after F9")
    args = parser.parse_args(argv[1:])
    session = session_path(safe_path(args.session))
    if argv[0] == "frame-prepare":
        return prepare(session, safe_path(args.build), args.mode, args.scene, args.driver)
    return analyze(session, args.analysis_id)
