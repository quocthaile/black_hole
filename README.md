# black_hole

[Hướng dẫn đo B0–B3](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md) · [Scalability Study P1–P5](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#scalability) · [Kết quả đo B0–B2](docs/benckmark/TONG_HOP_KET_QUA_DO_B0_B2.md)


[Phiên bản](#versions) · [Kiểm chứng B2 và đo tay trên Windows](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) · [Đánh giá ngoại tuyến](#evaluation) · [Build](#build)

Chạy `python tools/b3/select_scalability_level.py P4` để xem trước. Thêm `--apply` để chọn mức, rồi cấu hình và build lại `BlackHole3D` Release. Mặc định là P3.

<a id="versions"></a>

## Bốn target mô phỏng

| Mốc / target | Host C++ | EXE trên Windows | Nguồn ba shader ngoài | Chức năng và tình trạng nghiệm thu |
|---|---|---|---|---|
| B0 · `BlackHole3D_baseline` | [src/baseline/black_hole.cpp](src/baseline/black_hole.cpp) | `BlackHole3D_baseline.exe` | [src/baseline/](src/baseline/) | Historical Baseline, dựng lưới mỗi khung, Forward Euler. Snapshot 7 tệp; đối chứng lịch sử, không phải nghiệm chuẩn. |
| B1 · `BlackHole3D_cpu_hotpath` | [src/cpu_hotpath/black_hole.cpp](src/cpu_hotpath/black_hole.cpp) | `BlackHole3D_cpu_hotpath.exe` | [src/cpu_hotpath/](src/cpu_hotpath/) | CPU Hot Path Optimization, cache lưới và vị trí uniform, giữ Euler. Snapshot 4 tệp; [kiểm tra hồi quy](docs/benckmark/B1_verification.md). |
| B2 · `BlackHole3D_fixed_step_dp5` | [src/fixed_step_dp5/black_hole.cpp](src/fixed_step_dp5/black_hole.cpp) | `BlackHole3D_fixed_step_dp5.exe` | [src/fixed_step_dp5/](src/fixed_step_dp5/) | Corrected Fixed-step DP5, A = 000. Chốt 4 tệp; dùng đúng EXE này để kiểm chứng độc lập. Hiệu năng: **CHƯA ĐO – chờ người dùng thực hiện trên Windows**. |
| Phát triển · `BlackHole3D` | [src/black_hole.cpp](src/black_hole.cpp) | `BlackHole3D.exe` | [shaders/](shaders/) | Startup của Visual Studio. Chọn A–F lúc chạy: DP5 cố định hoặc [B3 DP5(4)](docs/design/B3_design.md), dừng sớm và LOD theo chuyển động camera. |

Khi kiểm snapshot B2, chọn **BlackHole3D_fixed_step_dp5**. Khi so tốc độ A–F, thu lại A bằng **BlackHole3D**.
Không dùng EXE phát triển thay thế. Mỗi bản có thư mục chạy, DLL và shader riêng theo cấu hình.
Chỉ sửa host và shader phát triển khi làm B3. Giữ nguyên cả ba snapshot.

## Chạy bản phát triển A–F

Sau khi [build Release](#build), mở PowerShell từ gốc repo. Chọn **một** cấu hình;
bỏ `--config` tương đương A. Giữ nút chuột trái và kéo để đổi góc; lăn chuột để zoom.

```powershell
Push-Location build/msvc-vs2026/bin/Release/BlackHole3D
try {
    & .\BlackHole3D.exe --config F
    if ($LASTEXITCODE) { throw 'Kiểm tra OpenGL và shader trong thư mục EXE' }
} finally { Pop-Location }
```

| Mã | Cờ | Bộ giải | Dừng sớm | LOD khi chuyển động |
|---|---|---|---|---|
| A | `000` | B2 | Tắt | Tắt |
| B | `100` | B3 | Tắt | Tắt |
| C | `010` | B2 | Bật | Tắt |
| D | `110` | B3 | Bật | Tắt |
| E | `011` | B2 | Bật | Bật |
| F | `111` | B3 | Bật | Bật |

CMake và bộ đọc dùng [cùng bảng cờ](src/blackhole-evaluation/configs/development.json).
Cũng có thể thay `--config F` bằng `--adaptiveEnabled 1 --earlyTerminationEnabled 1 --lodEnabled 1`.
Không trộn hai cách; không dùng `001` hoặc `101`. Với `--manual-frame` chỉ truyền đường dẫn
phiên: chương trình đọc cờ từ ticket khớp plan. Ở P3, E/F đổi 200×150 → 100×75 khi camera
thực sự di chuyển, phục hồi ngay khi đứng yên; hiển thị luôn 800×600.

[Kiểm trace và so ảnh](src/blackhole-evaluation/README.md#af) ·
[Đo tay từng lượt](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) ·
[Ghép khối theo ID](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#batch).
Timing, FPS, P99, speedup, profile, workload toàn lượt và tài nguyên: **CHƯA ĐO**.
Không dùng trace hoặc lượt đọc ảnh để tính tốc độ.

<a id="evaluation"></a>

## Kiến trúc B0–B3 và đánh giá

[Chức năng CLI](src/blackhole-evaluation/README.md#commands) · [Thiết kế và công thức](src/blackhole-evaluation/THIET_KE.md) · [Hợp đồng dữ liệu](src/blackhole-evaluation/DU_LIEU.md) · [Quy trình B0/B1](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#replay)

Sơ đồ tổng quan cho người chạy thí nghiệm: tách nguồn thu trước khi đối chiếu từng phiên với dữ liệu gốc.

```mermaid
flowchart TD
    accTitle: Đường thu và đánh giá Black Hole
    accDescr: B0 và B1 dùng replay. Snapshot B2 và bản phát triển có trace riêng. Chỉ bản phát triển dùng cho so sánh A đến F.
    LEGACY["B0 và B1"] --> REPLAY["Replay và probe lịch sử"]
    SNAP["Snapshot B2"] --> B2TRACE["Trace tại h và h/2"]
    SNAP --> MANUAL["F8/F9: timing, profile hoặc workload"]
    DEV["BlackHole3D A–F"] --> MANUAL
    DEV --> DIAG["Trace từng lần thử hoặc ảnh và bản đồ giao"]
    DIAG --> RAW["Dữ liệu gốc và manifest"]
    REPLAY --> RAW
    B2TRACE --> RAW
    MANUAL --> RAW
    RAW --> CHECK["Adapter kiểm nguồn và bản dựng"]
    CHECK --> EVAL["blackhole-evaluation ngoại tuyến"]
    R0["R0: giải tích và DOP853 FP64"] --> EVAL
    EVAL --> REPORT["Báo cáo từng phiên và batch theo ID"]
```

Python không nằm trong vòng lặp render. Có thể phân tích lại cùng raw đã đóng bằng ID phân tích mới.
[Trace B2](src/blackhole-evaluation/README.md#b2) đối chiếu ba tia và năm ca sự kiện ở từng mức bước;
`b2_lock.json` ghi quyết định chọn h, **không** khóa nguồn hay xác nhận hiệu năng.
[Initial](src/blackhole-evaluation/README.md#initial) chỉ kiểm điều kiện đầu B0; [Euler](src/blackhole-evaluation/README.md#euler)
đối chiếu cả RHS cũ và R0. Khớp ảnh B0/B1 không chứng minh nghiệm đúng.

## Ranh giới phép đo B2

```mermaid
flowchart TD
    MODE{"Mỗi phiên chọn đúng một chế độ"}
    MODE --> T0["Timing · bắt đầu CPU ngay trước glClearColor"]
    T0 --> T1["glClearColor, glClear, vật thể, generateGrid, ma trận"]
    T1 --> T2["drawGrid, viewport, dispatchCompute, drawFullScreenQuad"]
    T2 --> T3["glfwSwapBuffers rồi glfwPollEvents"]
    T3 --> T4["Dừng CPU ngay sau poll · không có query"]
    MODE --> P0["Profile · clear, vật thể, generateGrid, ma trận"]
    P0 --> G["drawGrid · program, uniform, VAO, blend và depth"]
    G --> G1["Timestamp 0 → glDrawElements → timestamp 1"]
    G1 --> D["Viewport, dispatchCompute · program, UBO và bind image"]
    D --> D1["Timestamp 2 → glDispatchCompute → timestamp 3"]
    D1 --> D2["glMemoryBarrier"]
    D2 --> Q["drawFullScreenQuad · texture, program và VAO"]
    Q --> Q1["Timestamp 4 → glDrawArrays → timestamp 5"]
    Q1 --> P1["Swap, poll và kiểm query cũ"]
    MODE --> W0["Workload riêng · đếm tia và bước, không có query"]
```

Với `gpu_scope=gl_command_v1`, mỗi cặp chỉ bao một lệnh ở trên. Đồng hồ CPU của profile
bọc **toàn hàm**, gồm cả chi phí phát query. GPU có thể phải đợi phụ thuộc và chịu ảnh hưởng
của lịch thực thi. Không cộng CPU với GPU và không suy FPS từ profile. B0/B1 cũng dùng phạm vi
này trong bản đo mới nhưng ghép cặp replay, không so trực tiếp tốc độ với B2 đo tay.
Xem [cách kiểm từng timestamp](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#queries).

<a id="checking-b0-and-b1"></a>

## Nguồn gốc và kiểm tra các snapshot

B0 lưu đủ bảy tệp của [repo](https://github.com/quocthaile/black_hole) tại
[`dc263bb5a1b72f5a24190d2e38b84b5c8fe9a317`](https://github.com/quocthaile/black_hole/tree/dc263bb5a1b72f5a24190d2e38b84b5c8fe9a317).
[Công cụ và manifest M0](https://github.com/quocthaile/black_hole/tree/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks)
chỉ dùng cho PresentMon lịch sử. `rk4Step()` trong shader B0 và B1 là một bước Forward Euler;
bản CPU lưu trữ dùng RK4. Xem [kiến trúc](docs/design/baseline_architecture.md)
và [kiểm toán số học](docs/design/baseline_numerical_audit.md).

Từ gốc repo với Python 3.12 đã [cài thư viện](src/blackhole-evaluation/README.md),
chạy riêng từng kiểm tra sau. Hai lệnh đầu chỉ kiểm tra, không cập nhật giá trị chuẩn.
B0/B1 cần Git có [commit snapshot](benchmarks/b0_b1/protocol.json).
B2 lấy nguồn từ [21fb040](https://github.com/quocthaile/black_hole/tree/21fb040a204ef1fa14001efab0985b4d469171ee)
rồi tách target và đổi vị trí timestamp. [Bộ kiểm B2](benchmarks/b2/check_snapshot.py) yêu cầu
đúng tên và SHA-256 của bốn tệp sau chuẩn hóa CRLF thành LF theo [manifest](benchmarks/b2/b2_snapshot.json).

```powershell
python benchmarks/b0_b1/generate.py --check
if ($LASTEXITCODE) { throw 'B0/B1' }
python benchmarks/b2/check_snapshot.py --check
if ($LASTEXITCODE) { throw 'B2' }
python src/blackhole-evaluation/blackhole_evaluation.py cpu
if ($LASTEXITCODE) { throw 'cpu' }
python src/blackhole-evaluation/blackhole_evaluation.py reference
if ($LASTEXITCODE) { throw 'reference' }
```

`cpu` chỉ đọc hồi quy; `reference` không đo GPU. `compare --test-only` và `demo` không cung cấp bằng chứng renderer.

## Build

[Quy trình build](docs/architecture/build-workflow.md) dùng CMake ≥ 4.2, C++20, GLFW, GLEW, GLM
và OpenGL ≥ 4.3. Các tệp CPU và 2D lưu trữ không phải target. MSVC dùng `/utf-8`.
Trong VS Code, dùng CMake Tools chọn preset `msvc-vs2026` và `MSVC-Release` rồi build
target cần kiểm tra hoặc toàn bộ. Với PowerShell độc lập trên Windows x64, cần Visual Studio 2026
có C++ và `VCPKG_ROOT` trỏ đến bản cài vcpkg:

```powershell
cmake --preset msvc-vs2026
if ($LASTEXITCODE) { throw 'Configure' }
cmake --build --preset MSVC-Release
if ($LASTEXITCODE) { throw 'Build' }
```

Mặc định `BLACK_HOLE_B1_BENCHMARK=OFF` có đủ bốn target. Bật `ON` để thêm chín bản đo
B0/B1 và hai probe `B0_initial`, `B0_euler` trong cây build. Đây không phải điều kiện thu B2.
[Xem hướng dẫn Windows](docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#build) để build từng target và kiểm mã sinh
mà không chạy replay.

Với Ninja trong shell có compiler và vcpkg:

```powershell
cmake -S . -B build-ninja -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_TOOLCHAIN_FILE="$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake"
cmake --build build-ninja --target BlackHole3D BlackHole3D_baseline BlackHole3D_cpu_hotpath BlackHole3D_fixed_step_dp5
```

Trên Debian/Ubuntu cần cả CMake config cho các thư viện, kể cả `GLEWConfig.cmake`:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
```

<a id="executables-and-runtime-assets"></a>

### Thư mục chạy

Mỗi target có đường dẫn `<build>/bin/<configuration>/<target>/`. Nếu generator một cấu hình
không đặt `CMAKE_BUILD_TYPE` thì bỏ đoạn cấu hình. CMake dùng `copy_if_different` để cập nhật
`geodesic.comp`, `grid.vert` và `grid.frag` cả khi chỉ đổi shader. Hai shader quad nhúng trong C++.
**Chạy từ thư mục EXE của chính target** để đọc đúng shader theo tên tương đối;
Visual Studio đã đặt `VS_DEBUGGER_WORKING_DIRECTORY` tương ứng.

Để tự kiểm tra tương tác B2 sau khi build preset trên Windows:

```powershell
Push-Location build/msvc-vs2026/bin/Release/BlackHole3D_fixed_step_dp5
try { .\BlackHole3D_fixed_step_dp5.exe } finally { Pop-Location }
```

Với target khác, thay cả tên thư mục cuối và EXE theo bảng. Với Ninja dùng `build-ninja`,
với Linux dùng `build` và bỏ đuôi `.exe`. Kiểm cửa sổ, phiên bản OpenGL và lỗi nạp,
biên dịch hoặc liên kết shader. Build thành công không xác nhận đồ họa, độ đúng số học hay tốc độ.
