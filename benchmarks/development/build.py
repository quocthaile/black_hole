"""Bind development captures to the actual Release build and staged shaders.

Input: MSVC build tree and source checkout, or archived source/project/runtime.
Output: validated build ID, runtime hashes and (on capture) a private build copy.
Example: python benchmarks/run.py af --build build/af-release --config A --session benchmarks/results/af-a
"""
from pathlib import Path
import shutil

from b2.build import CONFIGS, SHADERS, check_project, safe_path
from common.session import ROOT, digest, hash_bytes, require
from core.development import config as af_config
from core.files import RAYS
from core.targets import GPU_SCOPE

TARGET = af_config.TARGET
HOST = Path("src/black_hole.cpp")
EXE = TARGET + ".exe"
BIN = Path("bin/Release") / TARGET
PROJECT = TARGET + ".vcxproj"
RUNTIME = (EXE, "glew32.dll", "glfw3.dll", *SHADERS)
INPUTS = (*CONFIGS, RAYS, af_config.SPEC_FILE)


def sources(root):
    """Mirror add_dp5_target byte for byte; new shared headers also invalidate old EXEs."""
    files = [HOST.as_posix(), "src/development_settings.hpp.in", "CMakeLists.txt", "CMakePresets.json", "vcpkg.json",
             "benchmarks/common/startup.hpp", "benchmarks/common/preflight.hpp", "benchmarks/common/gpu.hpp"]
    files.extend("shaders/" + name for name in SHADERS)
    files.extend(config.relative_to(ROOT).as_posix() for config in INPUTS)
    files.extend(path.relative_to(root).as_posix() for path in (root/"benchmarks/common/frame").glob("*.hpp"))
    return sorted(files)


def frame_id(source):
    lines = [TARGET]
    for name in sources(source):
        lines.append(f"{name}:{digest(safe_path(source/name))}")
    return hash_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def inspect_build(source, project, runtime, *, original_runtime=None):
    """Reject a stale identity before launch and repeat the check on archived bytes."""
    build_id = frame_id(source)
    host_hash = digest(source/HOST)
    check_project(project, build_id, host_hash, original_runtime or runtime,
                  source if original_runtime is None else None,
                  target=TARGET, variant=af_config.VARIANT, source_file=HOST)
    hashes = {name: digest(safe_path(runtime/name)) for name in RUNTIME}
    image = (runtime/EXE).read_bytes()
    stamp = f"{af_config.FRAME_SCHEMA}/{TARGET}/Release/{build_id}".encode()
    require(stamp in image and host_hash.encode() in image and GPU_SCOPE.encode() in image,
            "AF_STALE_EXE rebuild BlackHole3D Release")
    for name in SHADERS:
        require(hashes[name] == digest(source/"shaders"/name), "AF_STAGE " + name)
    for config in INPUTS:
        require(digest(source/config.relative_to(ROOT)) == digest(config), "AF_CONFIG " + config.name)
    return build_id, hashes


def inspect_archive(archive, original_runtime):
    return inspect_build(archive/"source", archive, archive/"runtime", original_runtime=original_runtime)


def archive_build(build, archive, inspected):
    """Copy only the inputs of this target, never a private signing key or unrelated raw data."""
    runtime = build/BIN
    extra = ["src/blackhole-evaluation/core/targets.py", "src/blackhole-evaluation/core/development/config.py"]
    extra.extend([
        "benchmarks/development/build.py",
        "benchmarks/development/capture.py",
        "benchmarks/b2/build.py",
        "benchmarks/common/session.py",
        "benchmarks/common/evidence.py",
        "benchmarks/common/frame/capture.py",
        "benchmarks/common/frame/seal.py",
        "benchmarks/b0_b1/generate.py",
        "benchmarks/run.py",
    ])
    for name in [*sources(ROOT), *extra]:
        dest = archive/"source"/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(safe_path(ROOT/name), dest)
    for name in ("CMakeCache.txt", PROJECT):
        shutil.copyfile(safe_path(build/name), archive/name)
    (archive/"runtime").mkdir()
    for name in RUNTIME:
        shutil.copyfile(safe_path(runtime/name), archive/"runtime"/name)
    require(inspect_archive(archive, runtime) == inspected, "AF_BUILD_CHANGED")
