"""One B2 Release identity for both the trace and the manual collector."""
from pathlib import Path, PureWindowsPath
import shutil
import stat
import xml.etree.ElementTree as ET

from b2 import check_snapshot as check_b2
from b2.check_snapshot import HOST, SHADERS
from common.session import HERE, ROOT, digest, hash_bytes, inventory, require
from core import b2
from core.files import PROTOCOL, RAYS
from core.targets import B2_SOURCE, B2_TARGET, FRAME_SCHEMA, GPU_SCOPE

EXE = B2_TARGET + ".exe"
RUNTIME = (EXE, "glew32.dll", "glfw3.dll", *SHADERS)
BIN = Path("bin/Release")/B2_TARGET
PROJECT = B2_TARGET + ".vcxproj"
CONFIGS = (b2.SPEC_FILE, PROTOCOL, HERE/"b0_b1/protocol.json")
SOURCE_FILES = (
    HOST.as_posix(), "CMakeLists.txt", "benchmarks/common/startup.hpp",
    "benchmarks/common/preflight.hpp", "benchmarks/common/gpu.hpp",
    *(config.relative_to(ROOT).as_posix() for config in CONFIGS),
    *((B2_SOURCE/name).as_posix() for name in SHADERS),
)


def safe_path(path):
    """Check before resolving. Junctions and existing hard links are unsafe too."""
    path = path.absolute()
    require(".." not in path.parts, "FRAME_PATH")
    for part in [*reversed(path.parents), path]:
        try:
            attrs = part.lstat()
        except FileNotFoundError:
            break
        require(not stat.S_ISLNK(attrs.st_mode)
                and not getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and (stat.S_ISDIR(attrs.st_mode) or attrs.st_nlink == 1), f"FRAME_LINK {part}")
    return path


def checked_inventory(folder, exclude=()):
    def check_tree(parent):
        for file in parent.iterdir():
            safe_path(file)
            if file.is_dir():
                check_tree(file)
    check_tree(safe_path(folder))
    return inventory(folder, exclude)


def sources(root):
    headers = (root/"benchmarks/common/frame").glob("*.hpp")
    return sorted([*SOURCE_FILES, *(p.relative_to(root).as_posix() for p in headers)])


def frame_id(source):
    # Exactly add_dp5_target's input. Unlike the portable snapshot hashes,
    # these digests bind the actual bytes compiled/staged, including line endings.
    lines = [B2_TARGET]
    for name in sources(source):
        lines.append(f"{name}:{digest(safe_path(source/name))}")
    return hash_bytes(("\n".join(lines)+"\n").encode("utf-8"))


def check_project(project, build_id, host_hash, original_runtime, live_source, *,
                  target=B2_TARGET, variant="B2", source_file=HOST):
    """Check the Release|x64 group, not a matching string in another configuration."""
    cache = safe_path(project/"CMakeCache.txt").read_text(encoding="utf-8-sig")
    fields = dict(line.split("=", 1) for line in cache.splitlines()
                  if "=" in line and not line.startswith(("//", "#")))
    flags = fields["CMAKE_CXX_FLAGS_RELEASE:STRING"].split()
    require(fields["CMAKE_GENERATOR_PLATFORM:INTERNAL"] == "x64"
            and fields["CMAKE_GENERATOR:INTERNAL"] == "Visual Studio 18 2026"
            and "/O2" in flags and "/DNDEBUG" in flags, "FRAME_BUILD")
    # These are paths on the capture machine. Never open them when reading an archive.
    output = PureWindowsPath(fields["CMAKE_CACHEFILE_DIR:INTERNAL"])/"bin/Release"/target
    home = PureWindowsPath(fields["CMAKE_HOME_DIRECTORY:INTERNAL"])
    host = home/source_file
    if live_source is not None:
        require(home == PureWindowsPath(live_source), "FRAME_PROJECT_SOURCE")
    require(output.is_absolute() and output == PureWindowsPath(original_runtime), "FRAME_RUNTIME")
    try:
        xml = ET.parse(safe_path(project/(target+".vcxproj")))
    except ET.ParseError as error:
        raise ValueError("FRAME_RELEASE_PROJECT XML") from error
    compiled = [PureWindowsPath(node.attrib["Include"]) for node in xml.findall(".//{*}ClCompile[@Include]")]
    require(xml.findtext(".//{*}ProjectName") == target and compiled == [host], "FRAME_PROJECT_TARGET")

    def release(tag):
        condition = "'$(Configuration)|$(Platform)'=='Release|x64'"
        matches = [node for node in xml.findall(".//{*}"+tag) if node.get("Condition") == condition]
        require(len(matches) == 1, "FRAME_RELEASE_PROJECT "+tag)
        return matches[0]

    require(release("TargetName").text == target and
            all(PureWindowsPath(release(tag).text) == output for tag in ("OutDir", "LocalDebuggerWorkingDirectory")),
            "FRAME_PROJECT_RUNTIME")
    group = release("ItemDefinitionGroup")
    definitions = group.findtext("{*}ClCompile/{*}PreprocessorDefinitions", "").split(";")
    require(group.findtext("{*}ClCompile/{*}Optimization") == "MaxSpeed"
            and f'BLACK_HOLE_TARGET="{target}"' in definitions
            and f'BLACK_HOLE_VARIANT="{variant}"' in definitions
            and (("BLACK_HOLE_AF" in definitions) == (variant == "development"))
            and f'BLACK_HOLE_REPO="{home.as_posix()}"' in definitions
            and f'BLACK_HOLE_HOST_SHA256="{host_hash}"' in definitions
            and f'BLACK_HOLE_FRAME_ID="{build_id}"' in definitions
            and 'BLACK_HOLE_CONFIG="Release"' in definitions, "FRAME_RELEASE_PROJECT")


def inspect_build(source, project, runtime, *, original_runtime=None):
    """Reject stale or renamed development images before launch and again on offline read."""
    check_b2.verify(source)
    build_id = frame_id(source)
    host_hash = digest(source/HOST)
    if original_runtime is None:
        check_project(project, build_id, host_hash, runtime, live_source=source)
    else:
        check_project(project, build_id, host_hash, original_runtime, live_source=None)
    runtime_hash = {name: digest(safe_path(runtime/name)) for name in RUNTIME}
    image = (runtime/EXE).read_bytes()
    stamp = f"{FRAME_SCHEMA}/{B2_TARGET}/Release/{build_id}".encode()
    require(stamp in image and host_hash.encode() in image and GPU_SCOPE.encode() in image,
            f"FRAME_STALE_EXE rebuild {B2_TARGET} Release")
    for name in SHADERS:
        require(runtime_hash[name] == digest(source/B2_SOURCE/name), "FRAME_STAGE "+name)
    for config in CONFIGS:
        require(digest(source/config.relative_to(ROOT)) == digest(config), "FRAME_CONFIG "+config.name)
    return build_id, runtime_hash


def archive_build(build, archive, inspected):
    """Copy a verified build, then recompute its identity to detect concurrent rebuilds."""
    runtime = build/BIN
    extra = ("CMakePresets.json", "vcpkg.json", RAYS.relative_to(ROOT),
             "src/blackhole-evaluation/core/targets.py", "benchmarks/b2/check_snapshot.py",
             "benchmarks/b2/b2_snapshot.json", "benchmarks/b2/build.py",
             "benchmarks/common/frame/capture.py", "benchmarks/common/frame/seal.py",
             "benchmarks/run.py", "benchmarks/common/session.py", "benchmarks/common/evidence.py",
             "benchmarks/b0_b1/generate.py", "benchmarks/b2/capture.py")
    for name in [*sources(ROOT), *extra]:
        dest = archive/"source"/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(safe_path(ROOT/name), dest)
    for name in ("CMakeCache.txt", PROJECT):
        shutil.copyfile(safe_path(build/name), archive/name)
    (archive/"runtime").mkdir()
    for name in RUNTIME:
        shutil.copyfile(safe_path(runtime/name), archive/"runtime"/name)
    require(inspect_archive(archive, runtime) == inspected, "FRAME_BUILD_CHANGED")


def inspect_archive(archive, original_runtime):
    source = archive/"source"
    snapshot = check_b2.MANIFEST
    require(digest(source/snapshot.relative_to(ROOT)) == digest(snapshot), "B2_ARCHIVED_SNAPSHOT")
    return inspect_build(source, archive, archive/"runtime", original_runtime=original_runtime)
