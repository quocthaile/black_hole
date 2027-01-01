"""Archive a B2 trace from the frozen fixed-step target for blackhole-evaluation."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from common.session import (B1, ROOT, EVALUATION, digest, git, identity, inventory, lf,
                    read_json, require, safe_id, write_json)
from b2.build import (BIN, EXE, HOST, archive_build, checked_inventory, inspect_archive, inspect_build,
                      safe_path)
from b2 import check_snapshot as check_b2
from core import b2
from core.targets import B2_TARGET
from core.files import RAYS, local, number
from common import evidence
from b0_b1 import generate

ADAPTER = Path(__file__).resolve()


def inspect(folder, build, capture_id, rays, original_runtime):
    runtime = build/"runtime"
    frame_id, runtime_hash = inspect_archive(build, original_runtime)
    host = digest(build/"source"/HOST)
    require(lf((runtime/"geodesic.comp").read_bytes()) == (folder/"loaded.comp").read_bytes(),
            "B2_LOADED_SHADER")
    require((folder/"cases.txt").read_bytes() == b2.inputs(rays), "B2_CASES")
    require(digest(build/"source"/RAYS.relative_to(ROOT)) == digest(RAYS), "B2_CONFIG rays.json")
    fields = evidence.startup_fields(folder)
    require(fields["capture_id"] == capture_id and len(bytes.fromhex(capture_id)) == 16
            and fields["target"] == B2_TARGET and fields["build_id"] == frame_id
            and fields["configuration"] == "Release" and fields["host_sha256"] == host
            and all(fields[k] for k in ("gl_renderer", "gl_vendor", "gl_version"))
            and number(fields["rs_m"]) > 0, "B2_STARTUP")
    for k in (*b2.FLAGS, "h", "captureRadius", "escapeRadius", "maxSteps", "maxObjects"):
        require(number(fields[k]) == b2.SPEC[k], "B2_SETTING "+k)
    for k, size in dict(Camera=112, Disk=16, Objects=528, History_stride=96).items():
        require(int(fields[k]) == size, "B2_LAYOUT "+k)
    return dict(target=B2_TARGET, frame_id=frame_id, runtime_hash=runtime_hash,
                startup=fields, gl_renderer=fields["gl_renderer"], gl_version=fields["gl_version"],
                binary=runtime_hash[EXE], shader_sha256=digest(folder/"loaded.comp"),
                settings=b2.SPEC, rays=rays, levels=b2.LEVELS, schema=b2.SPEC["version"])


def capture(session, build):
    rays = read_json(RAYS, strict=True)
    runtime = build/BIN
    inspected = inspect_build(ROOT, build, runtime)
    generate.verify()
    session.mkdir(parents=True)
    folder = session/"raw/B2"
    folder.mkdir(parents=True)
    archive = session/"build"
    archive_build(build, archive, inspected)
    binary = archive/"runtime"
    (folder/"cases.txt").write_bytes(b2.inputs(rays))
    files = checked_inventory(archive)
    meta = dict(session_id=session.name, run_id="B2", variant="B2", source="gpu",
                target=B2_TARGET, frame_id=inspected[0], runtime=str(runtime), runtime_hash=inspected[1],
                b2_origin_sha=check_b2.ORIGIN, b2_snapshot_sha256=digest(check_b2.MANIFEST),
                capture_id=uuid4().hex, checkout_sha=git("rev-parse", "HEAD").decode().strip(),
                snapshot_sha=B1["snapshot_sha"], dirty_paths=git("status", "--short").decode().splitlines(),
                machine=evidence.machine(), build="MSVC-Release", build_files=files, build_id=identity(files),
                utc=datetime.now(timezone.utc).isoformat(), status="INCOMPLETE", scene="directed")
    path = folder/"manifest.json"
    write_json(path, meta)
    with (folder/"stdout.log").open("wb") as out, (folder/"stderr.log").open("wb") as err:
        flags = [arg for k in b2.FLAGS for arg in ("--"+k, str(int(b2.SPEC[k])))]
        proc = subprocess.run([binary/EXE, *flags, "--trace", folder, meta["capture_id"]],
                              cwd=binary, stdout=out, stderr=err)
    meta.update(exit_code=proc.returncode, artifacts=inventory(folder, ["manifest.json"]))
    write_json(path, meta)
    require(proc.returncode == 0, f"B2_PROCESS_EXIT {proc.returncode} {folder/'stderr.log'}")
    meta.update(inspect(folder, archive, meta["capture_id"], rays, runtime))
    b2.read_steps(folder/"steps.csv", rays)
    meta["status"] = "OK"
    write_json(path, meta)
    write_json(session/"index.json", dict(manifest_sha256=digest(path)))
    print(path, meta["gl_renderer"])


def verify(session):
    folder = session/"raw/B2"
    archive = session/"build"
    path = folder/"manifest.json"
    index = session/"index.json"
    safe_path(path)
    safe_path(index)
    require(read_json(index, strict=True)["manifest_sha256"] == digest(path), "MANIFEST_HASH")
    meta = read_json(path, strict=True)
    require(meta["source"] == "gpu" and meta["variant"] == meta["run_id"] == "B2"
            and meta["scene"] == "directed" and meta["session_id"] == session.name
            and meta["status"] == "OK" and meta["build"] == "MSVC-Release"
            and meta["exit_code"] == 0, "B2_SOURCE")
    require(meta.get("target") == B2_TARGET and meta["b2_origin_sha"] == check_b2.ORIGIN
            and meta["b2_snapshot_sha256"] == digest(check_b2.MANIFEST),
            "B2_TARGET: use the original checkout for legacy sessions")
    evidence.check_identity(meta)
    require(checked_inventory(folder, ["manifest.json"]) == meta["artifacts"], "B2_ARTIFACT_HASH")
    require(checked_inventory(archive) == meta["build_files"] and identity(meta["build_files"]) == meta["build_id"],
            "B2_BUILD_HASH")
    expected = inspect(folder, archive, meta["capture_id"], read_json(RAYS, strict=True), meta["runtime"])
    for key, value in expected.items():
        require(meta[key] == value, "B2_IDENTITY "+key)
    return meta, path


def analyze(session, analysis):
    meta, manifest = verify(session)
    relative = Path(session.name)/safe_id(analysis)/"b2"
    folder = local(Path("inputs")/relative)
    report = local(Path("results")/relative)
    log = session/"derived"/analysis
    require(folder == EVALUATION/"inputs"/relative and report == EVALUATION/"results"/relative
            and not folder.exists() and not report.exists() and log.resolve() == log, "Use a new analysis ID")
    log.mkdir(parents=True)
    folder.mkdir(parents=True)
    shutil.copyfile(manifest.parent/"steps.csv", folder/"steps.csv")
    exp = dict(raw=meta, raw_manifest=manifest.relative_to(ROOT).as_posix(),
               manifest_sha256=digest(manifest), analysis_id=analysis, adapter_sha256=digest(ADAPTER))
    write_json(folder/"experiment.json", dict(exp, experiment_sha256=identity(exp)))
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), "b2", "--variant", "B2",
            "--experiment", (folder/"experiment.json").relative_to(EVALUATION).as_posix(),
            "--out", report.relative_to(EVALUATION).as_posix()]
    result = subprocess.run(args, cwd=ROOT, capture_output=True)
    (log/"stdout.log").write_bytes(result.stdout)
    (log/"stderr.log").write_bytes(result.stderr)
    write_json(log/"cli.json", dict(argv=args, exit_code=result.returncode, inputs=inventory(folder),
                                    results=inventory(report)))
    print(result.stdout.decode("utf-8"), end="")
    require(result.returncode in (0, 1), f"INVALID {log}")
    return result.returncode
