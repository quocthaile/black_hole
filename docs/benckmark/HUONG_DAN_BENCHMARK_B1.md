# Hướng dẫn benchmark B1 từ profiling đến đánh giá sai số

[Quy trình đo B0–B3 trên Windows từ một checkout B3](HUONG_DAN_DO_B0_B3_WINDOWS.md).


Dùng **PowerShell trên Windows**, chạy từ thư mục gốc `black_hole`. Các khối lệnh dùng chung biến trong một cửa sổ PowerShell. Mỗi phiên có thư mục riêng, không cần sửa CSV.

| Mục tiêu | Cách chạy |
|---|---|
| Đo đầy đủ lần đầu | Làm lần lượt mục 1–7, đọc kết quả ở mục 8–10, kết thúc ở mục 11 |
| Chỉ kiểm tra B1 có giữ đầu ra B0 | Làm mục 1–4, bỏ qua profile và timing, tiếp tục mục 7–8 rồi mục 11 |
| Tìm công đoạn chậm khi chưa có bằng chứng VSync | Làm mục 1–5, bỏ qua mục 6, tiếp tục mục 7–9 rồi mục 11 |
| Đã có phiên, chỉ muốn xem hoặc tạo lại báo cáo | Chuyển thẳng đến [mục 7](#7-tạo-dashboard-và-phân-tích-lại-phiên-cũ). Không cần bật CMake hoặc chạy lại renderer |

**Tra nhanh** · [Profiling](#5-profiling-cpu-gpu-và-tài-nguyên) · [Timing](#6-đo-timing-chính-trên-5-cảnh) · [Sai số](#8-đánh-giá-sai-số-đầu-ra-b1-so-với-b0) · [Hiệu năng](#9-đánh-giá-hiệu-năng-và-độ-tin-cậy-của-phép-đo) · [Xử lý lỗi](#10-chẩn-đoán-khi-chạy-thủ-công)

**B0** là `BlackHole3D_baseline` trong `src/baseline/`. **B1** là `BlackHole3D_cpu_hotpath` trong `src/cpu_hotpath/`. Cả hai dùng Forward Euler. B1 lưu lại lưới và chỉ dựng lại khi danh sách vật thể theo thứ tự `(x, z, mass)` thay đổi. Camera vẫn làm thay đổi ma trận mỗi lần di chuyển. Target phát triển `BlackHole3D` nằm ngoài phép so sánh.

Ba câu hỏi cần trả lời riêng là **đầu ra có khớp không**, **mỗi lần gọi `generateGrid()` tốn bao lâu** và **thời gian toàn khung thay đổi bao nhiêu**. Profiling giúp giải thích nguyên nhân. Chỉ các lượt timing chính đủ điều kiện mới dùng để công bố tăng tốc.

Xem [hai mốc B0/B1 trong tổng quan](../../README.md#versions) và [bảng chức năng](../../src/blackhole-evaluation/README.md#commands).
Chín target replay không bao gồm hai probe B0. Dùng cùng build cho
[`B0_initial` kiểm λ = 0](../../src/blackhole-evaluation/README.md#initial) và
[`B0_euler` kiểm trace](../../src/blackhole-evaluation/README.md#euler), mỗi probe một phiên riêng.
Không thêm target này vào hồ sơ driver, replay, lịch AB/BA hay gate tốc độ B1.

## 1. Chuẩn bị máy và kiểm tra nguồn

Cần Windows x64, Visual Studio 2026 với công cụ C++, CMake từ 4.2, vcpkg, Git, Python từ 3.10 và driver hỗ trợ OpenGL 4.3 core. Luồng `benchmark` của blackhole-evaluation dùng thư viện chuẩn Python. Bộ test blackhole-evaluation đầy đủ cần thêm NumPy và SciPy.

- Giữ cùng GPU, màn hình, tần số quét, chế độ nguồn và trạng thái cắm sạc. Tắt overlay, debugger và tải nền chủ động.
- Để cửa sổ render hiển thị và giữ focus. Tránh Alt+Tab, thu nhỏ, kéo giãn, khóa màn hình hoặc chạy hai runner cùng lúc. Mỗi lượt sẽ tự mở và đóng cửa sổ.
- Sau `prepare`, giữ nguyên checkout, binary, thư viện, shader, input và cấu hình máy đến hết phiên. Nếu thay đổi, tạo phiên mới.

```powershell
$repoRoot = git rev-parse --show-toplevel
if ($LASTEXITCODE -or !$repoRoot) { throw 'Không ở trong repo' }
Set-Location -LiteralPath $repoRoot
if ((git branch --show-current) -cne 'research/blackhole-b3-adaptive') { throw 'Cần checkout B3' }
$ErrorActionPreference = 'Stop'

function Invoke-B1Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with $LASTEXITCODE" }
}

if (-not $env:VCPKG_ROOT -or
    -not (Test-Path (Join-Path $env:VCPKG_ROOT 'scripts/buildsystems/vcpkg.cmake'))) {
    throw 'Check VCPKG_ROOT'
}
Invoke-B1Checked cmake @('--version')
Invoke-B1Checked python @('--version')
Invoke-B1Checked git @('branch','--show-current')
Invoke-B1Checked git @('rev-parse','HEAD')
Invoke-B1Checked git @('status','--short')
$base = 'f5fef575128729595c6e8fa7d01d06db9240570c'
Invoke-B1Checked git @('diff','--exit-code',$base,'--','src/baseline','src/cpu_hotpath')
Invoke-B1Checked git @('diff','--cached','--exit-code',$base,'--','src/baseline','src/cpu_hotpath')
Invoke-B1Checked python @('benchmarks/b0_b1/generate.py','--check')
$before = Get-ChildItem src/baseline,src/cpu_hotpath -Recurse -File -Force | Get-FileHash
```

Dùng `research/blackhole-b3-adaptive` cho phiên mới; replay vẫn nhận `research/bottleneck-corrected`. SHA checkout có thể khác mốc khóa. Generator đối chiếu cả 7 tệp B0 và 4 tệp B1 với Git, kể cả tệp lạ bị ignore. Nếu lỗi, kiểm tra đúng checkout và lịch sử Git trước khi tiếp tục. Giữ nguyên hai snapshot.

## 2. Bật benchmark, build Release và chạy test

```powershell
Invoke-B1Checked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=ON')
Invoke-B1Checked cmake @('--build','--preset','MSVC-Release','--parallel','4') |
    Tee-Object -FilePath build/b1-build.log

$env:B1_GL_TESTS = '1'
try {
    Invoke-B1Checked python @('-m','unittest','discover','-s','benchmarks/tests','-v')
}
finally {
    Remove-Item Env:B1_GL_TESTS -ErrorAction SilentlyContinue
}
```

`-D` là tham số dòng lệnh CMake. Tên option là `BLACK_HOLE_B1_BENCHMARK`. Không cần sửa `CMakeLists.txt`. Khi bật, CMake sinh mã dưới `build/msvc-vs2026/generated/b1/` và tạo 9 executable của thí nghiệm B1 dưới đây, cùng hai probe `B0_initial`, `B0_euler` cho phiên vật lý riêng.

| Target | Vai trò |
|---|---|
| `B0_validation`, `B1_validation` | Đọc lại buffer, uniform, ảnh và bộ đếm |
| `B1_negative_x` | Cố ý bỏ điều kiện so sánh x để thử bộ phát hiện lỗi |
| `B0_profile`, `B1_profile` | Đo từng công đoạn CPU và tùy chọn timestamp GPU |
| `B0_timing`, `B1_timing` | Đo chính trên CPU với hai đồng hồ khung và lưới |
| `B0_frame_only`, `B1_frame_only` | Chỉ đo khung để ước lượng nhiễu do điểm đo lưới |

Dùng runner để gọi EXE. Runner tự chọn đúng thư mục làm việc `build/msvc-vs2026/bin/Release/<target>/` để nạp shader của từng bản.

**Test blackhole-evaluation bổ sung** nếu cần kiểm tra hồi quy toàn bộ. Khối dưới dùng môi trường `build/evaluation` có sẵn hoặc tạo mới bằng Python 3.12.

```powershell
if (-not (Test-Path 'build/evaluation/Scripts/python.exe')) {
    Invoke-B1Checked py @('-3.12','-m','venv','build/evaluation')
    Invoke-B1Checked .\build\evaluation\Scripts\python.exe @('-m','pip','install','-r','src/blackhole-evaluation/requirements.txt')
}
Push-Location src/blackhole-evaluation
try { Invoke-B1Checked ..\..\build\evaluation\Scripts\python.exe @('-m','unittest','-v') }
finally { Pop-Location }
```

## 3. Chuẩn bị VSync và tạo phiên mới

### 3.1. Bằng chứng driver cho timing chính

1. Trong bảng điều khiển GPU, kiểm tra cấu hình toàn hệ thống và từng EXE đo. Xác nhận ứng dụng điều khiển VSync, driver không ép chờ và không giới hạn FPS. Ghi trạng thái VRR thực tế.
2. Lưu ảnh hoặc bản xuất trong `build/`. Runner nhận một tệp PNG, JPG, PDF hoặc ZIP. Có thể gộp các ảnh vào `build/driver-screenshots.zip`.
3. Nếu đã xác minh, tạo `build/driver.json` theo mẫu dưới. Đổi `evidence` thành tên tệp thật, chọn `vrr` là `on`, `off` hoặc `unsupported`. Mẫu dùng cho phiên có `--with-profile`.

```json
{
  "global": "application",
  "fps_limit": false,
  "vrr": "off",
  "evidence": "driver-screenshots.zip",
  "applications": {
    "B0_validation.exe": "application",
    "B1_validation.exe": "application",
    "B1_negative_x.exe": "application",
    "B0_profile.exe": "application",
    "B1_profile.exe": "application",
    "B0_timing.exe": "application",
    "B1_timing.exe": "application",
    "B0_frame_only.exe": "application",
    "B1_frame_only.exe": "application"
  }
}
```

**Nếu chưa xác minh được**, bỏ qua tệp JSON và giữ `$useDriverEvidence = $false` ở bước sau. Vẫn có thể kiểm tra đầu ra và chạy profile. Runner kiểm tra khai báo và lưu bằng chứng, người đo chịu trách nhiệm đối chiếu nội dung ảnh. Giá trị WGL bằng 0 chỉ xác nhận thiết lập của context.

### 3.2. Khóa cấu hình phiên

```powershell
$useDriverEvidence = $false  # Đổi thành $true khi đã hoàn thành mục 3.1
$id = Get-Date -Format 'yyyyMMdd-HHmmss'
$session = Join-Path $PWD "benchmarks/results/$id"
$runner = 'benchmarks/run.py'
$prepare = @($runner,'prepare','--session',$session,'--with-profile')
if ($useDriverEvidence) { $prepare += @('--driver','build/driver.json') }
Invoke-B1Checked python $prepare
Write-Host "Session $id"
```

Ghi lại `$id`. Kiểm tra `plan.json`, `build/`, `inputs/` trong `$session`. Runner đã tạo replay nhị phân B1V1 và bảng trạng thái cho từng cảnh. Không tạo sẵn thư mục phiên, không dùng lại ID cũ cho `prepare`.

## 4. Kiểm chứng 19 + 3 ca trước profiling

```powershell
python $runner validate --session $session
$validationExit = $LASTEXITCODE
$gateFile = Join-Path $session 'validation_gate.json'
if (-not (Test-Path $gateFile)) { throw "No validation gate, exit $validationExit" }
$gate = Get-Content -Raw -Encoding UTF8 $gateFile | ConvertFrom-Json
$gate | Select-Object equivalent,timing_allowed,frame_valid,validation_id
$gate.context | Select-Object gl_renderer,gl_version,vsync_status,swap_first,swap_last,gl_status,ubo3
if (-not $gate.equivalent) {
    $gate.reasons
    throw 'Validation failed'
}
if ($validationExit -ne 0) {
    if ($validationExit -ne 2 -or $gate.context.vsync_status -ne 'VSYNC_UNVERIFIED') {
        throw "Unexpected validation exit $validationExit"
    }
    Write-Warning 'VSYNC_UNVERIFIED. Skip main timing.'
}
```

| Kết quả | Quyết định |
|---|---|
| `equivalent=false` hoặc thiếu gate | Dừng đo. Xem mục 8 và 10 để tìm ca sai hoặc log thiếu |
| `equivalent=true`, `timing_allowed=false` | Có thể chạy profile và báo cáo sai khác. Bỏ mục 6. Nếu muốn timing, chuẩn bị bằng chứng và tạo phiên mới |
| `timing_allowed=true`, `frame_valid=false` | Có thể thu timing. Khi gặp `UBO_UNDERSIZED`, chỉ xét tỷ số CPU lưới nếu đủ điều kiện. FPS và P99 chỉ dùng chẩn đoán |
| Cả ba cờ đều đúng | Có thể thu cả hai phạm vi. blackhole-evaluation còn kiểm tra từng lượt, sàn đồng hồ và số cặp |

Ví dụ trên Intel UHD ở [phiên đã kiểm chứng](B1_verification.md), `ubo3="784,592"` nghĩa là block Objects yêu cầu 784 byte, CPU cấp 592 byte. Cả hai bản cùng bị giới hạn này. Đầu ra khớp trên driver đó vẫn chưa đủ để công bố tỷ số toàn khung.

## 5. Profiling CPU, GPU và tài nguyên

### 5.1. Chọn một cách chạy

Mặc định dưới đây chạy đủ 5 cảnh với cả hai bản, mỗi bản chạy một lần tắt và một lần bật GPU query, tổng cộng 20 process. Để thử nhanh, đổi `$profileScene` thành `'static'` trước khi chạy. Đặt `$gpuMode` thành `'off'` để chỉ đo CPU hoặc `'on'` để yêu cầu timestamp GPU.

```powershell
$profileScene = ''  # Hoặc static, camera, mass10, mass50, mass100
$gpuMode = 'if-supported'
$profileArgs = @($runner,'profile','--session',$session,'--gpu',$gpuMode)
if ($profileScene) { $profileArgs += @('--scene',$profileScene) }
& python @profileArgs
$profileExit = $LASTEXITCODE
if ($profileExit -ne 0) { Write-Warning "Profile exit $profileExit. Inspect manifests and issues.json." }
```

Nếu chạy thử `static` rồi muốn chạy toàn bộ với cùng tùy chọn, hãy tạo phiên mới. Runner từ chối chạy lại ID đã thử, kể cả lượt bị gián đoạn. Sau lỗi, kiểm tra nguyên nhân trước khi tiếp tục. Có thể chuyển đến mục 7 để phân tích dữ liệu đã thu.

### 5.2. Tìm công đoạn chiếm thời gian

Xem `raw/<run_id>/profile.csv` theo frame và `derived/<analysis_id>/profile.csv` sau mục 7. Giá trị có hậu tố `_ns` tính bằng nano giây. Chia cho 1.000.000 để đổi sang ms.

| Muốn biết | Cột cần xem | Cách đọc |
|---|---|---|
| CPU dựng lưới hay dùng lại | `grid_ns`, `rebuilt`, `early_return` | Chi phí cả lời gọi, kể cả trả về sớm. Đọc frame 0 riêng |
| Cache và upload | `init_grid_ns`, `changed_ns`, `vbo_ns`, `ebo_ns`, `vbo_bytes`, `ebo_bytes` | Các khoảng con nằm trong `grid_ns`. Byte là lượng yêu cầu qua API |
| Vật thể, ma trận và vẽ lưới | `objects_ns`, `matrix_ns`, `lookup_ns`, `draw_grid_ns` | B1 tra `viewProj` lúc khởi động, xem `startup.json`. Lookup B0 nằm trong lệnh vẽ |
| CPU gửi lệnh, chờ và trình bày | `dispatch_cpu_ns`, `quad_cpu_ns`, `swap_ns`, `poll_ns` | Swap lớn có thể gồm thời gian chờ driver. Không suy trực tiếp thành thời gian GPU |
| GPU thực hiện lệnh | `gpu.csv` theo `stage`, `elapsed_ns`, `available`, `read_frame` | Ghép theo frame phát. Bảng tổng hợp có `gpu_grid_ns`, `gpu_compute_ns`, `gpu_quad_ns` và số mẫu từng stage |

Đọc lượt GPU off trước để tìm khoảng CPU lớn. Sau đó xem lượt GPU on cùng cảnh và variant để kiểm tra giả thuyết. Ví dụ, khi B1 giảm `grid_ns` nhưng thời gian toàn khung ít đổi, xem thêm `swap_ns` và stage compute. Không cộng CPU với GPU hoặc cộng một khoảng con vào khoảng cha. Khi thiếu query, báo số mẫu thực có trên 300 và lý do. Ô trống không có nghĩa là 0 ns.

### 5.3. Thu tài nguyên bổ sung nếu cần

Mở `perfmon` trước một lượt profile riêng. Tạo Data Collector Set lấy mẫu mỗi giây. Lưu log ngoài `raw/`, đối chiếu thời điểm bắt đầu, kết thúc và PID trong `manifest.json` của từng process.

- **CPU và RAM** — Thu `Process\ID Process`, `% Processor Time`, `Working Set`. Khi báo tỷ lệ CPU toàn máy từ bộ đếm process, chia cho số CPU logic. Đổi byte sang MiB bằng cách chia cho 1.048.576.
- **GPU** — Thu `GPU Engine\Utilization Percentage` theo PID và adapter. Báo từng engine hoặc engine bận nhất. Không cộng phần trăm của các engine chạy song song.
- **Bộ nhớ GPU** — Thu riêng `GPU Process Memory\Dedicated Usage` và `Shared Usage`. Tránh tính Shared hai lần vào RAM.

Ghi số mẫu, trung bình theo thời gian và đỉnh. Nếu có dưới 10 mẫu, ghi hạn chế và thu thêm lượt profile riêng. Thiếu bộ đếm hoặc không ghép đúng PID và adapter thì ghi N/A kèm lý do. Dừng công cụ thu phụ trước timing chính.

## 6. Đo timing chính trên 5 cảnh

Chỉ thực hiện sau khi đã đọc gate ở mục 4. Runner tự chạy tuần tự. Không mở EXE bằng tay, không chạy qua debugger và không bật profiler trong bước này.

```powershell
if ($gate.timing_allowed) {
    python $runner timing --session $session
    $timingExit = $LASTEXITCODE
    if ($timingExit -ne 0) { Write-Warning "Timing exit $timingExit. Inspect captured data." }
} else {
    Write-Warning 'Timing locked. Continue with analysis.'
}
```

Mỗi lượt có 360 frame theo đúng thứ tự 0–359. Frame 0 cho biết chi phí khởi tạo. blackhole-evaluation bỏ frame 0–59 khỏi thống kê, giữ 300 frame 60–359. Sự thay đổi từ 59 sang 60 vẫn được tính.

| Cảnh | Đầu vào | Số lần dựng kỳ vọng B0 / B1 trong 300 frame |
|---|---|---:|
| `static` | Camera và vật thể cố định | 300 / 0 |
| `camera` | Chỉ xoay và zoom camera | 300 / 0 |
| `mass10` | Đổi khối lượng vật thể cuối mỗi 10 frame | 300 / 30 |
| `mass50` | Đổi khối lượng mỗi 2 frame | 300 / 150 |
| `mass100` | Đổi khối lượng mỗi frame | 300 / 300 |

- Mỗi cảnh có **6 cặp** độc lập, vòng lẻ chạy B0 → B1, vòng chẵn chạy B1 → B0. Mỗi lượt là process mới, nghỉ 5 giây giữa các process. Tổng cộng 60 lượt chính.
- 40 lượt phụ dưới `controls/` so sánh `primary` và `frame_only` theo cả hai thứ tự. Chúng dùng để đánh giá nhiễu do đo lưới.
- Runner loại cả cặp bị gián đoạn. Nếu vì lỗi thu mà còn dưới 5 cặp hoàn chỉnh, runner thử bù cả cặp với ID mới, tối đa một lần cho mỗi cặp lỗi. Xem `index.json`. Không chọn lượt nhanh nhất, không bỏ outlier hoặc chạy bù vì B1 chậm.

## 7. Tạo dashboard và phân tích lại phiên cũ

**Nếu vừa thu xong**, giữ nguyên `$id`, `$session` và bỏ qua khối chọn phiên dưới đây. **Nếu mở PowerShell mới**, chạy từ gốc repo và chọn đúng ID đã có. Ví dụ dùng phiên validation `intel-b1-03` trên máy đã chạy thử.

```powershell
Get-ChildItem -Directory benchmarks/results | Select-Object Name,LastWriteTime
$id = 'intel-b1-03'  # Thay bằng ID cần đọc
$session = Join-Path $PWD "benchmarks/results/$id"
if (-not (Test-Path "$session/plan.json")) { throw 'Session not found' }
Get-ChildItem -Directory "$session/derived" | Select-Object Name
```

Nếu đã có báo cáo, mở ngay bằng `Start-Process "$session/derived/review/dashboard.html"` với `review` là ID phân tích đã tồn tại. Muốn kiểm lại raw hoặc tạo báo cáo mới, chạy khối sau. Mỗi lần dùng một ID mới.

```powershell
$analysis = 'review-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$derived = Join-Path $session "derived/$analysis"
$analysisArgs = @('--session',$session,'--analysis-id',$analysis)
if (Test-Path $derived) { throw 'Choose a new analysis ID' }

python benchmarks/b0_b1/analyze.py @analysisArgs
$analysisExit = $LASTEXITCODE
if ($analysisExit -ne 0) {
    if (Test-Path "$derived/issues.json") {
        Get-Content -Encoding UTF8 "$derived/issues.json"
    }
    if (-not (Test-Path "$derived/analysis.json")) { throw 'Analysis blocked' }
    Write-Warning 'Partial results. Check excluded runs before drawing conclusions.'
}

python benchmarks/b0_b1/report.py @analysisArgs
if ($LASTEXITCODE -ne 0) { throw 'Report failed' }
Start-Process "$derived/dashboard.html"
```

Adapter kiểm tra hash và artifact của phiên `b1-v1`, chuyển sang `R0-sketch-1`, tự gọi CLI cho mỗi cảnh. Có thể phân tích khi CMake đang OFF. Nếu chỉ có validation, cả 5 thư mục cảnh dùng lại cùng bằng chứng 19 + 3 ca. Điều này không chứng minh rằng đã so ảnh cho 360 frame của từng cảnh.

| Vị trí | Dữ liệu cần đọc |
|---|---|
| `$session/raw/<run_id>/` | Manifest, stdout, stderr, shader đã nạp, mẫu và artifact gốc |
| `$session/controls/` | Lượt gây lỗi có chủ đích và các lượt đo chi phí quan sát |
| `$derived/dashboard.html`, `dashboard.json`, `report.md` | Tổng hợp cả phiên. Hai hình là `grid.svg` và `frame.svg` |
| `$derived/validation.csv`, `cases.json` | Mỗi dòng là một cặp trạng thái. JSON cho biết vị trí sai đầu tiên |
| `$derived/profile.csv`, `runs.csv`, `comparisons.csv`, `scenes.csv`, `overhead.csv` | Lần lượt là profile, lượt chính, từng cặp, tổng hợp cảnh và đối chứng. Chỉ có bảng tương ứng khi có dữ liệu |
| `$derived/issues.json`, `analysis.json` | Lỗi, lượt bị loại, nguồn, mã thoát và đường dẫn báo cáo từng cảnh |
| `src/blackhole-evaluation/inputs/<id>/<analysis>/<scene>/` | `experiment.json`, hai CSV kiểm chứng, thêm `frames.csv` khi có timing |
| `src/blackhole-evaluation/results/<id>/<analysis>/<scene>/` | Dashboard riêng. blackhole-evaluation dùng `pairs.csv` cho từng cặp, `comparisons.csv` cho tổng hợp |

Để gọi lại riêng CLI cho một cảnh mà không chạy renderer, dùng lệnh sau. blackhole-evaluation tự tạo thư mục kết quả mới và in đường dẫn ra console.

```powershell
$scene = 'static'
python src/blackhole-evaluation/blackhole_evaluation.py benchmark --experiment "inputs/$id/$analysis/$scene/experiment.json"
if ($LASTEXITCODE -ne 0) { throw 'Check the blackhole-evaluation dashboard and issues' }
```

## 8. Đánh giá sai số đầu ra B1 so với B0

**Tiêu chuẩn là trùng bit trên cùng trạng thái.** Ghép đúng suite, frame, tên ca và hash trạng thái. Không so hai frame liền nhau để kết luận B1 đúng hay sai. Hai snapshot cùng dùng Forward Euler nên kết quả này chỉ cho biết B1 giữ được đầu ra B0 trên máy và driver đã kiểm tra. Độ chính xác vật lý của quỹ đạo cần phép thử riêng.

### 8.1. Đọc bảng A và kiểm tra dữ liệu bắt buộc

| Dữ liệu | `diagnostic` | `original` |
|---|---|---|
| 676 đỉnh xyz, 2.500 chỉ số, ma trận gửi và đọc lại, bộ đếm | 19 ca | 3 ca |
| Ảnh lưới RGBA8 800 × 600 sau `drawGrid()` | 19 ca | Không thu |
| Texture compute 200 × 150 và ảnh cuối 800 × 600 | `initial`, `orbit`, `mass_only` | `initial`, `orbit`, `x_only` |
| VBO / EBO / lookup B0 kỳ vọng | 19 / 19 / 19 | 3 / 3 / 3 |
| VBO / EBO / lookup B1 kỳ vọng | 9 / 1 / 1 | 2 / 1 / 1 |

Mỗi lần vẽ phải cập nhật ma trận đúng một lần. B1 tra location ở constructor trước `main()`. Số lookup là giá trị lũy kế ở dòng cuối mỗi suite. Không cộng cột lũy kế.

```powershell
$cases = Import-Csv "$derived/validation.csv"
$cases | Group-Object mode,status | Format-Table Name,Count
$cases | Select-Object mode,case,different_vertices,different_indices,max_abs_dy_m,
    same_matrix,grid_different_pixels,tex_different_pixels,final_different_pixels |
    Format-Table -AutoSize | Out-String -Width 220
```

Mong đợi 19 và 3 dòng `MATCH`. Các cột sai khác bắt buộc đều bằng 0, `same_matrix=1`. Ô ảnh trống chỉ hợp lệ ở ca không yêu cầu ảnh đó. Tệp bắt buộc bị thiếu phải được ghi nhận là thiếu dữ liệu.

### 8.2. Diễn giải từng sai số

| Cột | Ý nghĩa và cách kiểm tra |
|---|---|
| `different_vertices` | Số đỉnh có ít nhất một thành phần xyz khác bit. Tỷ lệ đỉnh sai bằng số đỉnh sai chia 676, nhân 100% |
| `max_abs_dy_m` | Giá trị lớn nhất của `abs(y_B1 - y_B0)` trên 676 đỉnh, đơn vị mét. Chỉ số này bằng 0 vẫn có thể có sai khác x, z hoặc dấu của số 0 |
| `different_indices` | Số phần tử EBO khác nhau. Kiểm cả topology lẫn miền 0–675. Tỷ lệ sai lấy mẫu số 2.500 |
| `matrix_diff`, `uniform_diff`, `same_matrix` | Đếm phần tử sai trong 16 số gửi và 16 số đọc lại. Kiểm cả gửi so với nhận trong từng bản |
| `grid_different_pixels`, `final_different_pixels` | Số pixel có ít nhất một kênh RGBA sai. Mỗi ảnh có 480.000 pixel |
| `tex_different_pixels` | Cùng quy tắc, mẫu số 30.000 pixel cho mỗi texture compute |

Nếu báo tỷ lệ pixel sai cho cả suite, chia tổng số pixel sai cho tổng số pixel của **những ảnh bắt buộc đã thu đủ cùng loại**. Báo riêng số ảnh thiếu. Đếm một pixel sai đúng một lần dù nhiều kênh khác nhau.

### 8.3. Tìm sai khác đầu tiên và kiểm tra đối chứng âm

Khi validation thất bại, báo cáo dẫn xuất có thể chưa được tạo. Xem `$session/validation_gate.json`, `$session/grid.json`, `$session/cases.json` nếu có, sau đó mở `manifest.json` và `stderr.log` của lượt lỗi. Nếu đọc được `cases.json`, mỗi mục chứa `errors`, `counters`, `artifacts` và `diffs` theo tên tệp. `first.index` bắt đầu từ 0, `first.b0` và `first.b1` là byte dạng hex. Với ảnh rộng W, cột là `index % W`, hàng là `floor(index / W)`, gốc dưới trái theo OpenGL.

Ví dụ thực hành trên **đối chứng âm**, nơi B1 cố ý bỏ kiểm tra thay đổi x. Đoạn này chỉ đọc file và không sửa dữ liệu.

```powershell
$negative = Get-Content -Raw -Encoding UTF8 "$session/controls/negative.json" | ConvertFrom-Json
$negative.rows | Where-Object { $_.case -in 'x_only','repeat_x','z_only' } |
    Select-Object case,different_vertices,max_abs_dy_m,b1_vbo,status
$negative.details[8].diffs.'vertices.bin'.first
Get-Content -Encoding UTF8 "$session/controls/detector.json"
```

- `x_only` và `repeat_x` phải có đỉnh sai, `z_only` phải ghi VBO và khớp lại. Trong phiên `intel-b1-03`, số đỉnh sai lần lượt là **674, 674, 0**. Đây là số quan sát của đối chứng, không dùng làm ngưỡng chung.
- Bỏ ảnh `original/1/final.rgba` trên bản sao phải gây `MISSING`. Đảo hai dòng `x_only` và `repeat_x` phải gây `FRAME_ORDER`.
- Đối chứng đạt khi bộ kiểm tra phát hiện đúng lỗi. Không đưa kết quả đối chứng vào bảng sai số B1 chính thức.

## 9. Đánh giá hiệu năng và độ tin cậy của phép đo

Đọc bảng B theo từng lượt, bảng C theo từng cảnh và từng phạm vi. Chỉ dùng `role=main`, `mode=timing`, `instrumentation=primary`, `trace=0`. GPU được đo riêng nên cột `gpu_ms` trong timing để trống.

```powershell
if (Test-Path "$derived/scenes.csv") {
    Import-Csv "$derived/scenes.csv" |
        Where-Object { $_.metric -in 'S_grid','S_frame','delta_fps','delta_p99_ms' } |
        Format-Table scene,metric,pairs,median,minimum,maximum,status -AutoSize
    Import-Csv "$derived/comparisons.csv" |
        Where-Object { $_.grid_reason -or $_.frame_reason } |
        Format-Table pair_id,order,grid_reason,frame_reason -AutoSize
} else {
    Write-Host 'No timing table. Check validation_gate.json and issues.json.'
}
```

### 9.1. Cách tính và cách kết luận

| Đại lượng | Quy tắc |
|---|---|
| CPU grid | Tổng `grid_ns` của 300 frame chia 300 rồi đổi sang ms/lần. Bao gồm cả lần trả về sớm, upload và thời gian chờ trong hàm |
| Average frame time | Tổng `frame_ns` chia 300 rồi đổi sang ms. Biên từ trước `glClearColor` đến sau `glfwPollEvents`, gồm swap |
| Average FPS | `1000 / mean(frame_ms)`. Không lấy trung bình FPS tức thời |
| P99 | Sắp bản sao 300 thời gian khung tăng dần, lấy hạng 297, tương ứng chỉ số 296 từ 0 |
| `q` và `p` | Tỷ lệ đầu vào lưới thay đổi và tỷ lệ thật sự dựng lại. Đối chiếu riêng từng bản với bảng mục 6 |
| `S_grid`, `S_frame` | Trong từng cặp, chia thời gian trung bình B0 cho B1 ở cùng phạm vi. Báo trung vị, min, max và số cặp hợp lệ |
| Chênh lệch | Thời gian và P99 tính B0 trừ B1. FPS tính B1 trừ B0. Giá trị dương biểu thị cải thiện |

Cần **ít nhất 5 cặp hợp lệ cho từng tỷ số ở từng cảnh**. `S > 1` nghĩa là B1 nhanh hơn, `S < 1` nghĩa là B1 chậm hơn. Khoảng min–max cắt 1 cho thấy thứ tự thay đổi giữa các cặp. Khoảng này không phải khoảng tin cậy thống kê. Không gộp frame của nhiều lượt để tính một P99 chung.

Đọc `grid.svg` theo tỷ lệ dựng B1 thực đo trên `static`, `mass10`, `mass50`, `mass100`. Cảnh `camera` đo riêng tác động đổi góc nhìn. Đọc `frame.svg` để xem thời gian trung bình và P99 của cả 5 cảnh. Nếu hình thiếu điểm, kiểm tra số cặp và lý do loại trước khi diễn giải.

### 9.2. Phân biệt nhiễu đồng hồ với sai khác đầu ra

- Mỗi lượt timing có 10.000 cặp đọc đồng hồ rỗng trước và 10.000 cặp sau. Sàn `floor_ns` là giá trị lớn nhất trong hai P99 và hai bước dương nhỏ nhất. Xem `clock.csv` và `manifest.json` của lượt.
- Giữ nguyên mẫu 0 và không trừ sàn. Nếu trung bình không vượt sàn, blackhole-evaluation loại phạm vi đó với `BELOW_RESOLUTION`. Nếu không tìm được bước dương ở một đợt, xem `CLOCK_UNRESOLVED`.
- Xem `overhead.csv` và `instrumentation_sensitive` trong `analysis.json`. Nếu độ lớn trung vị chênh lệch khung primary trừ frame_only của một trong hai bản lớn hơn hoặc bằng độ lớn trung vị chênh lệch khung chính, cần ghi rõ chưa tách được hiệu ứng nhỏ khỏi nhiễu đo. Giá trị null nghĩa là chưa đủ dữ liệu.
- Nếu `S_grid > 1` nhưng `S_frame` gần 1, báo cả số ms tiết kiệm và xem profile. Nếu `S_frame` bị khóa, chỉ kết luận trong phạm vi CPU đủ điều kiện.

## 10. Chẩn đoán khi chạy thủ công

Để tìm lượt lỗi, thực hiện sau khi runner đã dừng.

```powershell
Get-ChildItem -Path "$session/raw/*/manifest.json","$session/controls/*/manifest.json" |
    ForEach-Object { Get-Content -Raw -Encoding UTF8 $_.FullName | ConvertFrom-Json } |
    Where-Object { $_.status -ne 'OK' } |
    Select-Object run_id,status,exit_code,reasons
```

| Dấu hiệu | Cách xử lý |
|---|---|
| `VSYNC_UNVERIFIED` | Kiểm tra `swap_first`, `swap_last` và bằng chứng driver. Muốn đo chính phải chuẩn bị phiên mới theo mục 3 |
| `UBO_UNDERSIZED` | So kích thước yêu cầu/cấp phát ở `ubo1`, `ubo2`, `ubo3`. Giữ snapshot và ghi giới hạn trong báo cáo |
| `WINDOW_EVENT` | Xem `event_flags` trong `samples.csv`. Bit 1 đóng, 2 thu nhỏ, 4 đổi kích thước, 8 mất focus, 16 không hiển thị. Xử lý nguyên nhân trước khi thu lại |
| `MISSING`, `FRAME_ORDER`, `REBUILD_MISMATCH` ngoài đối chứng | Kiểm tra tên ca, vị trí frame, hash input và các tệp của hai phía. Không tự sort hay điền thêm dòng |
| `GATE_HASH`, `ARTIFACT_HASH`, `BUILD_HASH` hoặc `CHECKOUT_DIFF_CHANGED` | Giữ nguyên bằng chứng và xác định tệp thay đổi. Nếu cần thu lại, dùng phiên mới |
| `GPU_PENDING`, `GPU_INVALID`, `GPU_UNSUPPORTED` | Kiểm tra `queries.csv` và `gpu.csv`. Không nội suy thời gian GPU hoặc dùng thời gian CPU thay thế |
| `INSUFFICIENT_PAIRS` | Xem từng cặp bị loại trong `comparisons.csv`. Chưa công bố tỷ số cho phạm vi đó |
| `Already attempted` hoặc thư mục đã tồn tại | Chọn ID phiên mới nếu thu lại. Chọn ID phân tích mới nếu chỉ đọc lại raw |

Mã thoát 0 của EXE xác nhận hoàn thành thu. Quyết định sử dụng dữ liệu thuộc về validation và blackhole-evaluation. Ví dụ một lượt có thể trả 0 nhưng runner vẫn loại vì cửa sổ mất focus.

## 11. Kết thúc và ghi kết luận

Tùy chọn: chỉ trả option về OFF sau khi hoàn thành mọi phiên cần build benchmark. Nếu chỉ đọc báo cáo cũ và chưa bật benchmark thì bỏ qua khối này.

```powershell
Invoke-B1Checked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=OFF')
Invoke-B1Checked cmake @('--build','--preset','MSVC-Release','--parallel','4')
Invoke-B1Checked python @('benchmarks/b0_b1/generate.py','--check')
$after = Get-ChildItem src/baseline,src/cpu_hotpath -Recurse -File -Force | Get-FileHash
if (Compare-Object $before $after -Property Path,Hash) { throw 'Snapshot bytes changed' }
```

Lưu cả thư mục phiên khi cần bàn giao. Git bỏ qua dữ liệu sinh ra. Khi viết kết luận, ghi rõ bốn phần sau.

1. **Điều kiện chạy** gồm ID phiên, ID phân tích, SHA checkout và snapshot, máy, driver, cấu hình build, VSync và giới hạn UBO.
2. **Sai khác đầu ra** gồm số ca khớp trên 19 và 3, sai khác đỉnh, chỉ số, ma trận, pixel từng loại, độ lệch y lớn nhất và kết quả đối chứng âm.
3. **Hiệu năng từng cảnh** gồm số cặp hợp lệ, CPU ms/lần, thời gian khung, FPS, P99, tỷ số và khoảng min–max. Ghi lý do nếu bị khóa.
4. **Giải thích từ profile** gồm stage chiếm nhiều thời gian, số mẫu GPU có dữ liệu và ảnh hưởng của nhiễu đo. Phân biệt quan sát với giả thuyết về nguyên nhân.

### Tài liệu đối chiếu

- [Thiết kế và bảng điểm đo B1](B1_performance_validation.md)
- [Nhật ký thực nghiệm Windows và giới hạn đã gặp](B1_verification.md)
- [Hợp đồng dữ liệu blackhole-evaluation](../../src/blackhole-evaluation/DU_LIEU.md)
- [Cấu hình chung của blackhole-evaluation](../../src/blackhole-evaluation/configs/protocol.json) và [lịch B1](../../benchmarks/b0_b1/protocol.json)
- [Yêu cầu B-01, B-03, P-01, P-02, E-01, E-02](../architecture/AGENT_REQUIREMENTS.md) cho phạm vi đề cương trang 1–2 và 4–7
