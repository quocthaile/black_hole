# black_hole

[Phiên bản mô phỏng](#versions) · [Công cụ đánh giá](#evaluation) · [Hướng dẫn Collector](docs/benckmark/HUONG_DAN_BENCHMARK_B1.md) · [Build](#build)

<a id="versions"></a>

## Các phiên bản mô phỏng Black Hole (B0–B3)

| Mốc | Tên chính thức | Mục tiêu hoặc thay đổi | Trạng thái | Bằng chứng trong repo |
|---|---|---|---|---|
| B0 | Historical Baseline | Giữ renderer lịch sử, dựng lại lưới mỗi khung; GPU dùng Forward Euler | Snapshot khóa | [Mã B0](src/baseline/black_hole.cpp) · [shader](src/baseline/geodesic.comp) |
| B1 | CPU Hot Path Optimization | Tái sử dụng lưới và vị trí uniform, giữ shader Euler | Snapshot khóa, có kiểm tra hồi quy | [Mã B1](src/cpu_hotpath/black_hole.cpp) · [nhật ký](docs/benckmark/B1_verification.md) |
| B2 | Corrected Fixed-step DP5 | Sửa điều kiện đầu và dùng bước cố định DP5 | Đã tích hợp vào `BlackHole3D`, cấu hình A (000) | [Thu trace và kiểm định B2](src/blackhole-evaluation/README.md#b2) · [Data Protocol](src/blackhole-evaluation/DU_LIEU.md#b2) |
| B3 | Adaptive Geodesic Marching | Điều khiển bước theo ước lượng sai số cục bộ | Yêu cầu nghiên cứu; chưa tích hợp | [H-02](docs/architecture/AGENT_REQUIREMENTS.md#h-02-adaptive-geodesic-marching) |

<a id="evaluation"></a>

## `blackhole-evaluation` — Chương trình kiểm thử và đánh giá mô phỏng Black Hole

[Hướng dẫn và bảng chức năng](src/blackhole-evaluation/README.md#commands) · [Thiết kế và công thức](src/blackhole-evaluation/THIET_KE.md) · [Data Protocol](src/blackhole-evaluation/DU_LIEU.md)

`blackhole-evaluation` là chương trình Python chạy ngoại tuyến, không phải một mốc mô phỏng.
Nó tự tạo nghiệm giải tích và nghiệm số DOP853 FP64 từ điều kiện đầu, hoặc phân tích tệp đã đóng
do C++ Collector thu khi renderer chạy. Python không nằm trong vòng lặp render.
Mỗi kết luận gắn với phiên bản, bộ ca, cấu hình, ngưỡng và nguồn dữ liệu cụ thể.
Có thể kiểm tra và phân tích lại cùng raw mà không chạy lại renderer.

```mermaid
flowchart TD
    A["Điều kiện đầu và bộ ca"] --> B["B0 hoặc B1 theo thí nghiệm"]
    B --> C["C++ Collector"]
    C --> D["Raw và manifest"]
    D --> E["Adapter và Data Protocol"]
    subgraph Eval["blackhole-evaluation"]
        F["Giải tích và DOP853 FP64"] --> K{"Tự kiểm tra nghiệm chuẩn"}
        K -->|Đạt| G["Vật lý tại λ = 0 hoặc checkpoint có sẵn"]
        H["Kiểm tra dữ liệu"] --> G
        H --> I["Hồi quy và hiệu năng B0/B1"]
        G --> J["Báo cáo theo phép thử"]
        I --> J
        K --> J
    end
    A --> F
    E --> H
    L["BlackHole3D · B2, trace h và h/2"] --> D
```

Từ gốc repo, dùng Python 3.12 với [dependencies](src/blackhole-evaluation/requirements.txt).
Lệnh `cpu` chỉ cần thư viện chuẩn; `reference` không cần GPU.

```powershell
python src/blackhole-evaluation/blackhole_evaluation.py cpu
if ($LASTEXITCODE) { throw 'cpu' }
python src/blackhole-evaluation/blackhole_evaluation.py reference
if ($LASTEXITCODE) { throw 'reference' }
```

- [Thu và phân tích B0](src/blackhole-evaluation/README.md#initial) tại λ = 0: kiểm tra điều kiện null và so cùng tia vật lý ngay sau `initRay()`. Không đo sai số tích lũy.
- [Benchmark B0/B1](docs/benckmark/B1_performance_validation.md#9-quy-trình-powershell): kiểm lưới, ma trận và ảnh. Chỉ công bố tốc độ theo từng phạm vi đủ điều kiện. Đầu ra khớp không chứng minh nghiệm đúng.
- [Đo tay toàn khung B2/A và giao thức cho B3](docs/benckmark/HUONG_DAN_DO_TAY_B2_B3.md) hướng dẫn chuẩn bị một phiên, dùng F8/F9 trong `BlackHole3D`, xem CSV, HTML và tổng hợp các lượt tự chọn. **CHƯA ĐO – chờ người dùng thực hiện trên Windows**.
- [Trace Euler B0](src/blackhole-evaluation/README.md#euler) lưu bước 0 và từng bước GPU. Trên 83 mốc λ, `euler` so với DOP853 giải RHS lịch sử và với R0. [Đợt đo](src/blackhole-evaluation/README.md#batch) chỉ tổng hợp phiên có raw đã xác minh.
- [B2](src/blackhole-evaluation/README.md#b2) kiểm 83 mốc GPU và năm ca sự kiện ở mỗi mức bước. `b2_lock.json` ghi h sau khi cả hai mức đạt. Timing và các cấu hình B–F chưa được đánh giá ở đây.
- CLI không đối số chỉ in trợ giúp. `compare --test-only` thử bộ đọc B2/B3 bằng CSV rời. `demo` minh họa bằng hồ sơ lịch sử và nghiệm CPU.

Mặc định `BLACK_HOLE_B1_BENCHMARK=OFF`. Khi bật, CMake sinh chín target đo B0/B1 và hai target thu riêng `B0_initial`, `B0_euler` trong cây build. `BlackHole3D` giữ cache lưới B1 và có sẵn chế độ thu B2 ở cả hai cấu hình build. [Runner](benchmarks/b1/run.py) lưu phiên tách biệt trong `benchmarks/results/`. Adapter tạo hồ sơ và dashboard theo ID mới.

## Source layout and baseline provenance

```text
CMakeLists.txt
README.md
vcpkg.json
src/
  blackhole-evaluation/
    blackhole_evaluation.py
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
`src/cpu_hotpath/` unchanged when developing B2. Edit `src/black_hole.cpp`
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
development shaders, which changed for B2.

In both snapshots, the GPU function `rk4Step()` performs one Forward Euler
update. The archived CPU file uses four-stage RK4. See the historical
[architecture](docs/design/baseline_architecture.md) and
[numerical audit](docs/design/baseline_numerical_audit.md) for limitations.

## Build

The [build workflow](docs/architecture/build-workflow.md) uses CMake 4.2+, C++20, GLFW, GLEW, GLM and OpenGL.
The 3D runtime requires OpenGL 4.3 with compute shaders. The 2D and CPU reference
files are archived sources without build targets. MSVC builds use `/utf-8`
to preserve original Unicode identifiers.

From the root of this B2 checkout, use PowerShell with Visual Studio 2026 and set `VCPKG_ROOT` to your vcpkg installation.

```powershell
git rev-parse HEAD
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
