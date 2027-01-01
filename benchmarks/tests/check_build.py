"""Opt-in MSVC build regression (CMake target b2_build_check). No renderer is launched."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from b2 import build as b2
from development import build as af_build
from b2 import check_snapshot as check_b2
from common.session import ROOT, digest, require


def copy_sources(root):
    # No Git metadata, sessions, keys, binaries, or build products in the source copy.
    files = [*b2.sources(ROOT), "CMakePresets.json", "vcpkg.json", "src/black_hole.cpp",
             "src/development_settings.hpp.in", "src/blackhole-evaluation/configs/development.json",
             "src/blackhole-evaluation/configs/rays.json",
             *("shaders/"+name for name in b2.SHADERS)]
    for variant in ("baseline", "cpu_hotpath"):
        files.extend("src/"+variant+"/"+name for name in ("black_hole.cpp", *b2.SHADERS))
    for name in files:
        (root/name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/name, root/name)


def check_build(cmake, source):
    build = source/"out"
    copy_sources(source)

    def run(*args):
        subprocess.run([cmake, *args], cwd=source, check=True)

    run("--preset", "msvc-vs2026", "-B", build, "-DBLACK_HOLE_B1_BENCHMARK=OFF")
    require(not (build/"B0_profile.vcxproj").exists(), "OFF included B0_profile")
    run("--build", build, "--config", "Release")
    runtime = build/b2.BIN
    dev = build/"bin/Release/BlackHole3D"
    initial = b2.inspect_build(source, build, runtime)
    for target in ("BlackHole3D_baseline", "BlackHole3D_cpu_hotpath", "BlackHole3D"):
        folder = build/"bin/Release"/target
        for file in (target+".exe", *b2.RUNTIME[1:]):
            require((folder/file).is_file(), f"Missing {target}/{file}")

    # Keep the EXE, change one development parameter, and reconfigure only.
    # The new project identity must not make the previous binary acceptable.
    spec = source / af_build.af_config.SPEC_FILE.relative_to(ROOT)
    original = spec.read_bytes()
    budget = af_build.af_config.SPEC["maxAttempts"]
    token = f'"maxAttempts": {budget}'.encode()
    require(original.count(token) == 1, "Missing development test parameter")
    spec.write_bytes(original.replace(token, f'"maxAttempts": {budget + 1}'.encode()))
    run("-S", source, "-B", build)
    try:
        af_build.inspect_build(source, build, dev)
    except ValueError as error:
        require("AF_STALE_EXE" in str(error), str(error))
    else:
        raise AssertionError("Old EXE accepted with changed maxAttempts")
    spec.write_bytes(original)
    run("--build", build, "--config", "Release", "--target", "BlackHole3D")

    # Change only the development shader. Both the staged bytes and the
    # development image identity should change; B2 must remain untouched.
    dev_image = digest(dev/"BlackHole3D.exe")
    initial_af = af_build.inspect_build(source, build, dev)
    shader = source/"shaders/geodesic.comp"
    with shader.open("ab") as output:
        output.write(b"\n// development shader only\n")
    try:
        af_build.inspect_build(source, build, dev)
    except ValueError as error:
        require("FRAME_RELEASE_PROJECT" in str(error), str(error))
    else:
        raise AssertionError("Stale development build accepted")
    run("--build", build, "--config", "Release", "--target", "BlackHole3D", b2.B2_TARGET)
    require(digest(dev/shader.name) == digest(shader) and digest(dev/"BlackHole3D.exe") != dev_image,
            "Development target did not refresh")
    check_b2.verify(source)
    require(b2.inspect_build(source, build, runtime) == initial, "B2 changed with development shader")
    require(af_build.inspect_build(source, build, dev)[0] != initial_af[0], "Stale development identity")

    # Exercise the inverse mistakes too. Never alter the real runtime or a source snapshot.
    for name in (af_build.EXE, shader.name, "grid.vert"):
        path = dev/name
        saved = path.read_bytes()
        try:
            if name == "grid.vert":
                path.unlink()
            else:
                shutil.copyfile(runtime/(b2.EXE if name == af_build.EXE else name), path)
            af_build.inspect_build(source, build, dev)
        except FileNotFoundError:
            require(name == "grid.vert", "Unexpected missing input")
        except ValueError as error:
            expected = "AF_STALE_EXE" if name == af_build.EXE else "AF_STAGE"
            require(expected in str(error), str(error))
        else:
            raise AssertionError(f"Accepted invalid development artifact: {name}")
        finally:
            path.write_bytes(saved)

    # Feed real files to the same validator used by b2 and frame-prepare.
    # Restore the temporary output after each negative case.
    for original, wrong, reason in (
        (runtime/b2.EXE, dev/"BlackHole3D.exe", "FRAME_STALE_EXE"),
        (build/b2.PROJECT, build/"BlackHole3D.vcxproj", "FRAME_PROJECT_TARGET"),
        (runtime/shader.name, dev/shader.name, "FRAME_STAGE"),
    ):
        saved = original.read_bytes()
        try:
            shutil.copyfile(wrong, original)
            b2.inspect_build(source, build, runtime)
        except ValueError as error:
            require(reason in str(error), str(error))
        else:
            raise AssertionError(f"Accepted {wrong}")
        finally:
            original.write_bytes(saved)
    try:
        b2.inspect_build(source, build, dev)
    except ValueError as error:
        require("FRAME_RUNTIME" in str(error), str(error))
    else:
        raise AssertionError("Accepted development runtime")
    print("B2 build check OK: clean OFF, incremental isolation, wrong artifacts rejected")


if __name__ == "__main__":
    # Keep the temporary copy in the build tree. MSBuild warns that %TEMP%
    # is not reliable for incremental builds (MSB8029).
    with TemporaryDirectory(prefix="b2-", dir=Path.cwd()) as tmp:
        check_build(sys.argv[1], Path(tmp).resolve())
