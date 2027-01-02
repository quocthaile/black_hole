# blackhole-evaluation — Chương trình kiểm thử và đánh giá mô phỏng Black Hole

[Quy trình đo B0–B3 trên Windows từ một checkout B3](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#setup).


Chọn phép thử theo **câu hỏi và dữ liệu**, không theo thứ tự các [mốc mô phỏng](../../README.md#versions).
CLI đọc hồ sơ đã đóng hoặc tự tạo nghiệm trên CPU. Không cần renderer để phân tích lại.
Xem [kiến trúc, công thức](THIET_KE.md), [schema, đơn vị, ví dụ](DU_LIEU.md) và [hướng dẫn Collector](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#replay).

<a id="commands"></a>

## Bảng chức năng kiểm thử

| Lệnh | Đầu vào và đối tượng | Câu hỏi trả lời và giới hạn | Trạng thái và bằng chứng |
|---|---|---|---|
| `demo` | Mesa lịch sử và ba tia mẫu | Minh họa hồi quy, nghiệm và hội tụ | [Báo cáo lưu trữ](examples/report/dashboard.html) giữ nguyên nhãn cũ |
| `cpu` | [Hồ sơ B0/B1](examples/cpu-archive.csv) | Đọc lại lưới, bộ đếm và ảnh 19 + 3 ca; không đo lại CPU | Đã kiểm [grid](core/grid.py) và [test hồ sơ](tests/test_evaluation.py) |
| `reference` | [Ba tia](configs/rays.json) và [dung sai](configs/protocol.json) | Tự kiểm tra DOP853 FP64, hai nghiệm giải tích, quét DP5 CPU; không cần capture | Đã kiểm 33 + 33 + 17 mốc; [reference](core/reference.py), [convergence](core/convergence.py) |
| `initial --variant B0` | Phiên riêng của B0 tại λ = 0 | Giá trị đo có null không? Có đúng cùng tia của quan sát viên tĩnh sau chuẩn hóa affine không? Không suy sai số ảnh/quỹ đạo | Đã thu 3 tia và 30.000 pixel, phát hiện sai lệch; [Collector](../../benchmarks/b0/initial/capture.hpp), [phân tích](core/initial.py), [test](tests/test_initial.py) |
| `benchmark` | Một cảnh, hồ sơ B0/B1 cùng cấu hình | So lưới, ma trận, ảnh; kiểm ghép cặp; chỉ tổng hợp FPS, frame time, P99 và speedup khi phạm vi hợp lệ | Đã kiểm validation và tái đọc phiên cũ; [timing](core/timing.py), [test adapter](../../benchmarks/tests/test_protocol.py). Không công bố timing mới |
| `euler --variant B0` | Phiên riêng của `B0_euler` | Sai lệch tích phân theo RHS lịch sử và sai lệch toàn mô hình theo R0 | [Collector](../../benchmarks/b0/euler/capture.hpp), [phân tích](core/euler.py), [test](tests/test_euler.py) |
| `batch --batch` | Danh sách phiên chỉ định, ID phân tích, SHA checkout và hash index | Kiểm lại raw và tổng hợp từng phép đo một lần | [Kiểm nguồn](core/provenance.py) |
| `b2 --variant B2` | `BlackHole3D_fixed_step_dp5` cấu hình A, trace theo bước ở h và h/2 | Sai số tại 83 mốc, giao đầu trên năm ca riêng và điều kiện khóa h | [Collector](../../benchmarks/b2/capture.py), [bộ đọc](core/b2.py), [kiểm thử](tests/test_b2.py) |
| `frame --variant B2` | Phiên đo tay F8/F9 trên `BlackHole3D_fixed_step_dp5` Release | Timing toàn khung, profile CPU/GPU hoặc workload theo lượt riêng | [Hướng dẫn đo tay và batch](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#manual-b2) · [bộ đọc](core/frame.py) |
| `frame --variant development` | Một lượt A–F, ticket `manual-frame-v3` | Timing / profile / workload, camera tĩnh, đường lặp hoặc chuột | [Đo tay](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) · [ghép khối](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#batch) |
| `af --variant development` | Trace hoặc ảnh của `BlackHole3D` A–F, một cấu hình mỗi phiên | Sai số so với R0, kiểm bước thử, hồi quy A, ảnh và giao đầu | [Cách thu](#af) · [giao thức](DU_LIEU.md#af) · [test](tests/test_development_diagnostics.py) |
| `compare --test-only` | CSV thử B2 hoặc B3, 8 biến tại 83 mốc λ | Chỉ thử bộ đọc XYZ, góc, trạng thái và bất biến | [Fixture](tests/test_evaluation.py). Không phải bằng chứng GPU |

## Cài đặt và chạy độc lập

Từ gốc repo. `cpu`, `benchmark`, generator và runner B1 chỉ cần thư viện chuẩn Python ≥ 3.10.
`frame` và batch có mục `frame` dùng Windows CNG để kiểm chữ ký ngoại tuyến. Các lệnh tính nghiệm, kể cả `initial-analyze` và test công cụ, dùng NumPy/SciPy. Dùng Python 3.12 cho bản ghim sau đây.
Các phép tính Python độc lập không cần CMake hay GPU. Trên Linux có thể dùng `python3.12 -m venv` và kích hoạt qua `bin/activate`.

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
Không có lệnh thì CLI chỉ in trợ giúp. Trong thư mục công cụ, gọi `python blackhole_evaluation.py reference`. Mỗi phép kiểm tạo một thư mục mới
`results/<lệnh>-<UTC>/` hoặc `--out results/<tên-mới>`, in đường dẫn dashboard, không ghi đè.
`cpu` và `demo` mặc định dùng `results/examples/`. Tất cả lệnh `--test-only` bắt buộc dùng `results/fixtures/`, có nhãn FIXTURE và không được ghép đợt. Hồ sơ cũ thiếu collector chỉ được thử bằng `benchmark --test-only`.
Phân tích dữ liệu đo yêu cầu Git có cả commit checkout và snapshot, các tệp nguồn khóa và thư mục phiên gốc. Không cần build lại khi phân tích offline.

<a id="initial"></a>

## Thu B0 và phân tích lại

**Chỉ thu mới cần desktop OpenGL 4.3**, Windows x64, VS 2026 C++, Git có commit snapshot, CMake ≥ 4.2 và vcpkg.
Từ gốc repo, sau khi kích hoạt môi trường trên, kiểm tra `VCPKG_ROOT`. Dùng CMake Tools chọn
`msvc-vs2026` với `BLACK_HOLE_B1_BENCHMARK=ON`, build preset `MSVC-Release`, target `B0_initial`
hoặc toàn bộ. Với phiên mới dùng [cùng build Release bật benchmark](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#build).
Không dùng `prepare` hay lịch B1 trong phiên này.

```powershell
if (-not $env:VCPKG_ROOT -or -not (Test-Path "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake")) {
    throw 'VCPKG_ROOT phải trỏ tới bản cài vcpkg'
}
python benchmarks/b0_b1/generate.py --check
if ($LASTEXITCODE) { throw 'Snapshot không hợp lệ' }
cmake --preset msvc-vs2026 -DBLACK_HOLE_B1_BENCHMARK=ON
if ($LASTEXITCODE) { throw 'Configure' }
cmake --build --preset MSVC-Release --target B0_initial B0_euler
if ($LASTEXITCODE) { throw 'Build B0' }
$id = 'initial-' + [guid]::NewGuid().ToString('N')
$session = "benchmarks/results/$id"
$analysis = 'first'
python benchmarks/run.py initial --session $session
if ($LASTEXITCODE) { throw "Xem log trong $session/raw/B0_initial" }
python benchmarks/run.py initial-analyze --session $session --analysis-id $analysis
if ($LASTEXITCODE -notin 0,1) { throw 'Hồ sơ hoặc tham chiếu không hợp lệ' }
$report = "src/blackhole-evaluation/results/$id/$analysis/initial"
Get-Content "$report/initial_summary.csv"
$initialId = $id
$initialAnalysis = $analysis
```

**Phân tích offline:** dùng lại `$session` vừa tạo. Để mở phiên đã lưu ở lần PowerShell khác,
gán `$session` từ đường dẫn thư mục phiên thực, `$id = Split-Path -Leaf $session`. Adapter kiểm lại
hash, shader đã nạp, ảnh, build lưu trữ và CSV; không cần EXE hiện tại. Mỗi ID phân tích chỉ dùng một lần.

```powershell
$analysis = 'review-' + [guid]::NewGuid().ToString('N')
python benchmarks/run.py initial-analyze --session $session --analysis-id $analysis
if ($LASTEXITCODE -notin 0,1) { throw 'Không thể kết luận' }
# Gọi riêng CLI trên hồ sơ adapter vừa tạo; báo cáo mới tự nhận tên UTC.
python src/blackhole-evaluation/blackhole_evaluation.py initial --variant B0 --experiment "inputs/$id/$analysis/initial/experiment.json"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra experiment.json và dữ liệu' }
```

<a id="euler"></a>

## Trace Euler B0 trên Windows

Dùng bước build Release ở trên. Có thể thu `euler` độc lập với `initial`. Mỗi lần thu dùng một phiên mới và bỏ qua `prepare`.

```powershell
$eulerId = 'euler-' + [guid]::NewGuid().ToString('N')
$eulerAnalysis = 'first'
$trace = "benchmarks/results/$eulerId"
python benchmarks/run.py euler --session $trace
if ($LASTEXITCODE) { throw "Xem $trace/raw/B0_euler/stderr.log" }
python benchmarks/run.py euler-analyze --session $trace --analysis-id $eulerAnalysis
if ($LASTEXITCODE -notin 0,1) { throw "Xem $trace/derived/$eulerAnalysis" }
$report = "src/blackhole-evaluation/results/$eulerId/$eulerAnalysis/euler"
Import-Csv -LiteralPath "$report/euler_summary.csv"
if ((Import-Csv -LiteralPath "$report/euler_errors.csv").Count -ne 83) { throw 'Thiếu mốc λ' }
```

Xem [quy ước Euler](DU_LIEU.md#euler). `euler-analyze` gọi CLI `euler --variant B0 --experiment "inputs/$eulerId/$eulerAnalysis/euler/experiment.json"`. Khi phân tích lại, giữ nguyên raw và chọn `--analysis-id` mới. Mã 1 của phép kiểm vật lý vẫn giữ toàn bộ sai lệch hợp lệ.

<a id="b2"></a>

## B2 · Corrected Fixed-step DP5 trên Windows

**Chốt nguồn không phải nghiệm thu số đo.** [Bốn tệp B2](../fixed_step_dp5/) tách khỏi `BlackHole3D` phát triển. Không hoán đổi EXE, shader, dự án hoặc hồ sơ driver giữa hai target. [Manifest nguồn](../../benchmarks/b2/b2_snapshot.json) kiểm tên tệp và SHA-256 sau chuẩn hóa CRLF → LF, không phải `b2_lock.json` do kiểm định h sinh ra.

Từ gốc checkout có B2, dùng MSVC x64, OpenGL 4.3 và môi trường Python ở trên. Target `BlackHole3D_fixed_step_dp5` mặc định chạy cấu hình A. `--adaptiveEnabled 0 --earlyTerminationEnabled 0 --lodEnabled 0` chọn tường minh cùng cấu hình. EXE snapshot không có B–F. Dùng [target phát triển](#af) để so A–F. Lệnh thu độc lập với `prepare` và tùy chọn build B1.

```powershell
python benchmarks/b2/check_snapshot.py --check
if ($LASTEXITCODE) { throw 'Snapshot B2' }
$build = 'build/msvc-vs2026'
cmake --preset msvc-vs2026 -DBLACK_HOLE_B1_BENCHMARK=ON
if ($LASTEXITCODE) { throw 'Configure' }
cmake --build $build --config Release --target BlackHole3D_fixed_step_dp5
if ($LASTEXITCODE) { throw 'Build' }
python benchmarks/b0_b1/generate.py --check
if ($LASTEXITCODE) { throw 'Snapshot B0/B1' }
$b2Id = 'b2-' + [guid]::NewGuid().ToString('N')
$b2Analysis = 'first'
$session = "benchmarks/results/$b2Id"
python benchmarks/run.py b2 --session $session --build $build
if ($LASTEXITCODE) { throw "Xem $session/raw/B2" }
python benchmarks/run.py b2-analyze --session $session --analysis-id $b2Analysis
if ($LASTEXITCODE -notin 0,1) { throw "Hồ sơ không hợp lệ. Xem $session/derived/$b2Analysis" }
$report = "src/blackhole-evaluation/results/$b2Id/$b2Analysis/b2"
Import-Csv -LiteralPath "$report/convergence.csv"
Import-Csv -LiteralPath "$report/events.csv"
if (Test-Path -LiteralPath "$report/b2_lock.json") { Get-Content -LiteralPath "$report/b2_lock.json" }
```

Mở `$report/dashboard.html`. [Data Protocol B2](DU_LIEU.md#b2) mô tả quy tắc chọn h và giới hạn kết luận. Để chấm lại bản sao đã xác minh, dùng `python src/blackhole-evaluation/blackhole_evaluation.py b2 --variant B2 --experiment "inputs/$b2Id/$b2Analysis/b2/experiment.json"`. Để tạo bản sao mới từ raw, chạy lại `b2-analyze` với ID phân tích mới.

Có thể kiểm tra một khung hình bằng `.\BlackHole3D_fixed_step_dp5.exe --snapshot frame.ppm` trong thư mục EXE. Để chạy cả kiểm thử GPU từ gốc repo, đặt `$env:B2_GL_TESTS='1'`, `$env:B2_TEST_BUILD='build/msvc-vs2026'` rồi chạy bộ kiểm thử công cụ mà không đặt lại biến này về 0. Các ca kiểm thử dùng thư mục tạm riêng.

<a id="af"></a>

## Chẩn đoán A–F trên cùng bản phát triển

[Adapter](../../benchmarks/development/capture.py) chạy EXE tự động **chỉ để kiểm trace hoặc ảnh**.
Các lệnh này không nhấn phím, không thu timing, không xác nhận FPS hay speedup.
Chạy từ gốc repo với môi trường Python 3.12 ở trên, Windows x64, OpenGL 4.3.
Trong CMake Tools chọn `msvc-vs2026`, `MSVC-Release`, build cả `BlackHole3D` và
`BlackHole3D_fixed_step_dp5`. Nếu có thay đổi nguồn, header, shader hoặc cấu hình,
build lại trước khi tạo phiên. Xem [hướng dẫn build](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#build).

| `--config` | Cờ | Solver | Dừng sớm | LOD | `--against` khi kiểm ảnh |
|---|---|---|---|---|---|
| A | `000` | B2 | Tắt | Tắt | Không; đây là đối chứng phát triển |
| B | `100` | B3 | Tắt | Tắt | Không; đối chứng của D |
| C | `010` | B2 | Bật | Tắt | Phiên ảnh A |
| D | `110` | B3 | Bật | Tắt | Phiên ảnh B |
| E | `011` | B2 | Bật | Bật | Phiên ảnh C |
| F | `111` | B3 | Bật | Bật | Phiên ảnh D |

### A · Tái kiểm B2 và so hồi quy

Ví dụ dưới tạo **hai** phiên khác nhau. Với `--snapshot-session`, adapter kiểm lại
phiên B2, khớp EXE và driver, rồi chạy `--snapshot` của cả hai target. Dữ liệu A
luôn do `BlackHole3D` thu; không đổi nhãn B2 thành A.

```powershell
$tool = 'src/blackhole-evaluation'
$runner = 'benchmarks/run.py'
$build = 'build/msvc-vs2026'
$tag = 'af-' + [guid]::NewGuid().ToString('N')
$raw = "benchmarks/results/$tag"
python $runner b2 --session "$raw-b2" --build $build
if ($LASTEXITCODE) { throw 'Xem raw/B2/stderr.log' }
python $runner b2-analyze --session "$raw-b2" --analysis-id check
if ($LASTEXITCODE -notin 0,1) { throw 'Hồ sơ B2 không hợp lệ' }
python $runner af --session "$raw-A" --build $build --config A --mode trace --snapshot-session "$raw-b2"
if ($LASTEXITCODE) { throw 'Kiểm tra build và raw/AF/trace.stderr.log' }
python $runner af-analyze --session "$raw-A" --analysis-id check
if ($LASTEXITCODE -notin 0,1) { throw 'Xem derived/check/stderr.log' }
$reportA = "$tool/results/$tag-A/check/af"
Import-Csv "$reportA/regression.csv" | Format-Table
Import-Csv "$reportA/events.csv" | Format-Table
Invoke-Item "$reportA/dashboard.html"
```

`regression.csv` so từng trường của mọi bước ở h = 1/32 và 1/64, bao gồm
83 mốc và 5 ca giao mỗi mức, cùng ảnh RGB 800 × 600. Nếu khác, đọc `first`,
`differences.csv` (trace) hoặc `difference.ppm` (ảnh). Chỉ báo cáo B2 độc lập
có thể tạo `b2_lock.json`. Kiểm ảnh dừng sớm dùng RGBA8 và bản đồ giao, không dùng ảnh PPM này.

### F · Chấm trace, sau đó kiểm LOD so với D

Giữ các biến PowerShell vừa khai báo. Mỗi lệnh thu dùng đường dẫn mới. Với B–E,
thay mã ở cả `--config` và tên phiên theo bảng. Có thể ghép cả **trace** C với A,
D với B bằng `--against` để kiểm giao đầu mà không yêu cầu cùng thời điểm dừng.

```powershell
python $runner af --build $build --session "$raw-F" --config F --mode trace
if ($LASTEXITCODE) { throw 'Thu trace F' }
python $runner af-analyze --session "$raw-F" --analysis-id check
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra raw/AF và log phân tích F' }
Import-Csv "$tool/results/$tag-F/check/af/solvers.csv" | Format-Table
Import-Csv "$tool/results/$tag-F/check/af/events.csv" | Format-Table
python $runner af --build $build --session "$raw-img-D" --config D --mode images
if ($LASTEXITCODE) { throw 'Thu ảnh D' }
python $runner af --build $build --session "$raw-img-F" --config F --mode images
if ($LASTEXITCODE) { throw 'Thu ảnh F' }
python $runner af-analyze --session "$raw-img-F" --analysis-id lod --against "$raw-img-D"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra cặp ảnh D/F' }
$reportF = "$tool/results/$tag-img-F/lod/af"
Import-Csv "$reportF/images.csv" | Format-Table frame,phase,P,mae_rgb,event_fraction,id_fraction,passed
Invoke-Item "$reportF/dashboard.html"
```

Đường camera lặp theo số khung, không kéo chuột. A/C và B/D phải khớp từng pixel,
nhãn và ID. C/E và D/F phải khớp sau phục hồi; ở mức 100 × 75 chỉ đọc sai số,
**chưa chốt ngưỡng chất lượng**. Không truyền `--against` thì chỉ kiểm hồ sơ một
phía. Các ô sai số trống không có nghĩa là sai số bằng 0.

### Khảo sát tolerance và phân tích lại

Mỗi giá trị là một phiên trace B, D hoặc F. So các dòng cùng tên tia trong
`convergence.csv` (XYZ, góc, accepted, rejected, RHS), đồng thời kiểm `events.csv`.
Không coi chi phí trace bị chặn tại mốc là chi phí render.

```powershell
foreach ($tol in 'loose','default','tight') {
    $id = "$tag-B-$tol"
    python $runner af --build $build --session "benchmarks/results/$id" --mode trace --config B --tolerance $tol
    if ($LASTEXITCODE) { throw "Thu $id" }
    python $runner af-analyze --session "benchmarks/results/$id" --analysis-id sweep
    if ($LASTEXITCODE -notin 0,1) { throw "Kiểm tra $id" }
    Import-Csv "$tool/results/$id/sweep/af/convergence.csv" | Format-Table
}
python "$tool/blackhole_evaluation.py" af --variant development --experiment "inputs/$tag-F/check/af/experiment.json"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra raw, index và bản sao' }
```

Mã `0` của lệnh thu chỉ xác nhận hồ sơ. Khi phân tích, `0` chỉ áp dụng trong phạm vi
đã chấm, `1` là dữ liệu hợp lệ nhưng có tiêu chí không đạt, `2` là lỗi đầu vào hoặc
môi trường. Không sửa raw để chạy lại. Với lỗi hash bản sao hoặc khi adapter thay đổi,
chạy `af-analyze` với ID phân tích mới. Khi sai EXE, shader hay thiếu raw, thu phiên mới.
Đọc [quy tắc truy vết](DU_LIEU.md#af) trước khi chọn `batch_entry.json`.

<a id="frame"></a>

## Toàn khung A–F · CHƯA ĐO

Với EXE phát triển, dùng [quy trình A/F và các tùy chọn B–E](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame).
Chọn `frame-prepare --variant development --config A` (hoặc B–F), một trong ba chế độ và
một cảnh; dùng `--scene path` cho chuyển động lặp. Không đưa cờ cấu hình lên lệnh EXE
khi dùng ticket. Sau F9, chạy `frame-analyze` với ID mới. Xem [giao thức v3](DU_LIEU.md#af-frame)
và [cách tạo danh sách ID kèm blocks](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#batch).
`summary.csv` giữ cả lượt không đủ điều kiện, `pairs.csv` nêu nguyên nhân loại từng cặp,
`speedups.csv` chỉ tổng hợp khi có đủ năm cặp hợp lệ trên cùng điều kiện.

## Toàn khung B2/A · CHƯA ĐO – chờ người dùng thực hiện trên Windows

Làm theo [hướng dẫn PowerShell từ build đến xác minh query](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame).
`run.py b2` ở trên **tự chạy trace**, không thu khung. Ngược lại, `run.py frame-prepare`
chỉ chuẩn bị một phiên. Tự mở EXE B2 trong thư mục của nó, nhấn F8 và F9 đúng trạng thái
rồi mới gọi `frame-analyze` với ID mới. Đầu vào và báo cáo nằm trong
`inputs/<session>/<analysis>/frame/` và `results/<session>/<analysis>/frame/`.

- Chạy `profile/static` trước: kiểm `target`, `gpu_scope=gl_command_v1`, 1.080 dòng query và số mẫu hợp lệ từng stage. CPU bọc toàn hàm, GPU chỉ bọc lệnh GL. [Quy tắc đọc](DU_LIEU.md#frame).
- Chỉ `timing` có `eligible=True` đi vào thống kê tốc độ. `profile` và `workload` là lượt riêng, chỉ chẩn đoán. Mã 0 không thay thế việc đọc `status` và `reason`.
- Dùng [hướng dẫn chọn từng batch_entry.json](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#manual-b2-batch) để tổng hợp. Không gộp với replay B0/B1 hay hồ sơ cũ. Đọc lại dữ liệu cũ bằng đúng checkout lúc thu, không gán phạm vi hoặc target mới.

<a id="batch"></a>

## Tổng hợp đợt đo

Ví dụ này dùng hai phiên B0 đã chọn ở trên. Mỗi phần tử ghép duy nhất một phiên và một ID phân tích. Để thêm B2, thêm `@{session_id=$b2Id; analysis_id=$b2Analysis; command='b2'; variant='B2'}` vào `$members`. Để thêm benchmark, dùng `command='benchmark'`, `variant='B0/B1'`, ID phiên và ID đã chạy qua `analyze.py`. Chỉ dùng đợt có SHA và cấu hình đúng mục đích nghiên cứu. Lệnh không tự tìm phiên gần nhất.

```powershell
$tool = 'src/blackhole-evaluation'
$batchId = 'batch-' + [guid]::NewGuid().ToString('N')
$members = @(
    @{session_id=$initialId; analysis_id=$initialAnalysis; command='initial'; variant='B0'}
    @{session_id=$eulerId; analysis_id=$eulerAnalysis; command='euler'; variant='B0'}
)
foreach ($member in $members) {
    $root = "benchmarks/results/$($member.session_id)"
    $raw = switch ($member.command) {
        'benchmark' { 'plan.json' }
        'frame' { 'plan.json' }
        'af' { 'raw/AF/manifest.json' }
        'b2' { 'raw/B2/manifest.json' }
        default { "raw/B0_$($member.command)/manifest.json" }
    }
    $member.checkout_sha = (Get-Content -LiteralPath "$root/$raw" -Raw -Encoding utf8 | ConvertFrom-Json).checkout_sha
    $member.index_sha256 = (Get-FileHash -LiteralPath "$root/index.json" -Algorithm SHA256).Hash.ToLowerInvariant()
}
$batchPath = "$tool/inputs/$batchId.json"
if (Test-Path -LiteralPath $batchPath) { throw 'Cần ID đợt mới' }
@{batch_id=$batchId; sessions=$members} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $batchPath -Encoding utf8
python "$tool/blackhole_evaluation.py" batch --batch "inputs/$batchId.json" --out "results/$batchId"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra dashboard.json và hồ sơ gốc' }
Import-Csv -LiteralPath "$tool/results/$batchId/batch.csv"
```

`batch` đọc lại raw, tái tính từng báo cáo con và xuất CSV/HTML kèm đường dẫn tới từng phiên. Nếu phát hiện phiên trùng, sai nguồn, sai SHA hoặc thiếu mẫu bắt buộc, CLI trả 2 và không xuất bảng tổng hợp. Có thể truyền cùng `--batch` cho `initial`, `euler`, `b2`, `af`, `frame` hoặc `benchmark` để kiểm tra tư cách thành viên của một hồ sơ. Khi bỏ `--batch`, các lệnh này chỉ chấm riêng phiên được chỉ định.

## Benchmark và checkpoint

Với **phiên B1 khác** đã thu theo [hướng dẫn](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#replay),
có thể chọn một phiên đã đóng có gate tương đương. Không chọn phiên `initial`.

```powershell
$id = Read-Host 'ID phiên B0/B1 đã chọn'
$gate = Get-Content -LiteralPath "benchmarks/results/$id/validation_gate.json" -Raw | ConvertFrom-Json
if ($gate.equivalent -ne $true) { throw 'Chưa có phiên validation hợp lệ' }
$analysis = 'review-' + [guid]::NewGuid().ToString('N')
python benchmarks/b0_b1/analyze.py --session "benchmarks/results/$id" --analysis-id $analysis
if ($LASTEXITCODE) { throw 'Xem issues.json của phiên' }
python src/blackhole-evaluation/blackhole_evaluation.py benchmark --experiment "inputs/$id/$analysis/static/experiment.json"
if ($LASTEXITCODE) { throw 'Xem dashboard của cảnh static' }
```

Khi đã có checkpoint ngoài theo [hợp đồng B2/B3](DU_LIEU.md#2-dữ-liệu-b2b3), dùng
`compare --test-only --variant B2 --csv inputs/b2/checkpoints.csv` hoặc đổi thành
`--variant B3` với CSV tương ứng. Không nhập CSV rời vào batch.
[Template](examples/checkpoints.template.csv) chỉ là định dạng. Không có dữ liệu thực thì ghi NOT RUN.

## Đọc kết quả và truy vết

1. Mở `dashboard.html` cục bộ. `dashboard.json` lưu số chưa làm tròn. CLI đối chiếu `experiment.raw_manifest` (initial/euler/b2) hoặc `experiment.raw_session` (benchmark) với `index.json`, manifest lượt và từng artifact. `manifest.json` lưu SHA, cấu hình, mã và đầu vào. Nếu adapter thay đổi, tạo ID phân tích mới từ cùng raw.
2. Với `initial` đọc riêng toàn vẹn, tự kiểm tra chuẩn, tái hiện dự báo và vật lý. Xem `initial_summary.csv` theo nhóm, rồi `initial_errors.csv` theo khóa tia. Tái hiện đúng sai lệch là PASS của phép đối chứng, không biến vật lý FAIL thành PASS. Xem [hai chuẩn thời gian](THIET_KE.md#initial).
3. Ví dụ: B1 khớp 19 + 3 ca B0 vẫn có thể cùng vi phạm null vì dùng cùng shader. Hồi quy chỉ kiểm đầu ra; phép đo này lấy trạng thái B0 chứ không đo riêng trạng thái B1. Thiếu chứng cứ VSync khóa timing; UBO thiếu khóa toàn khung. Không dùng thời gian Python/DOP853 làm thời gian GPU.
4. Mã `0`: đạt trong phạm vi đã chấm. `1`: vượt ngưỡng (hoặc không đủ điều kiện công bố chỉ số cũ); với `initial` là dữ liệu hợp lệ nhưng vật lý FAIL, adapter vẫn giữ báo cáo. `2`: đầu vào, môi trường hoặc tham chiếu của `initial` không đủ để kết luận. `run.py initial` trả 0 chỉ xác nhận thu thành công.

## Kiểm thử phần mềm và tương thích

```powershell
$env:B1_GL_TESTS = '0'
$env:B2_GL_TESTS = '0'
$env:AF_GL_TESTS = '0'
Push-Location 'src/blackhole-evaluation'
try {
    python -m unittest discover -s tests -v
    if ($LASTEXITCODE) { throw 'Test công cụ' }
} finally { Pop-Location }
python -m unittest discover -s benchmarks/tests -v
if ($LASTEXITCODE) { throw 'Test giao thức' }
```

Fixture có nhãn là dữ liệu giả kiểm thử đường đọc, không phải bằng chứng renderer. Test replay C++ chỉ bật với `$env:B1_GL_TESTS='1'` sau build Release và khi có desktop. Để kiểm thêm EXE phát triển, thay dòng tắt AF bằng `$env:AF_GL_TESTS='1'` và `$env:AF_TEST_BUILD='build/msvc-vs2026'` trước khi chạy bộ test. [Điểm vào](blackhole_evaluation.py) điều phối các module ở bảng trên; [files](core/files.py) giới hạn đường dẫn, [report](core/report.py) dựng HTML ngoại tuyến.

| Cũ | Hiện hành | Quy tắc |
|---|---|---|
| Tên R0 cũ trong hồ sơ lưu trữ | `src/blackhole-evaluation/blackhole_evaluation.py` | Chỉ giữ trong metadata/schema lịch sử; không còn source hoặc launcher R0 |
| `R0-sketch-1` và `b1-v1` | Không đổi | Khóa giao thức của hồ sơ benchmark và template, không phải tên sản phẩm |
| Nhãn R0 trong báo cáo mẫu và nhật ký | `blackhole-evaluation` cho báo cáo mới | Bằng chứng đã lưu được giữ nguyên byte |
### Kiểm công cụ Precision Trade-off (bước 4)

Theo [quy trình Windows, mục 06](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#precision):
đọc đủ bốn ô trong manifest trước khi gọi timing với khóa B2 của đúng phiên.

Dùng tên phiên mới cho mỗi lần chạy. Cần desktop OpenGL 4.3; không cần build
renderer. Hai chương trình dùng [cùng shader](../../benchmarks/b2/precision/geodesic.comp).
Mixed Precision giữ trạng thái và phép chia hệ số ở FP64, chỉ tính sin/cos ở
FP32. Work-group có 64 invocation. Mỗi checkpoint được tích phân từ λ = 0,
không nạp nghiệm DOP853 giữa đường. Bộ đếm trên mỗi dòng là số bước và RHS từ
đầu tia đến mốc đó, **không cộng các tiền tố** để suy ra workload timing.

Manifest ở gốc phiên ghi thiết bị OpenGL thực, mã băm và kết quả từng biến
thể. Trong `raw/precision`, mỗi biến thể lưu shader đã nạp, input/output NumPy
nguyên kiểu, bộ đếm (bước nhận, RHS, lỗi, stage) và bảng sai số tại h và h/2.
Dòng λ = 0 tách sai số biểu diễn đầu vào. Xem riêng `numerical_gates` cho
ngưỡng vật lý. PASS tổng cần cả hai biến thể và timestamp đạt cùng 4/4 ô boolean true; không chứng nhận snapshot B2.
Timestamp chỉ kiểm khả năng đọc hai timestamp tăng dần quanh dispatch; nếu
không khả dụng, giữ kết quả accuracy và đánh dấu timestamp bị chặn. Không có
mẫu timing chính thức, khóa B2 hoặc kết luận hiệu năng từ phép thử này.

Để chạy đối chứng ba solver CPU FP64 từ gốc repo:
`python src/blackhole-evaluation/blackhole_evaluation.py b15 --out results/run-b15`.
Thư mục đầu ra phải mới. Xem [đầu ra B1.5 và Complexity](DU_LIEU.md)
và [lịch thu P3 A–F, các mức phụ A/B](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#scalability).