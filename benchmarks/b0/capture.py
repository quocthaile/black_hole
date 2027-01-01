"""Capture and offline adapter for the independent B0 initial and Euler probes.
python benchmarks/run.py initial --session benchmarks/results/probe
python benchmarks/run.py initial-analyze --session benchmarks/results/probe --analysis-id first
The first command saves immutable build/runtime and raw files. The second rechecks
them, writes a new local experiment and calls the same CLI used for manual review.
"""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from common.session import (B1, EVALUATION, ROOT, SOURCES, digest, git, inventory, lf,
                    read_json, require, safe_id, write_json)
from core.files import RAYS, PROTOCOL, local, number
from core import initial_protocol, euler_protocol
from core.initial_protocol import WIDTH, HEIGHT, seal
from common import evidence
from b0_b1 import generate
from b0 import generate as initial_generate

RUN = "B0_initial"
PROBES = {"initial": initial_protocol, "euler": euler_protocol}
B0_ORIGIN = "dc263bb5a1b72f5a24190d2e38b84b5c8fe9a317"


def check_build(build, configuration, kind):
    target = "B0_"+kind
    files, source = initial_generate.products(kind)
    generated = build/"generated/b1"/kind
    runtime = build/"bin"/configuration/target
    require(read_json(generated/"source.json", strict=True) == source, "Rebuild "+target+" metadata")
    for name, content in files.items():
        require((generated/name).read_bytes() == content, "Rebuild "+name)
    require((runtime/"geodesic.comp").read_bytes() == files["geodesic.comp"], "STALE_PROBE")
    for name in ("original.comp", "grid.vert", "grid.frag"):
        old = "geodesic.comp" if name == "original.comp" else name
        require(digest(runtime/name) == digest(SOURCES["B0"]/old), "STAGED_SHADER "+name)
    exe = runtime/(target+".exe")
    require(source["build_id"].encode() in exe.read_bytes(), "STALE_EXE")
    return source, generated, runtime, exe


def inspect(folder, archive, source, kind, meta):
    fields = {}
    for line in (folder/"startup.txt").read_text(encoding="utf-8").splitlines():
        key, value = line.split("=", 1)
        require(key not in fields, "DUPLICATE "+key)
        fields[key] = value
    compute = "3,1" if kind == "euler" else f"{WIDTH},{HEIGHT}"
    require(fields["target"] == "B0_"+kind and fields["build_id"] == source["build_id"]
            and fields["schema"] == PROBES[kind].SPEC["version"] and fields["compute"] == compute
            and "MSVC-"+fields["configuration"] == meta["build"]
            and fields["capture_id"] == meta["capture_id"]
            and fields["gl_renderer"] and fields["gl_version"],
            "STARTUP")
    shaders = {}
    pairs = [("loaded.comp", "geodesic.comp")]
    if kind == "initial":
        pairs.append(("loaded-original.comp", "original.comp"))
    for loaded, staged in pairs:
        actual, expected = folder/loaded, archive/"runtime"/staged
        require(lf(actual.read_bytes()) == lf(expected.read_bytes()), "LOADED_SHADER "+loaded)
        shaders[staged] = dict(staged=digest(expected), loaded=digest(actual))
    if kind == "euler":
        return dict(gl_renderer=fields["gl_renderer"], gl_version=fields["gl_version"],
                    shaders=shaders, compute=[3, 1])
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


def capture(session, build, configuration, kind="initial"):
    target = "B0_"+kind
    protocol = PROBES[kind]
    source, generated, runtime, exe = check_build(build, configuration, kind)
    machine = evidence.machine()
    session.mkdir(parents=True)
    folder = session/"raw"/target
    folder.mkdir(parents=True)
    archive = session/"build"
    shutil.copytree(generated, archive/"generated")
    for name in [*source["inputs"], "benchmarks/b0/capture.py", "benchmarks/run.py",
                 "benchmarks/common/evidence.py", "CMakeLists.txt", "src/baseline/black_hole.cpp"]:
        dest = archive/"source"/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/name, dest)
    for file in (build/"CMakeCache.txt", build/(target+".vcxproj"), ROOT/"CMakePresets.json"):
        shutil.copyfile(file, archive/file.name)
    (archive/"runtime").mkdir()
    for file in [exe, *runtime.glob("*.dll"), *runtime.glob("*.comp"), runtime/"grid.frag", runtime/"grid.vert"]:
        shutil.copyfile(file, archive/"runtime"/file.name)
    origins = (dict(fp32="GPU SSBO", cpu_rs="CPU SagA.r_s", step="GPU SSBO",
                    lambda_raw="step * h", reference="CPU FP64") if kind == "euler" else
               dict(fp32="GPU SSBO", cpu_rs="CPU SagA.r_s", camera="Camera UBO; FOV 60 deg from B0",
                    step="hook", reference="CPU FP64"))
    manifest = dict(**protocol.contract(read_json(RAYS)), session_id=session.name, run_id=target,
                    source="gpu", capture_id=uuid4().hex, origin_sha=B0_ORIGIN,
                    checkout_sha=git("rev-parse", "HEAD").decode().strip(), snapshot_sha=B1["snapshot_sha"],
                    dirty_paths=git("status", "--short").decode().splitlines(),
                    machine=machine, build="MSVC-"+configuration, binary=digest(exe),
                    build_id=source["build_id"], diff_sha256=source["generated"]["changes.diff"],
                    build_files=inventory(archive), utc=datetime.now(timezone.utc).isoformat(),
                    status="INCOMPLETE", origins=origins)
    path = folder/"manifest.json"
    write_json(path, manifest)
    with (folder/"stdout.log").open("wb") as out, (folder/"stderr.log").open("wb") as err:
        # Execute the archived bytes, including the staged shader and DLLs.
        proc = subprocess.run([archive/"runtime"/exe.name, folder, manifest["capture_id"]],
                              cwd=archive/"runtime", stdout=out, stderr=err)
    manifest.update(exit_code=proc.returncode, artifacts=inventory(folder, ["manifest.json"]))
    write_json(path, manifest)
    require(proc.returncode == 0, f"PROCESS_EXIT {proc.returncode}: {folder/'stderr.log'}")
    manifest.update(inspect(folder, archive, source, kind, manifest))
    manifest["status"] = "OK"
    protocol.validate(manifest, read_json(RAYS))
    protocol.read_payload(folder/(kind+".csv"), manifest)
    write_json(path, manifest)
    write_json(session/"index.json", dict(manifest_sha256=digest(path)))
    print(path, manifest.get("image", ""), manifest.get("gl_status", ""))


def verify(session, kind="initial", *, test_only=False):
    target = "B0_"+kind
    protocol = PROBES[kind]
    folder = session/"raw"/target
    path = folder/"manifest.json"
    require(path.resolve() == path and (session/"index.json").resolve() == session/"index.json", "LINK")
    require(read_json(session/"index.json", strict=True)["manifest_sha256"] == digest(path), "MANIFEST_HASH")
    meta = read_json(path, strict=True)
    require(meta["session_id"] == session.name and meta["run_id"] == target, "PROBE_RUN")
    require(meta["source"] == ("fixture" if test_only else "gpu"), "PROBE_SOURCE")
    if test_only:
        require(kind == "initial", "FIXTURE_KIND")
        protocol.validate(meta, read_json(RAYS), test_only=True)
    else:
        protocol.validate(meta, read_json(RAYS))
    require(inventory(folder, ["manifest.json"]) == meta["artifacts"], "ARTIFACT_HASH")
    if meta["source"] == "gpu":
        archive = session/"build"
        require(inventory(archive) == meta["build_files"], "BUILD_HASH")
        evidence.check_identity(meta)
        require(meta["origin_sha"] == B0_ORIGIN and meta["build"] == "MSVC-Release", "PROBE_BUILD")
        require(len(bytes.fromhex(meta["capture_id"])) == 16, "CAPTURE_ID")
        source = read_json(archive/"generated/source.json", strict=True)
        binary = archive/"runtime"/(target+".exe")
        require(source["build_id"] == meta["build_id"] == seal([source["snapshots"], source["inputs"]])
                and digest(binary) == meta["binary"] and meta["build_id"].encode() in binary.read_bytes()
                and digest(archive/"generated/changes.diff") == meta["diff_sha256"], "BUILD_ID")
        require(source["snapshots"] == generate.verify(), "SNAPSHOT_HASH")
        project = (archive/(target+".vcxproj")).read_text(encoding="utf-8-sig")
        require("<ProjectName>"+target+"</ProjectName>" in project and "<Optimization>MaxSpeed" in project
                and {"runtime/glfw3.dll", "runtime/glew32.dll", "CMakeCache.txt", "CMakePresets.json"}
                <= meta["build_files"].keys(), "PROBE_PROJECT")
        for name, checksum in source["inputs"].items():
            require(meta["build_files"]["source/"+name]["sha256"] == checksum, "PROBE_INPUT "+name)
        for file in (RAYS, PROTOCOL, protocol.SPEC_FILE, initial_protocol.SPEC_FILE):
            require(source["inputs"][file.relative_to(ROOT).as_posix()] == digest(file), "CONFIG_HASH")
        for name in (kind+".cpp", "geodesic.comp", "changes.diff"):
            require(digest(archive/"generated"/name) == source["generated"][name], "GENERATED_HASH")
        for name in ("original.comp", "grid.vert", "grid.frag"):
            old = "geodesic.comp" if name == "original.comp" else name
            require(digest(archive/"runtime"/name) == digest(SOURCES["B0"]/old), "STAGED_SHADER")
        require(digest(archive/"source/src/baseline/black_hole.cpp") == source["snapshots"]["src/baseline/black_hole.cpp"]
                and digest(archive/"runtime/geodesic.comp") == source["generated"]["geodesic.comp"],
                "PROBE_SOURCE_HASH")
        glsl = (SOURCES["B0"]/"geodesic.comp").read_text(encoding="utf-8")
        rays = read_json(RAYS, strict=True)
        expected = (initial_generate.euler_shader(glsl, rays, protocol.SPEC) if kind == "euler"
                    else initial_generate.shader(glsl, rays))
        require((archive/"generated/geodesic.comp").read_bytes() == expected.encode(), "PROBE_SHADER")
        for key, value in inspect(folder, archive, source, kind, meta).items():
            require(meta[key] == value, "PROBE_IDENTITY "+key)
    protocol.read_payload(folder/(kind+".csv"), meta)
    return meta, path


def analyze(session, analysis_id, kind="initial", *, test_only=False):
    safe_id(analysis_id)
    meta, manifest = verify(session, kind, test_only=test_only)
    relative = Path(session.name)/analysis_id/kind
    results = Path("results/fixtures" if test_only else "results")
    folder, report = local(Path("inputs")/relative), local(results/relative)
    log = session/"derived"/analysis_id
    require(not report.exists() and not folder.exists() and log.resolve() == log
            and folder == EVALUATION/"inputs"/relative and report == EVALUATION/results/relative,
            "Use a new analysis ID without links")
    log.mkdir(parents=True)
    folder.mkdir(parents=True)
    shutil.copyfile(manifest.parent/(kind+".csv"), folder/(kind+".csv"))
    experiment = dict(raw=meta, raw_manifest=f"benchmarks/results/{session.name}/raw/{meta['run_id']}/manifest.json",
                      manifest_sha256=digest(manifest), analysis_id=analysis_id, **{kind:kind+".csv"},
                      adapter_sha256=digest(Path(__file__)))
    write_json(folder/"experiment.json", dict(experiment, experiment_sha256=seal(experiment)))
    args = [sys.executable, str(EVALUATION/"blackhole_evaluation.py"), kind, "--variant", "B0",
            "--experiment", (folder/"experiment.json").relative_to(EVALUATION).as_posix(),
            "--out", report.relative_to(EVALUATION).as_posix()]
    if test_only:
        args.append("--test-only")
    result = subprocess.run(args, cwd=ROOT, capture_output=True)
    (log/"stdout.log").write_bytes(result.stdout)
    (log/"stderr.log").write_bytes(result.stderr)
    write_json(log/"cli.json", dict(argv=args, exit_code=result.returncode, report=str(report),
                                    inputs=inventory(folder), results=inventory(report)))
    print(result.stdout.decode("utf-8"), end="")
    require(result.returncode in (0, 1), f"INVALID: {log}")
    return result.returncode
