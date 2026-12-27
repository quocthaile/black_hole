# blackhole-evaluation — Chương trình kiểm thử và đánh giá mô phỏng Black Hole

Chọn phép thử theo **câu hỏi và dữ liệu**, không theo thứ tự các [mốc mô phỏng](../../README.md#versions).
CLI đọc hồ sơ đã đóng hoặc tự tạo nghiệm trên CPU. Không cần renderer để phân tích lại.
Xem [kiến trúc, công thức](THIET_KE.md), [schema, đơn vị, ví dụ](DU_LIEU.md) và [hướng dẫn Collector](../../docs/benckmark/HUONG_DAN_BENCHMARK_B1.md).

<a id="commands"></a>

## Bảng chức năng kiểm thử

| Lệnh | Đầu vào và đối tượng | Câu hỏi trả lời và giới hạn | Trạng thái và bằng chứng |
|---|---|---|---|
| `demo` (mặc định) | Mesa lịch sử và ba tia mẫu | Minh họa hồi quy, nghiệm và hội tụ; không phải lượt đo mới | Đã chạy [CLI](blackhole_evaluation.py); [báo cáo lưu trữ](examples/report/dashboard.html) giữ nguyên nhãn cũ |
| `cpu` | [Hồ sơ B0/B1](examples/cpu-archive.csv) | Đọc lại lưới, bộ đếm và ảnh 19 + 3 ca; không đo lại CPU | Đã kiểm [grid](core/grid.py) và [test hồ sơ](tests/test_evaluation.py) |
| `reference` | [Ba tia](configs/rays.json) và [dung sai](configs/protocol.json) | Tự kiểm tra DOP853 FP64, hai nghiệm giải tích, quét DP5 CPU; không cần capture | Đã kiểm 33 + 33 + 17 mốc; [reference](core/reference.py), [convergence](core/convergence.py) |
| `initial --variant B0` | Phiên riêng của B0 tại λ = 0 | Giá trị đo có null không? Có đúng cùng tia của quan sát viên tĩnh sau chuẩn hóa affine không? Không suy sai số ảnh/quỹ đạo | Đã thu 3 tia và 30.000 pixel, phát hiện sai lệch; [Collector](../../benchmarks/b1/initial/capture.hpp), [phân tích](core/initial.py), [test](tests/test_initial.py) |
| `benchmark` | Một cảnh, hồ sơ B0/B1 cùng cấu hình | So lưới, ma trận, ảnh; kiểm ghép cặp; chỉ tổng hợp FPS, frame time, P99 và speedup khi phạm vi hợp lệ | Đã kiểm validation và tái đọc phiên cũ; [timing](core/timing.py), [test adapter](../../benchmarks/b1/tests/test_protocol.py). Không công bố timing mới |
| `compare` | Checkpoint B2 hoặc B3, 8 biến tại 83 mốc λ | So trạng thái, XYZ, góc và bất biến trên ba đoạn không sự kiện; không kiểm toàn ảnh | [Bộ đọc](core/compare.py) đã thử bằng [fixture](tests/test_evaluation.py); renderer B2/B3: NOT RUN, chưa tích hợp |

## Cài đặt và chạy độc lập

Từ gốc repo. `cpu`, `benchmark`, generator và runner thu chỉ cần thư viện chuẩn Python ≥ 3.10.
Các lệnh còn lại, kể cả `initial-analyze` và test công cụ, dùng NumPy/SciPy. Dùng Python 3.12 cho bản ghim sau đây.
Không cần CMake, Windows hay GPU cho phần Python độc lập. Trên Linux có thể dùng `python3.12 -m venv` và kích hoạt qua `bin/activate`.

```powershell
$ErrorActionPreference = 'Stop'
$tool = 'src/blackhole-evaluation'
$cli = "$tool/blackhole_evaluation.py"
if (-not (Test-Path "$tool/.venv/Scripts/python.exe")) {
    py -3.12 -m venv "$tool/.venv"
    if ($LASTEXITCODE) { throw 'venv' }
}
& "$tool/.venv/Scripts/Activate.ps1"
python -m pip install -r "$tool/requirements.txt"
if ($LASTEXITCODE) { throw 'dependencies' }
python $cli --help
if ($LASTEXITCODE) { throw 'CLI' }
python $cli cpu
if ($LASTEXITCODE) { throw 'cpu' }
python src/blackhole-evaluation/blackhole_evaluation.py reference
if ($LASTEXITCODE) { throw 'reference' }
python $cli demo
if ($LASTEXITCODE) { throw 'demo' }
```

Các đường dẫn `--experiment`, `--csv` và `--out` tính từ thư mục chứa điểm vào, không từ thư mục hiện hành.
Trong thư mục công cụ, gọi `python blackhole_evaluation.py reference`. Mỗi lệnh tạo một thư mục mới
`results/<lệnh>-<UTC>/` hoặc `--out results/<tên-mới>`, in đường dẫn dashboard, không ghi đè.
Không sửa hoặc đưa CSV do nghiệm chuẩn xuất vào `compare` như dữ liệu GPU.

<a id="initial"></a>

## Thu B0 và phân tích lại

**Chỉ thu mới cần desktop OpenGL 4.3**, Windows x64, VS 2026 C++, Git có commit snapshot, CMake ≥ 4.2 và vcpkg.
Từ gốc repo, sau khi kích hoạt môi trường trên, kiểm tra `VCPKG_ROOT`. Dùng CMake Tools chọn
`msvc-vs2026` với `BLACK_HOLE_B1_BENCHMARK=ON`, build preset `MSVC-Release`, target `B0_initial`
hoặc toàn bộ. [§9.1 có chuỗi PowerShell cấu hình và build OFF/ON](../../docs/benckmark/B1_performance_validation.md#91-kiểm-tra-nguồn-build-và-test).
Không dùng `prepare` hay lịch B1 trong phiên này.

```powershell
if (-not $env:VCPKG_ROOT -or -not (Test-Path "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake")) {
    throw 'VCPKG_ROOT phải trỏ tới bản cài vcpkg'
}
python benchmarks/b1/generate.py --check
if ($LASTEXITCODE) { throw 'Snapshot không hợp lệ' }
$id = 'initial-' + [guid]::NewGuid().ToString('N')
$session = "benchmarks/results/$id"
$analysis = 'first'
python benchmarks/b1/run.py initial --session $session
if ($LASTEXITCODE) { throw "Xem log trong $session/raw/B0_initial" }
python benchmarks/b1/run.py initial-analyze --session $session --analysis-id $analysis
if ($LASTEXITCODE -notin 0,1) { throw 'Hồ sơ hoặc tham chiếu không hợp lệ' }
$report = "src/blackhole-evaluation/results/$id/$analysis/initial"
Get-Content "$report/initial_summary.csv"
Start-Process "$report/dashboard.html"
```

**Phân tích offline:** dùng lại `$session` vừa tạo. Để mở phiên đã lưu ở lần PowerShell khác,
gán `$session` từ đường dẫn thư mục phiên thực, `$id = Split-Path -Leaf $session`. Adapter kiểm lại
hash, shader đã nạp, ảnh, build lưu trữ và CSV; không cần EXE hiện tại. Mỗi ID phân tích chỉ dùng một lần.

```powershell
$analysis = 'review-' + [guid]::NewGuid().ToString('N')
python benchmarks/b1/run.py initial-analyze --session $session --analysis-id $analysis
if ($LASTEXITCODE -notin 0,1) { throw 'Không thể kết luận' }
# Gọi riêng CLI trên hồ sơ adapter vừa tạo; báo cáo mới tự nhận tên UTC.
python src/blackhole-evaluation/blackhole_evaluation.py initial --variant B0 --experiment "inputs/$id/$analysis/initial/experiment.json"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra experiment.json và dữ liệu' }
```

## Benchmark và checkpoint

Với **phiên B1 khác** đã thu theo [hướng dẫn](../../docs/benckmark/HUONG_DAN_BENCHMARK_B1.md),
có thể chọn một phiên đã đóng có gate tương đương. Không chọn phiên `initial`.

```powershell
$gate = Get-ChildItem benchmarks/results -Filter validation_gate.json -Recurse |
    Where-Object { (Get-Content $_.FullName -Raw | ConvertFrom-Json).equivalent } |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $gate) { throw 'Chưa có phiên validation hợp lệ' }
$id = $gate.Directory.Name
$analysis = 'review-' + [guid]::NewGuid().ToString('N')
python benchmarks/b1/analyze.py --session "benchmarks/results/$id" --analysis-id $analysis
if ($LASTEXITCODE) { throw 'Xem issues.json của phiên' }
python src/blackhole-evaluation/blackhole_evaluation.py benchmark --experiment "inputs/$id/$analysis/static/experiment.json"
if ($LASTEXITCODE) { throw 'Xem dashboard của cảnh static' }
```

Khi đã có checkpoint ngoài theo [hợp đồng B2/B3](DU_LIEU.md#2-dữ-liệu-b2b3), dùng
`compare --variant B2 --csv inputs/b2/checkpoints.csv` hoặc thay cả variant và nguồn bằng B3.
[Template](examples/checkpoints.template.csv) chỉ là định dạng. Không có dữ liệu thực thì ghi NOT RUN.

## Đọc kết quả và truy vết

1. Mở `dashboard.html` cục bộ. `dashboard.json` lưu số chưa làm tròn, `manifest.json` tách phiên bản công cụ, schema, cấu hình tham chiếu và hash mã/đầu vào. Từ `experiment.raw_manifest` (initial) hoặc `experiment.raw_session` (benchmark), trở về đường dẫn tính từ gốc repo; đối chiếu `index.json`, manifest lượt và hash từng artifact. Muốn xác minh lại **raw**, chạy adapter, không chỉ gọi CLI.
2. Với `initial` đọc riêng toàn vẹn, tự kiểm tra chuẩn, tái hiện dự báo và vật lý. Xem `initial_summary.csv` theo nhóm, rồi `initial_errors.csv` theo khóa tia. Tái hiện đúng sai lệch là PASS của phép đối chứng, không biến vật lý FAIL thành PASS. Xem [hai chuẩn thời gian](THIET_KE.md#initial).
3. Ví dụ: B1 khớp 19 + 3 ca B0 vẫn có thể cùng vi phạm null vì dùng cùng shader. Hồi quy chỉ kiểm đầu ra; phép đo này lấy trạng thái B0 chứ không đo riêng trạng thái B1. Thiếu chứng cứ VSync khóa timing; UBO thiếu khóa toàn khung. Không dùng thời gian Python/DOP853 làm thời gian GPU.
4. Mã `0`: đạt trong phạm vi đã chấm. `1`: vượt ngưỡng (hoặc không đủ điều kiện công bố chỉ số cũ); với `initial` là dữ liệu hợp lệ nhưng vật lý FAIL, adapter vẫn giữ báo cáo. `2`: đầu vào, môi trường hoặc tham chiếu của `initial` không đủ để kết luận. `run.py initial` trả 0 chỉ xác nhận thu thành công.

## Kiểm thử phần mềm và tương thích

```powershell
python -m unittest discover -s src/blackhole-evaluation -v
if ($LASTEXITCODE) { throw 'Test công cụ' }
python -m unittest discover -s benchmarks/b1/tests -v
if ($LASTEXITCODE) { throw 'Test giao thức' }
```

Fixture có nhãn là dữ liệu giả kiểm thử đường đọc, không phải bằng chứng renderer. Test replay C++ chỉ bật với `$env:B1_GL_TESTS='1'` sau build Release và khi có desktop. [Điểm vào](blackhole_evaluation.py) điều phối các module ở bảng trên; [files](core/files.py) giới hạn đường dẫn, [report](core/report.py) dựng HTML ngoại tuyến.

| Cũ | Hiện hành | Quy tắc |
|---|---|---|
| Tên R0 cũ trong hồ sơ lưu trữ | `src/blackhole-evaluation/blackhole_evaluation.py` | Chỉ giữ trong metadata/schema lịch sử; không còn source hoặc launcher R0 |
| `R0-sketch-1` và `b1-v1` | Không đổi | Khóa giao thức của hồ sơ benchmark và template, không phải tên sản phẩm |
| Nhãn R0 trong báo cáo mẫu và nhật ký | `blackhole-evaluation` cho báo cáo mới | Bằng chứng đã lưu được giữ nguyên byte |
