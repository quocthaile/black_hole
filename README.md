# black_hole

This branch preserves B0 and the B1 CPU hot path in separate executables.
The development target starts from B1 and still uses Forward Euler.
[Design notes for B1](docs/design/B1_design.md) record the earlier fixed-step
Dormand–Prince implementation, its test cases and the changes needed to reuse it.

## B1 measurement and validation

Use the [PowerShell workflow](docs/B1_performance_validation.md#9-quy-trình-powershell)
to build the nine optional targets, validate both snapshots and export each
scene to [src/r0/](src/r0/README.md). The default build keeps
`BLACK_HOLE_B1_BENCHMARK=OFF`. Only the opt-in build needs Python 3.10+.
The benchmark uses B1 for the CPU hot path snapshot.

The runner records raw evidence in `benchmarks/results/<session_id>/`.
The R0 adapter verifies the files, invokes the CLI and builds dashboards
without manual CSV editing. Main timing requires a valid gate and driver
evidence. Check CPU and frame eligibility separately.

## Source layout and baseline provenance

```text
CMakeLists.txt
README.md
vcpkg.json
src/
  black_hole.cpp
  cpu_hotpath/
    black_hole.cpp
    geodesic.comp
    grid.vert
    grid.frag
  baseline/
    black_hole.cpp
    2D_lensing.cpp
    CPU-geodesic.cpp
    ray_tracing.cpp
    geodesic.comp
    grid.vert
    grid.frag
shaders/
  geodesic.comp
  grid.vert
  grid.frag
```

The baseline is preserved from [quocthaile/black_hole](https://github.com/quocthaile/black_hole)
at commit [`dc263bb5a1b72f5a24190d2e38b84b5c8fe9a317`](https://github.com/quocthaile/black_hole/tree/dc263bb5a1b72f5a24190d2e38b84b5c8fe9a317),
the original revision used for the B0 snapshot. All seven files in
`src/baseline/` retain the original contents. Keep this directory and
`src/cpu_hotpath/` unchanged when developing B1. Edit `src/black_hole.cpp`
and `shaders/` for the development target.

## Checking B0 and B1

Compare both preserved directories with the B1 commit before the M0 cleanup.
Run this in a checkout containing that commit. Git reports differences with
exit code 1 and returns 0 for identical tracked contents.

```powershell
git diff --exit-code d1965d089ac594fa4c3d28a0450354c33515624c -- src/baseline src/cpu_hotpath
git ls-files --others --exclude-standard -- src/baseline src/cpu_hotpath
```

The second command lists any additional untracked, non-ignored files.
The [archived M0 tools and manifest](https://github.com/quocthaile/black_hole/tree/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks)
remain available for reproducing historical PresentMon captures. They are
independent of the CMake targets. The old integrity check also locked the
development shaders, which need to change for B1.

In both snapshots, the GPU function `rk4Step()` performs one Forward Euler
update. The archived CPU file uses four-stage RK4. See the historical
[architecture](docs/baseline_architecture.md) and
[numerical audit](docs/baseline_numerical_audit.md) for limitations.

## Build

The [build workflow](docs/build-workflow.md) uses CMake 4.2+, C++20, GLFW, GLEW, GLM and OpenGL.
The 3D runtime requires OpenGL 4.3 with compute shaders. The 2D and CPU reference
files are archived sources without build targets. MSVC builds use `/utf-8`
to preserve original Unicode identifiers.

Use PowerShell with Visual Studio 2026 and set `VCPKG_ROOT` to your vcpkg installation.

```powershell
git clone --branch research/bottleneck-corrected https://github.com/quocthaile/black_hole.git
cd black_hole
$env:VCPKG_ROOT = 'C:/vcpkg'
cmake --preset msvc-vs2026
cmake --build --preset MSVC-Release
```

The preset selects Visual Studio 18 2026 x64 and installs the manifest dependencies.
To build a single executable, choose one of these commands.

```powershell
cmake --build --preset MSVC-Release --target BlackHole3D
cmake --build --preset MSVC-Release --target BlackHole3D_baseline
cmake --build --preset MSVC-Release --target BlackHole3D_cpu_hotpath
```

For a single-configuration generator, run from a compiler-enabled shell (such as
Developer PowerShell for Visual Studio on Windows):

```powershell
cmake -S . -B build-ninja -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_TOOLCHAIN_FILE="$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake"
cmake --build build-ninja --target BlackHole3D BlackHole3D_baseline BlackHole3D_cpu_hotpath
```

On Debian/Ubuntu, use a CMake 4.2+ installation and packages providing the
CMake config files required by `find_package`, including `GLEWConfig.cmake`.

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
```

## Executables and runtime assets

| Target | Source | Shader source |
| --- | --- | --- |
| `BlackHole3D` | `src/black_hole.cpp` | `shaders/` |
| `BlackHole3D_baseline` | `src/baseline/black_hole.cpp` | `src/baseline/` |
| `BlackHole3D_cpu_hotpath` | `src/cpu_hotpath/black_hole.cpp` | `src/cpu_hotpath/` |

Every target links dependencies independently. Executables are placed in
`<build>/bin/<configuration>/<target>/`, including for single-configuration builds
with `CMAKE_BUILD_TYPE` set. If that setting is empty, the configuration segment is
omitted. Each 3D target stages its own three shaders beside its executable using
`copy_if_different` in a target-specific `<target>_shaders` dependency. This
refreshes shaders on builds where only shader files changed and no relink occurs.
All three targets use separate runtime directories.

Shader loading still uses the original relative filenames. **Run each executable
with its own executable directory as the working directory.** Generated Visual Studio
projects set `VS_DEBUGGER_WORKING_DIRECTORY` accordingly. For other IDE/debug launch
configurations, set the working directory explicitly to the same directory.

Run and smoke-test all three 3D variants in PowerShell (close each window to continue):

```powershell
Push-Location build/msvc-vs2026/bin/Release/BlackHole3D
try { ./BlackHole3D.exe } finally { Pop-Location }
Push-Location build/msvc-vs2026/bin/Release/BlackHole3D_baseline
try { ./BlackHole3D_baseline.exe } finally { Pop-Location }
Push-Location build/msvc-vs2026/bin/Release/BlackHole3D_cpu_hotpath
try { ./BlackHole3D_cpu_hotpath.exe } finally { Pop-Location }
```

For Ninja, replace `build/msvc-vs2026` with `build-ninja`. For the Linux example,
use `build` and omit `.exe`.
Check all three 3D windows render and that their consoles show an OpenGL version without
file-loading, shader-compilation, or shader-link errors. Building successfully alone
does not validate graphics runtime behavior or numerical accuracy.
