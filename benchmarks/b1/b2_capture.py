"""Archive a B2 trace from the development target for blackhole-evaluation."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from common import (B1, ROOT, EVALUATION, digest, git, identity, inventory, lf,
                    read_json, require, safe_id, write_json)
from core import b2
from core.files import PROTOCOL, RAYS, local, number
import evidence
import generate

HOST = ROOT/"src/black_hole.cpp"
SHADERS = ("geodesic.comp", "grid.vert", "grid.frag")
CONFIGS = (RAYS, PROTOCOL, b2.SPEC_FILE)
EXE = "BlackHole3D.exe"
ADAPTER = Path(__file__).resolve()


def inspect(folder, build, capture_id, rays):
    runtime = build/"runtime"
    host = digest(build/"source/src/black_hole.cpp")
    require(host.encode() in (runtime/EXE).read_bytes(), "B2_STALE_EXE")
    for name in SHADERS:
        require(digest(runtime/name) == digest(build/"source/shaders"/name), "B2_STAGE "+name)
    require(lf((runtime/"geodesic.comp").read_bytes()) == (folder/"loaded.comp").read_bytes(),
            "B2_LOADED_SHADER")
    require((folder/"cases.txt").read_bytes() == b2.inputs(rays), "B2_CASES")
    for cfg in CONFIGS:
        require(digest(build/"source"/cfg.relative_to(ROOT)) == digest(cfg), "B2_CONFIG "+cfg.name)
    fields = {}
    for line in (folder/"startup.txt").read_text(encoding="utf-8").splitlines():
        key, value = line.split("=", 1)
        require(key not in fields, "B2_DUPLICATE "+key)
        fields[key] = value
    require(fields["capture_id"] == capture_id and len(bytes.fromhex(capture_id)) == 16
            and fields["configuration"] == "Release" and fields["host_sha256"] == host
            and all(fields[k] for k in ("gl_renderer", "gl_vendor", "gl_version"))
            and number(fields["rs_m"]) > 0, "B2_STARTUP")
    for k in (*b2.FLAGS, "h", "captureRadius", "escapeRadius", "maxSteps", "maxObjects"):
        require(number(fields[k]) == b2.SPEC[k], "B2_SETTING "+k)
    for k, size in dict(Camera=112, Disk=16, Objects=528, History_stride=96).items():
        require(int(fields[k]) == size, "B2_LAYOUT "+k)
    return dict(startup=fields, gl_renderer=fields["gl_renderer"], gl_version=fields["gl_version"],
                binary=digest(runtime/EXE), shader_sha256=digest(folder/"loaded.comp"),
                settings=b2.SPEC, rays=rays, levels=b2.LEVELS, schema=b2.SPEC["version"])


def capture(session, build):
    rays = read_json(RAYS, strict=True)
    runtime = build/"bin/Release/BlackHole3D"
    require(digest(HOST).encode() in (runtime/EXE).read_bytes(), "Rebuild BlackHole3D Release")
    for name in SHADERS:
        require(digest(runtime/name) == digest(ROOT/"shaders"/name), "Rebuild staged "+name)
    generate.verify()
    session.mkdir(parents=True)
    folder = session/"raw/B2"
    folder.mkdir(parents=True)
    archive = session/"build"
    for file in (HOST, *CONFIGS, ADAPTER, ROOT/"CMakeLists.txt", ROOT/"CMakePresets.json",
                 ROOT/"vcpkg.json", *(ROOT/"shaders"/name for name in SHADERS)):
        dest = archive/"source"/file.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, dest)
    for name in ("CMakeCache.txt", "BlackHole3D.vcxproj"):
        shutil.copyfile(build/name, archive/name)
    binary = archive/"runtime"
    binary.mkdir()
    for name in (EXE, *SHADERS, "glew32.dll", "glfw3.dll"):
        shutil.copyfile(runtime/name, binary/name)
    (folder/"cases.txt").write_bytes(b2.inputs(rays))
    files = inventory(archive)
    meta = dict(session_id=session.name, run_id="B2", variant="B2", source="gpu",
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
    meta.update(inspect(folder, archive, meta["capture_id"], rays))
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
    require(path.resolve() == path and index.resolve() == index and archive.resolve() == archive, "B2_LINK")
    require(read_json(index, strict=True)["manifest_sha256"] == digest(path), "MANIFEST_HASH")
    meta = read_json(path, strict=True)
    require(meta["source"] == "gpu" and meta["variant"] == meta["run_id"] == "B2"
            and meta["scene"] == "directed" and meta["session_id"] == session.name
            and meta["status"] == "OK" and meta["build"] == "MSVC-Release"
            and meta["exit_code"] == 0, "B2_SOURCE")
    evidence.check_identity(meta)
    require(inventory(folder, ["manifest.json"]) == meta["artifacts"], "B2_ARTIFACT_HASH")
    require(inventory(archive) == meta["build_files"] and identity(meta["build_files"]) == meta["build_id"],
            "B2_BUILD_HASH")
    expected = inspect(folder, archive, meta["capture_id"], read_json(RAYS, strict=True))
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
