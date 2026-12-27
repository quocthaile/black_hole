"""Separate capture and offline adapter for blackhole-evaluation.initial.v1.
python benchmarks/b1/run.py initial --session benchmarks/results/probe
python benchmarks/b1/run.py initial-analyze --session benchmarks/results/probe --analysis-id first
The first command saves immutable build/runtime and raw files. The second rechecks
them, writes a new local experiment and calls the same CLI used for manual review.
"""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys

from common import (B1, EVALUATION, ROOT, SOURCES, digest, git, inventory, lf,
                    read_json, require, safe_id, write_json)
from core.files import RAYS, local, number
from core.initial_protocol import WIDTH, HEIGHT, SPEC, contract, read_payload, seal, validate
import evidence
import initial_generate

RUN = "B0_initial"


def check_build(build, configuration):
    files, source = initial_generate.products()
    generated = build/"generated/b1/initial"
    runtime = build/"bin"/configuration/RUN
    require(read_json(generated/"source.json") == source, "Rebuild B0_initial metadata")
    for name, content in files.items():
        require((generated/name).read_bytes() == content, "Rebuild "+name)
    require((runtime/"geodesic.comp").read_bytes() == files["geodesic.comp"], "STALE_PROBE")
    for name in ("original.comp", "grid.vert", "grid.frag"):
        old = "geodesic.comp" if name == "original.comp" else name
        require(digest(runtime/name) == digest(SOURCES["B0"]/old), "STAGED_SHADER "+name)
    exe = runtime/(RUN+".exe")
    require(source["build_id"].encode() in exe.read_bytes(), "STALE_EXE")
    return source, generated, runtime, exe


def inspect(folder, archive, source):
    fields = {}
    for line in (folder/"startup.txt").read_text(encoding="utf-8").splitlines():
        key, value = line.split("=", 1)
        require(key not in fields, "DUPLICATE "+key)
        fields[key] = value
    require(fields["target"] == RUN and fields["build_id"] == source["build_id"]
            and fields["schema"] == SPEC["version"] and fields["compute"] == f"{WIDTH},{HEIGHT}",
            "STARTUP")
    shaders = {}
    for loaded, staged in [("loaded.comp", "geodesic.comp"), ("loaded-original.comp", "original.comp")]:
        actual, expected = folder/loaded, archive/"runtime"/staged
        require(lf(actual.read_bytes()) == lf(expected.read_bytes()), "LOADED_SHADER "+loaded)
        shaders[staged] = dict(staged=digest(expected), loaded=digest(actual))
    camera = dict(fov_deg=60, tanHalfFov=number(fields["tanHalfFov"]), aspect=number(fields["aspect"]))
    for i, key in enumerate(("position", "right", "up", "forward")):
        camera[key] = [number(v) for v in fields[f"Camera{i}"].split(",")]
    sizes = {k: list(map(int, fields[k].split(","))) for k in ("Camera", "Disk", "Objects")}
    status = "UBO_UNDERSIZED" if any(a > b for a, b in sizes.values()) else "OK"
    a, b = [(folder/name).read_bytes() for name in ("camera.rgba", "original.rgba")]
    require(len(a) == len(b) == WIDTH*HEIGHT*4, "RGBA8_SIZE")
    diff = sum(a[i:i+4] != b[i:i+4] for i in range(0, len(a), 4))
    return dict(gl_renderer=fields["gl_renderer"], gl_version=fields["gl_version"], camera=camera,
                shaders=shaders, ubo=sizes, gl_status=status,
                image=dict(different_pixels=diff, equivalent=diff == 0, diagnostic_only=status != "OK"))


def capture(session, build, configuration):
    source, generated, runtime, exe = check_build(build, configuration)
    machine = evidence.machine()
    session.mkdir(parents=True)
    folder = session/"raw"/RUN
    folder.mkdir(parents=True)
    archive = session/"build"
    shutil.copytree(generated, archive/"generated")
    for name in [*source["inputs"], "benchmarks/b1/initial_capture.py", "benchmarks/b1/run.py",
                 "benchmarks/b1/common.py", "benchmarks/b1/protocol.json", "src/baseline/black_hole.cpp"]:
        dest = archive/"source"/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/name, dest)
    for file in (build/"CMakeCache.txt", build/(RUN+".vcxproj"), ROOT/"CMakePresets.json"):
        shutil.copyfile(file, archive/file.name)
    (archive/"runtime").mkdir()
    for file in [exe, *runtime.glob("*.dll"), *runtime.glob("*.comp"), runtime/"grid.frag", runtime/"grid.vert"]:
        shutil.copyfile(file, archive/"runtime"/file.name)
    manifest = dict(**contract(read_json(RAYS)), session_id=session.name, run_id=RUN, source="gpu",
                    checkout_sha=git("rev-parse", "HEAD").decode().strip(), snapshot_sha=B1["snapshot_sha"],
                    dirty_paths=git("status", "--short").decode().splitlines(),
                    machine=machine, build="MSVC-"+configuration, binary=digest(exe),
                    build_id=source["build_id"], diff_sha256=source["generated"]["changes.diff"],
                    build_files=inventory(archive), utc=datetime.now(timezone.utc).isoformat(),
                    status="INCOMPLETE", origins=dict(fp32="GPU SSBO", cpu_rs="CPU SagA.r_s",
                    camera="Camera UBO; FOV 60 deg from B0", step="hook", reference="CPU FP64"))
    path = folder/"manifest.json"
    write_json(path, manifest)
    with (folder/"stdout.log").open("wb") as out, (folder/"stderr.log").open("wb") as err:
        proc = subprocess.run([exe, folder], cwd=runtime, stdout=out, stderr=err)
    manifest.update(exit_code=proc.returncode, artifacts=inventory(folder, ["manifest.json"]))
    write_json(path, manifest)
    require(proc.returncode == 0, f"PROCESS_EXIT {proc.returncode}: {folder/'stderr.log'}")
    manifest.update(inspect(folder, archive, source))
    manifest["status"] = "OK"
    validate(manifest, read_json(RAYS))
    read_payload(folder/"initial.csv", manifest)
    write_json(path, manifest)
    write_json(session/"index.json", dict(manifest_sha256=digest(path)))
    print(path, manifest["image"], manifest["gl_status"])


def verify(session):
    folder = session/"raw"/RUN
    path = folder/"manifest.json"
    require(path.resolve() == path and (session/"index.json").resolve() == session/"index.json", "LINK")
    require(read_json(session/"index.json", strict=True)["manifest_sha256"] == digest(path), "MANIFEST_HASH")
    meta = read_json(path, strict=True)
    require(meta["session_id"] == session.name and meta["run_id"] == RUN, "INITIAL_RUN")
    validate(meta, read_json(RAYS))
    require(inventory(folder, ["manifest.json"]) == meta["artifacts"], "ARTIFACT_HASH")
    if meta["source"] == "gpu":
        archive = session/"build"
        require(inventory(archive) == meta["build_files"], "BUILD_HASH")
        source = read_json(archive/"generated/source.json")
        require(source["build_id"] == meta["build_id"] and digest(archive/"runtime/B0_initial.exe") == meta["binary"]
                and digest(archive/"generated/changes.diff") == meta["diff_sha256"], "BUILD_ID")
        for key, value in inspect(folder, archive, source).items():
            require(meta[key] == value, "INITIAL_IDENTITY "+key)
    read_payload(folder/"initial.csv", meta)
    return meta, path


def analyze(session, analysis_id):
    safe_id(analysis_id)
    meta, manifest = verify(session)
    relative = Path(session.name)/analysis_id/"initial"
    folder, report = local(Path("inputs")/relative), local(Path("results")/relative)
    log = session/"derived"/analysis_id
    require(not report.exists() and not folder.exists() and log.resolve() == log
            and folder == EVALUATION/"inputs"/relative and report == EVALUATION/"results"/relative,
            "Use a new analysis ID without links")
    log.mkdir(parents=True)
    folder.mkdir(parents=True)
    shutil.copyfile(manifest.parent/"initial.csv", folder/"initial.csv")
    experiment = dict(raw=meta, raw_manifest=f"benchmarks/results/{session.name}/raw/{RUN}/manifest.json",
                      manifest_sha256=digest(manifest), analysis_id=analysis_id, initial="initial.csv",
                      adapter_sha256=digest(Path(__file__)))
    write_json(folder/"experiment.json", dict(experiment, experiment_sha256=seal(experiment)))
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), "initial", "--variant", "B0",
            "--experiment", (folder/"experiment.json").relative_to(EVALUATION).as_posix(),
            "--out", report.relative_to(EVALUATION).as_posix()]
    result = subprocess.run(args, cwd=ROOT, capture_output=True)
    (log/"stdout.log").write_bytes(result.stdout)
    (log/"stderr.log").write_bytes(result.stderr)
    write_json(log/"cli.json", dict(argv=args, exit_code=result.returncode, report=str(report),
                                    inputs=inventory(folder), results=inventory(report)))
    print(result.stdout.decode("utf-8"), end="")
    require(result.returncode in (0, 1), f"INVALID: {log}")
    return result.returncode
