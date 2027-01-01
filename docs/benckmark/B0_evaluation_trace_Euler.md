# B0 · Thay đổi trong blackhole-evaluation và cách kiểm tra lại trace Euler

**Ngày 29/12/2026 · Windows x64 · Nhánh `research/bottleneck-corrected`**

Đợt `b0-verified` có dữ liệu hợp lệ nhưng **B0 không đạt kiểm tra vật lý**. Cả 30.003 mẫu đã lệch điều kiện null ngay sau `initRay()`. Trên ba tia chuẩn, sai lệch vị trí so với R0 lớn hơn nhiều so với sai lệch khi giữ nguyên phương trình và trạng thái đầu của B0. Vì vậy, chỉ nhìn sai lệch so với R0 sẽ không cho biết riêng ảnh hưởng của Forward Euler.

| Mục đích | Cách thực hiện |
|---|---|
| Kiểm tra ngay các số đã báo cáo trên máy này | Chạy [§3](#offline) với đợt đã lưu. Không cần GPU hoặc build mới. |
| Kiểm tra mã và 11 tệp snapshot | Chạy [§4](#tests). |
| Thu lại bằng GPU trên máy này hoặc máy khác | Chạy [§5](#capture) với ID phiên mới. |

## 1. Những gì đã thay đổi

Phạm vi theo `.vs/Doi_chieu_Black_Hole_B0-B3_1dff779.md`, §1, §2 và gói 1 ở §3. Trước thay đổi, `B0_initial` chỉ ghi trạng thái tại λ = 0. Hàm [`rk4Step()` của B0](../../src/baseline/geodesic.comp#L83-L110) gọi `geodesicRHS()` một lần rồi cập nhật trực tiếp bằng Forward Euler. Tên hàm được giữ nguyên.

| Thành phần | Thay đổi và ý nghĩa |
|---|---|
| [CMake](../../benchmarks/targets.cmake#L10-L72) | Thêm `targets.cmake` vào `DEPENDS` của lệnh sinh `measured.cpp` và `source.json` cho B0/B1 vì [`generate.products()`](../../benchmarks/b0_b1/generate.py#L225-L240) dùng tệp này để tính `build_id`. Thêm `B0_euler` với thư mục runtime riêng. Ba target sản phẩm và hai cây `src/baseline/`, `src/cpu_hotpath/` giữ nguyên. |
| [Generator](../../benchmarks/b0/generate.py#L71-L101) và [Collector](../../benchmarks/b0/euler/capture.hpp#L1-L38) | Sinh C++ và GLSL trong cây build. Giữ nguyên `initRay`, `geodesicRHS` và `rk4Step`. Ghi bước 0 và từng bước GPU của `radial`, `circle`, `inclined` vào SSBO. Phép đo này bỏ qua giao với đĩa và vật thể. |
| [Kiểm tra phiên](../../benchmarks/b0/capture.py#L132-L186) và [kiểm nguồn](../../src/blackhole-evaluation/core/provenance.py#L26-L139) | Đối chiếu `capture_id`, cấu hình Release, máy, driver, SHA, EXE, shader thực nạp, manifest và hash của raw. `batch` chỉ nhận các phiên được chọn và phát hiện một lần thu bị nhập lại qua nhiều ID phân tích. |
| [CLI](../../src/blackhole-evaluation/blackhole_evaluation.py#L24-L55) | Không có đối số chỉ in trợ giúp. `demo` phải được gọi rõ ràng. `compare` với CSV rời và `benchmark` với hồ sơ cũ chỉ dùng cho `--test-only` trong `results/fixtures/`. |
| [Bộ đọc Euler](../../src/blackhole-evaluation/core/euler_protocol.py#L27) và [phân tích](../../src/blackhole-evaluation/core/euler.py#L62-L119) | Kiểm thứ tự, bước, miền giá trị, nhãn kết thúc và độ phủ. Xuất sai lệch từng mốc trong `euler_errors.csv` và cực đại theo tia trong `euler_summary.csv`. |

```mermaid
flowchart LR
    A["B0_initial · GPU"] --> B["initial.csv · λ = 0"]
    B --> C["Tái hiện B0 và kiểm tra null"]
    D["B0_euler · GPU"] --> E["euler.csv · từng bước"]
    E --> F["Nội suy tại 83 mốc λ"]
    E -->|"Bước 0 đo trên GPU"| G["DOP853 FP64 · RHS lịch sử"]
    H["rays.json"] --> I["R0 · Schwarzschild"]
    F --> J["integration_xyz"]
    G --> J
    F --> K["model_xyz"]
    I --> K
```

Hai phiên độc lập. Nghiệm lịch sử lấy trạng thái đầu từ chính trace Euler. Phiên `initial` dùng để kiểm riêng khởi tạo của toàn bộ camera và ba tia chuẩn.

## 2. Đọc kết quả của đợt `b0-verified`

[Danh sách phiên cục bộ](../../src/blackhole-evaluation/inputs/b0-verified.json) chọn `initial-b0-check-02/verified`, `euler-b0-check-02/verified` và `eval-b1-check-01/first`. Sau dấu `/` là `analysis_id`. [Dashboard](../../src/blackhole-evaluation/results/b0-verified/dashboard.html) và [batch.csv](../../src/blackhole-evaluation/results/b0-verified/batch.csv) tổng hợp kết quả. Các đường dẫn này nằm trong thư mục Git bỏ qua.

**Nguồn đo.** [Manifest Euler](../../benchmarks/results/euler-b0-check-02/raw/B0_euler/manifest.json) ghi `checkout_sha=1dff7794eec4beda2f477fbae6bf4e4f27d59e0a` với các thay đổi chưa commit trong `dirty_paths`. Chỉ checkout SHA này sẽ thiếu mã đo mới. [Snapshot B0/B1](../../benchmarks/b0_b1/protocol.json#L1-L7) dùng `f5fef575128729595c6e8fa7d01d06db9240570c`. [Nguồn gốc B0](../../README.md#versions) là `dc263bb5a1b72f5a24190d2e38b84b5c8fe9a317`.

**Thiết bị và cấu hình.** [`startup.txt`](../../benchmarks/results/euler-b0-check-02/raw/B0_euler/startup.txt) ghi Release, Intel(R) UHD Graphics 770, OpenGL 4.3.0 và driver 32.0.101.7092. [Cấu hình Euler](../../src/blackhole-evaluation/configs/euler.json) dùng `D_LAMBDA = 1e7` m. [Trace gốc](../../benchmarks/results/euler-b0-check-02/raw/B0_euler/euler.csv) có 17.012 dòng dữ liệu, gồm 17.009 bước và ba trạng thái đầu.

### Hai cột sai lệch trả lời hai câu hỏi khác nhau

| Tia | Bước GPU | Mốc λ | `max_integration_xyz` (rₛ) | `max_model_xyz` (rₛ) | `physics_pass` |
|---|---:|---:|---:|---:|---|
| radial | 1.419 | 33 | 7,56115 × 10⁻⁵ | 0,114351 | False |
| circle | 3.807 | 33 | 5,77581 × 10⁻⁴ | 2,007802 | False |
| inclined | 11.783 | 17 | 1,88177 × 10⁻³ | 2,907657 | False |

Nguồn là [`euler_summary.csv`, dòng 2–4](../../src/blackhole-evaluation/results/b0-verified/euler-b0-check-02/euler/euler_summary.csv#L2-L4). Các số trong bảng được làm tròn. Cực đại tính trên [các mốc λ đã chọn](../../src/blackhole-evaluation/configs/rays.json#L1-L5).

- **`max_integration_xyz`** đo độ lệch lớn nhất giữa GPU và [DOP853 FP64 giải RHS lịch sử](../../src/blackhole-evaluation/core/euler.py#L14-L40) từ cùng trạng thái đầu. Chỉ số bao gồm ảnh hưởng của Forward Euler, FP32 và nội suy. Chưa có ngưỡng đạt riêng. Một mức h chưa đủ để suy ra bậc hội tụ.
- **`max_model_xyz`** đo độ lệch lớn nhất giữa GPU và [R0](../../src/blackhole-evaluation/core/reference.py#L11-L44) khởi tạo từ hướng của quan sát viên tĩnh. Chỉ số bao gồm khởi tạo, phương trình và tích phân. Cả ba tia đều vượt [`limits.xyz = 5e-4`](../../src/blackhole-evaluation/configs/protocol.json#L5). Hai cực đại có thể xảy ra tại hai mốc khác nhau nên không lấy hiệu của chúng để ước lượng sai số phương trình.

**Ví dụ đọc một dòng.** Ở [`radial`, λ = 0, dòng 2](../../src/blackhole-evaluation/results/b0-verified/euler-b0-check-02/euler/euler_errors.csv#L2), `integration_error_dr = 0` nhưng `model_error_dr ≈ 0,118034`. Nghiệm lịch sử bắt đầu với `dr ≈ −1,118034` từ GPU trong khi `R0_dr = −1`. Chênh lệch này đã có trước bước Euler đầu tiên.

Khi kiểm tra một mốc, dùng `step_lo`, `step_hi` và `weight` để truy về hai dòng cùng `case_id` trong raw. [Bộ nội suy](../../src/blackhole-evaluation/core/euler.py#L41-L55) dùng $\lambda = E_0\,\mathrm{step}\,h/r_s$ với `SagA_rs` của shader. B0 không lưu T tích lũy. `dT` được dựng từ `E/f` rồi chuẩn hóa theo `E0`, nên kiểm tra E chủ yếu cho biết tính nhất quán đại số. Xem [hợp đồng dữ liệu §4](../../src/blackhole-evaluation/DU_LIEU.md#euler).

### Kiểm tra khởi tạo và hồi quy

- [`initial_summary.csv`, dòng 2–5](../../src/blackhole-evaluation/results/b0-verified/initial-b0-check-02/initial/initial_summary.csv#L2-L5) ghi 30.000 pixel và ba tia chuẩn hợp lệ. Tất cả tái hiện được cách khởi tạo B0 nhưng đều trượt kiểm tra null. [`null_check()`](../../src/blackhole-evaluation/core/initial.py#L25-L45) kiểm riêng công thức lịch sử $\sqrt{S}$ và điều kiện null $\sqrt{S/f}$.
- [`validation_gate.json`](../../benchmarks/results/eval-b1-check-01/validation_gate.json) ghi `equivalent=true` cho 19 ca `diagnostic` và 3 ca `original`. Hai snapshot có thể khớp đầu ra và cùng vi phạm điều kiện null.
- **Hiệu năng chưa đo.** `VSYNC_UNVERIFIED` khóa timing. [`startup.txt`, mục Objects](../../benchmarks/results/initial-b0-check-02/raw/B0_initial/startup.txt) ghi UBO cần 784 byte, cấp 592 byte. `frame_valid=false`. Không suy ra FPS hoặc speedup từ đợt này.

<a id="offline"></a>

## 3. Kiểm tra lại đợt đã lưu, không chạy GPU

Chạy các khối PowerShell từ gốc repository. Cần Git có commit checkout và snapshot, cùng thư mục `benchmarks/results/` và `src/blackhole-evaluation/inputs/` của đợt trên. Nếu chỉ có bản clone mới, chuyển sang §4 và §5.

[Manifest phân tích](../../src/blackhole-evaluation/results/b0-verified/euler-b0-check-02/euler/manifest.json) ghi Python 3.13.12, NumPy 2.5.0 và SciPy 1.17.1. [`requirements.txt`](../../src/blackhole-evaluation/requirements.txt) ghim NumPy 2.3.5 và SciPy 1.17.0 cho môi trường hướng dẫn. Ghi lại phiên bản thực dùng khi so sánh kết quả FP64.

```powershell
Set-Location -LiteralPath 'D:\projects\black_hole'
$tool = 'src/blackhole-evaluation'
$cli = "$tool/blackhole_evaluation.py"
python -c "import sys, numpy, scipy; print(sys.version, numpy.__version__, scipy.__version__)"
if ($LASTEXITCODE) { throw 'Kiểm tra môi trường Python theo README của blackhole-evaluation' }

$review = 'review-' + [guid]::NewGuid().ToString('N')
python $cli batch --batch inputs/b0-verified.json --out "results/$review"
$code = $LASTEXITCODE
if ($code -notin 0,1) { throw "Dữ liệu không hợp lệ. Xem $tool/results/$review/dashboard.json" }
$dir = "$tool/results/$review/euler-b0-check-02/euler"
Import-Csv -LiteralPath "$dir/euler_summary.csv" |
    Format-Table case,steps,checkpoints,max_integration_xyz,max_model_xyz,physics_pass
$points = Import-Csv -LiteralPath "$dir/euler_errors.csv"
if ($points.Count -ne 83) { throw 'Thiếu mốc Euler' }
$points | Group-Object case | Format-Table Name,Count
Write-Output "Exit $code | $tool/results/$review/dashboard.html"
```

`--batch`, `--experiment` và `--out` tính từ `src/blackhole-evaluation/`. Lệnh trên kiểm lại raw và tính báo cáo vào thư mục mới. Đợt này dự kiến trả **mã 1**, đủ 33 + 33 + 17 mốc và bảng kết quả ở §2.

| Mã của CLI phân tích | Cách xử lý |
|---|---|
| `0` · PASS | Đạt trong phạm vi phép kiểm đã chạy. |
| `1` · FAIL | Đọc từng phép kiểm trong `dashboard.json`. Giữ số đo hợp lệ dù vượt ngưỡng. |
| `2` · INVALID | Kiểm tra `issues`, đường dẫn, SHA, manifest, raw và cấu hình. Không dùng kết quả này để kết luận về vật lý. |

Nếu chỉ cần chấm lại một trace, chạy `python benchmarks/run.py euler-analyze --session benchmarks/results/euler-b0-check-02 --analysis-id $review` sau khối trên. Lệnh này ghi vào `results/euler-b0-check-02/<analysis_id>/euler/` của công cụ. Khi chạy lần nữa, chọn ID mới.

<a id="tests"></a>

## 4. Kiểm thử phần mềm

Dùng [hướng dẫn môi trường Python](../../src/blackhole-evaluation/README.md#cài-đặt-và-chạy-độc-lập) nếu máy chưa có NumPy và SciPy. Các lệnh sau kiểm tra snapshot và phần mềm, bao gồm các ca sai hash, sai biến thể, ngoài đợt, trùng lần thu và thiếu bước trong [`test_euler.py`](../../src/blackhole-evaluation/tests/test_euler.py).

```powershell
python benchmarks/b0_b1/generate.py --check
if ($LASTEXITCODE) { throw 'Kiểm tra 11 tệp snapshot thất bại' }
python -m unittest discover -s src/blackhole-evaluation -v
if ($LASTEXITCODE) { throw 'Kiểm thử evaluation thất bại' }
python -m unittest discover -s benchmarks/tests -v
if ($LASTEXITCODE) { throw 'Kiểm thử benchmark thất bại' }
```

Ở phiên bản này có 34 test evaluation và 25 test benchmark. Mặc định test replay C++ được bỏ qua. Để chạy cả test đó, sau khi cấu hình CMake ở §5, build `B1_validation` rồi chạy trên desktop OpenGL.

```powershell
cmake --build build/b0-evaluation --config Release --target B1_validation
if ($LASTEXITCODE) { throw 'Build B1_validation thất bại' }
$env:B1_TEST_BUILD = 'build/b0-evaluation'
$env:B1_GL_TESTS = '1'
python -m unittest discover -s benchmarks/tests -v
if ($LASTEXITCODE) { throw 'Kiểm thử benchmark với OpenGL thất bại' }
```

<a id="capture"></a>

## 5. Thu hai phiên GPU mới

Dùng Windows x64, Visual Studio 2026 C++, CMake ≥ 4.2, vcpkg và desktop OpenGL 4.3. [Preset `msvc-vs2026`](../../CMakePresets.json) cung cấp generator và toolchain. Khối dưới dùng cây build riêng và hai phiên độc lập. Không chạy `prepare` cho hai target này.

```powershell
if (-not (Test-Path -LiteralPath "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake")) {
    throw 'Kiểm tra VCPKG_ROOT'
}
$build = 'build/b0-evaluation'
cmake --preset msvc-vs2026 -B $build -DBLACK_HOLE_B1_BENCHMARK=ON
if ($LASTEXITCODE) { throw 'Configure thất bại' }
cmake --build $build --config Release --target B0_initial B0_euler
if ($LASTEXITCODE) { throw 'Build B0 thất bại' }

$tag = [guid]::NewGuid().ToString('N')
foreach ($kind in 'initial','euler') {
    $id = "$kind-$tag"
    $session = "benchmarks/results/$id"
    python benchmarks/run.py $kind --build $build --session $session
    if ($LASTEXITCODE) { throw "Thu thất bại. Xem $session/raw/B0_$kind/stderr.log" }
    python benchmarks/run.py "$kind-analyze" --session $session --analysis-id first
    if ($LASTEXITCODE -notin 0,1) { throw "Phân tích thất bại. Xem $session/derived/first" }
    $report = "src/blackhole-evaluation/results/$id/first/$kind"
    Import-Csv -LiteralPath "$report/$($kind)_summary.csv"
    Write-Output "$report/dashboard.html"
}
```

Kiểm tra `initial_summary.csv` có 30.003 mẫu hợp lệ và `euler_errors.csv` có đủ 83 mốc. Số bước GPU trong §2 là số đã đo ở đợt cũ. Khi đổi máy hoặc driver, dùng số thực thu của phiên mới.

Để tổng hợp hai phiên vừa thu, đặt `$initialId = "initial-$tag"`, `$eulerId = "euler-$tag"` và `$initialAnalysis = $eulerAnalysis = 'first'` trong cùng cửa sổ PowerShell, rồi chạy [khối tạo đợt mới](../../src/blackhole-evaluation/README.md#batch). Nếu cần đo lại hồi quy B0/B1, dùng [quy trình riêng](BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#replay) và kiểm tra gate trước khi chạy timing.
