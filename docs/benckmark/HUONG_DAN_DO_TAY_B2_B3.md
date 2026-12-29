# Đo tay toàn khung hình B2/A trên Windows x64 và giao thức cho B3

**CHƯA ĐO – chờ người dùng thực hiện trên Windows**

**Mỗi lần đo do bạn điều khiển.** Bạn tạo phiên, mở đúng EXE, nhấn F8, thao tác trên cửa sổ, nhấn F9 rồi tự chạy lệnh phân tích. Chương trình ghi thời gian từng khung giữa các thao tác đó. Không cần bấm đồng hồ bằng tay. Không có lệnh chạy cả loạt hay tự chọn dữ liệu.

## 1. Chọn phép đo trước khi chạy

| Câu hỏi | Chọn `mode` | Cảnh |
|---|---|---|
| Toàn khung trung bình bao nhiêu ms, FPS và P99 là bao nhiêu? | `timing` | `static` trước, `camera` sau |
| CPU tốn thời gian ở phần nào, compute shader tốn bao lâu? | `profile` | Từng cảnh riêng |
| Mỗi tia cần bao nhiêu bước, RHS và phép kiểm tra cầu? | `workload` | Từng cảnh riêng |

Đề xuất tối thiểu cho B2 là 5 lượt `timing` hợp lệ mỗi cảnh để tổng hợp, thêm một lượt `profile` và một lượt `workload` mỗi cảnh để chẩn đoán ban đầu. Tổng cộng 14 lượt do bạn tự mở và điều khiển nếu thu đủ ngay lần đầu. Đây là kế hoạch lấy mẫu, chưa có số liệu thực nghiệm.

Dùng cùng máy, driver và chế độ nguồn. Cắm nguồn với laptop. Đóng ứng dụng nền nặng, trình ghi hình và overlay. Trong lúc đo timing, tắt debugger và mọi profiler. Giữ mặc định B2/A, h = 1/32, FOV 60°, cửa sổ và framebuffer 800 × 600, compute 200 × 150, Gravity tắt.

## 2. Chuẩn bị một lần cho bản build cần đo

Mở PowerShell tại thư mục gốc repo đã có mã đo. Cần Git đủ lịch sử, VS 2026 có C++, CMake ≥ 4.2, `VCPKG_ROOT`, OpenGL 4.3 và Python 3.12. Dùng cùng cửa sổ PowerShell cho các bước sau. Đọc từng khối, không ghép thành script lặp.

```powershell
git branch --show-current
git rev-parse HEAD
git status --short
cmake --version
$env:VCPKG_ROOT
$env:PYTHONUTF8 = '1'
$build = 'build/b2-frame'
$ev = 'src/blackhole-evaluation'
$run = 'benchmarks/b1/run.py'
$driver = $null
if (!(Test-Path 'build/eval/Scripts/python.exe')) {
    py -3.12 -m venv build/eval
    if ($LASTEXITCODE) { throw 'Tao moi truong Python' }
}
$py = (Resolve-Path 'build/eval/Scripts/python.exe').Path
& $py -m pip install -r "$ev/requirements.txt"
if ($LASTEXITCODE) { throw 'Cai thu vien' }
& $py benchmarks/b1/generate.py --check
if ($LASTEXITCODE) { throw 'Snapshot B0/B1 khong khop' }
cmake --preset msvc-vs2026 -B $build
if ($LASTEXITCODE) { throw 'Configure' }
cmake --build $build --config Release --target BlackHole3D
if ($LASTEXITCODE) { throw 'Build BlackHole3D' }
$bin = (Resolve-Path "$build/bin/Release/BlackHole3D").Path
& $py $run --help
```

Kiểm tra SHA đúng bản đã bổ sung chức năng và `--help` có `frame-prepare`, `frame-analyze`. Nếu thiếu, dừng và kiểm tra nhánh. `run.py timing` và `run.py profile` hiện là quy trình tự chạy B0/B1. `run.py b2` thu trace số học. Cả ba đều không dùng để thu hiệu năng toàn khung bằng tay.

## 3. Xác minh driver

1. Mở bảng điều khiển của GPU đang chạy `BlackHole3D.exe`. Kiểm cả cấu hình chung và cấu hình ứng dụng trỏ tới EXE Release vừa build.
2. Dùng thiết lập để ứng dụng điều khiển VSync. Tắt giới hạn FPS của driver nếu muốn đo không giới hạn. Ghi chính xác VRR đang bật, tắt hay không được phần cứng hỗ trợ. Nếu không xác định được, giữ trạng thái chưa xác minh.
3. Lưu ảnh hoặc bản xuất thực tế trong `build/`, định dạng PNG, JPG, PDF hoặc ZIP. Không chụp nội dung nhạy cảm không cần thiết.
4. Chỉ chạy khối sau khi **đã xác nhận** VSync do ứng dụng điều khiển ở cả hai nơi và driver không giới hạn FPS. Nếu chưa đủ bằng chứng, bỏ qua khối này và dùng chế độ chẩn đoán ở bước 4.

```powershell
$proof = Read-Host 'Nhap ten tep bang chung thuc te da luu trong build'
if ([IO.Path]::GetFileName($proof) -ne $proof -or !(Test-Path -LiteralPath "build/$proof" -PathType Leaf)) {
    throw 'Kiem tra lai ten tep bang chung'
}
$vrr = Read-Host 'Nhap VRR thuc te (on, off, unsupported)'
if ($vrr -cnotin 'on','off','unsupported') { throw 'Chua xac minh VRR' }
$driver = 'build/driver-b2-' + [guid]::NewGuid().ToString('N') + '.json'
@{
    global = 'application'
    applications = @{ 'BlackHole3D.exe' = 'application' }
    fps_limit = $false
    vrr = $vrr
    evidence = $proof
} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $driver -Encoding utf8
Get-Content -LiteralPath $driver
```

Dùng lại hồ sơ driver chỉ khi thiết lập, đường dẫn EXE và bằng chứng vẫn đúng. Phải kiểm thêm swap interval thực tế do chương trình ghi. Nội dung JSON riêng lẻ không xác nhận driver.

## 4. Tạo đúng một lượt

Nhập `timing` và `static` cho lần đầu. Mỗi lượt mới thực hiện lại phần này với ID mới. Khối lệnh chỉ chuẩn bị hồ sơ và chưa mở renderer.

```powershell
$mode = Read-Host 'Chon timing, profile hoac workload'
$scene = Read-Host 'Chon static hoac camera'
if ($mode -cnotin 'timing','profile','workload') { throw 'Sai mode' }
if ($scene -cnotin 'static','camera') { throw 'Sai scene' }
$id = 'frame-' + [guid]::NewGuid().ToString('N')
$session = "benchmarks/results/$id"
$prep = @($run,'frame-prepare','--session',$session,'--build',$build,
          '--variant','B2','--mode',$mode,'--scene',$scene)
if ($driver) { $prep += @('--driver',$driver) }
& $py @prep
if ($LASTEXITCODE) { throw "Kiem tra $session va thong bao loi" }
$fullSession = (Resolve-Path $session).Path
Get-Content -LiteralPath "$session/plan.json"
```

Nếu chưa xác minh driver hoặc bằng chứng đã hết hiệu lực, đặt `$driver = $null` **trước** khi tạo lượt. Chỉ dùng hồ sơ thiếu bằng chứng để chẩn đoán. Kiểm tra `session_id`, mode, scene, EXE, SHA, cờ `000`, build Release và điều kiện máy trước bước 5.

## 5. Tự mở EXE và thao tác trên cửa sổ

Chạy duy nhất lệnh mở cửa sổ dưới đây. Chờ EXE đóng rồi mới phân tích.

```powershell
Push-Location $bin
try {
    & .\BlackHole3D.exe --manual-frame "$fullSession"
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
Write-Host "EXE exit code = $exitCode"
```

| Trạng thái | Việc bạn thực hiện |
|---|---|
| `READY` | Giữ focus trên cửa sổ mô phỏng và chờ hình ổn định. Kiểm đúng cảnh. Đưa chuột vào bên trong cửa sổ. Chưa đo ở trạng thái này. |
| Bắt đầu | Nhấn và thả **F8** một lần. Không đổi cửa sổ. |
| `WARMUP` | Giữ nguyên trạng thái ban đầu trong 60 khung khởi động. Các khung này được lưu để kiểm tra nhưng loại khỏi thống kê. |
| `RECORDING` · `static` | Không di chuyển camera, không bấm chuột, không cuộn và không bật Gravity trong 300 khung chính. |
| `RECORDING` · `camera` | Giữ chuột trái và kéo ngang qua lại đều tay giữa khoảng 1/4 và 3/4 chiều rộng cửa sổ, giữ con trỏ trong cửa sổ. Không cuộn, không nhấn G hoặc chuột phải. Giữ cùng cách thao tác ở các lượt sau. Nếu cửa sổ đo quá ngắn và chưa kịp thao tác, ghi rõ và kiểm số khung có chuyển động. |
| `READY TO SAVE` | Thả chuột. Nhấn và thả **F9** để xác nhận lưu, chờ ứng dụng kết thúc. Thời gian chờ F9 nằm ngoài 300 khung thống kê. |
| Lỗi hoặc muốn hủy | Nhấn Esc hoặc đóng cửa sổ. Ghi lý do trong nhật ký. Giữ ID và hồ sơ dở. Tạo phiên mới nếu muốn đo lại. |

Không Alt+Tab, thu nhỏ, resize, chạy profiler hay chỉnh driver giữa lượt. Không nhấn F9 trước khi đủ mẫu. Với `profile` và `workload`, quay về bước 4, chọn đúng chế độ, tạo ID mới rồi tự thực hiện lại bước 5. Nếu EXE báo lỗi, kiểm tệp chẩn đoán của đúng phiên trước khi tiếp tục.

## 6. Xác minh và phân tích ngoại tuyến

Sau F9 và sau khi EXE đã đóng, kiểm `raw/frame/`, `index.json` và `index.sig`. Phân tích một lượt bằng ID mới.

```powershell
Get-ChildItem -LiteralPath "$session/raw/frame"
$analysis = 'a-' + [guid]::NewGuid().ToString('N')
& $py $run frame-analyze --session $session --analysis-id $analysis
$code = $LASTEXITCODE
Write-Host "Ma phan tich = $code"
$report = "$ev/results/$id/$analysis/frame"
if (Test-Path "$report/dashboard.html") { Invoke-Item "$report/dashboard.html" }
if (Test-Path "$report/summary.csv") { Import-Csv "$report/summary.csv" | Format-List }
Write-Host "Ghi lai session=$id analysis=$analysis"
```

Kiểm nguồn `renderer`, chế độ `manual`, thời điểm F8/F9, đủ khung 0–359, mốc 60–359 có đúng 300 mẫu, không có sự kiện cửa sổ bất thường. Xem SHA, GPU, driver, VSync và trạng thái hợp lệ. Mã 0 nghĩa là hồ sơ hợp lệ trong phạm vi ghi trên báo cáo, kể cả lượt chỉ chẩn đoán. Mã 1 dành cho kết quả hợp lệ nhưng **KHÔNG ĐẠT** tiêu chí đã công bố. Mã 2 là **KHÔNG HỢP LỆ**. Giao thức hiện chưa đặt ngưỡng FPS. Chỉ đưa lượt phù hợp vào bảng chính. Chấm lại một phiên với ID phân tích khác không làm tăng số lần đo.

| Kết quả cần đọc | Cách hiểu |
|---|---|
| `frame_ms` | Thời gian trung bình một vòng render có swap, tính bằng ms. |
| `fps` | 1.000 chia cho `frame_ms`. Đây là thông lượng vòng render. |
| `p99_ms` | Giá trị thứ 297 khi sắp tăng 300 thời gian khung hợp lệ. Chỉ số cao phản ánh những khung chậm. |
| `grid_ns` và `draw_grid_ns` | Chi phí CPU xử lý lưới và gửi lệnh vẽ lưới, theo hai phạm vi riêng. |
| `dispatch_cpu_ns` và `gpu_compute_ns` | CPU gọi dispatch và GPU thực thi compute. Không cộng hai số để tính thời gian khung. |
| `P`, bước/tia, RHS/tia | Đọc từ lượt workload. Kiểm P thực với 200 × 150 pixel. Không tính số tia từ tổng số invocation gồm cả vùng đệm. |

### Tệp cần giữ và cách đọc

- `benchmarks/results/<id>/plan.json` giữ SHA và nhánh Git, tệp đang sửa, cấu hình A, máy, driver, hash bản dựng và khóa công khai. `build/` trong phiên lưu mã, dự án, shader, EXE và DLL đối chiếu. Kiểm đúng GPU đang chạy trong `gl_renderer` so với thiết lập driver, nhất là máy có hai GPU.
- Giữ nguyên `benchmarks/results/.frame-locks/<id>` cùng phiên. EXE kiểm đường dẫn, hash bản dựng, thư viện đã nạp và plan, sau đó tiêu thụ `ready.key` một lần. Không sao chép hay khôi phục khóa. Chỉ mục ký bằng Windows CNG ràng buộc plan và manifest. Kiểm tra này phát hiện sửa dữ liệu rồi tính lại hash sau khi thu. Máy và tài khoản chuẩn bị phải đáng tin cậy. Chữ ký không chứng minh ai đã nhấn phím.
- `raw/frame/` có `opened.txt`, `startup.txt`, `loaded/`, `events.csv` (UTC theo mili giây từ Unix epoch), `clock.csv`, `frames.csv`, `manifest.json` và riêng profile có `queries.csv`. `opened.txt` là dấu mở ban đầu. Nếu bị ngắt trước khi ghi xong `index.json` và `index.sig`, lượt dở không thể công bố. Không tạo lại tệp hoặc sửa raw. Không đưa raw, ảnh thiết lập, khóa, bản dựng hay kết quả cá nhân vào Git.
- `derived/<analysis>/` lưu lệnh và log. Bản sao tại `src/blackhole-evaluation/inputs/<id>/<analysis>/frame/` phải khớp raw. Báo cáo tại `results/<id>/<analysis>/frame/` trong cùng cây đánh giá gồm `dashboard.html`, `dashboard.json`, `manifest.json`, `summary.csv`, `metrics.csv`, `frames.csv` và `batch_entry.json`. Nếu hồ sơ sai, xem lý do trong dashboard và log. Phân tích lại bằng ID mới.
- `frame-analyze` tự gọi `blackhole_evaluation.py frame --variant B2 --experiment inputs/<id>/<analysis>/frame/experiment.json --out results/<id>/<analysis>/frame`. Đây là bước ngoại tuyến. Không dùng CSV rời, replay, trace, demo, fixture, ảnh hay phiên khác để bổ sung số thiếu.

**Timing.** Khoảng đo từ ngay trước `glClearColor` đến ngay sau `glfwPollEvents`, gồm cả swap. Đây là thời gian vòng lặp, không đo độ trễ hiển thị. Chỉ chấm khung 60–359. Với N = 300 và S là tổng ns, `frame_ms = S/(N × 10^6)`, `fps = N × 10^9/S`. P99 dùng thứ hạng `ceil(0,99 × N)` từ 1. Không trừ sàn đồng hồ. `CLOCK_RESOLUTION` báo chỉ số dưới sàn hoặc không xác định được sàn. `VSYNC_UNVERIFIED` báo thiếu bằng chứng driver hoặc không xác nhận được swap interval 0 ở hai đầu. Các lượt này chỉ để chẩn đoán, cột `eligible` phải là `True` để vào nhóm timing.

**Profile.** Xem `metrics.csv` để đọc trung bình từng công đoạn, số mẫu có dữ liệu và tổng số lần dựng lại lưới trong 300 khung chính. `objects_ns`, `grid_ns`, `matrix_ns`, `draw_grid_ns`, `dispatch_cpu_ns`, `quad_cpu_ns`, `swap_ns`, `poll_ns` dùng đồng hồ CPU. `gpu_grid_ns`, `gpu_compute_ns`, `gpu_quad_ns` dùng cặp timestamp GPU. Không cộng CPU với GPU hoặc khoảng con với khoảng cha. Kiểm từng ô trống và cột lý do. Không lấy FPS ở đây.

**Workload.** Kiểm P = 30.000 và M = 2 với cảnh mặc định. M không tính lỗ đen. `accepted` đếm bước hoàn chỉnh, `rejected` bằng 0 với A, `rhs` gồm 6 lần mỗi bước nhận và cả chi phí bước lỗi dở dang. `sphere_tests` là số ứng viên cầu đã xét. `errors` và `budget` đếm tia lỗi và tia hết ngân sách. Đọc `steps_per_ray` và `rhs_per_ray` trong bảng khung phân tích. Không suy tốc độ từ RHS hoặc suy độ chính xác từ FPS.

## 7. Ghi nhật ký, lặp bằng tay và tổng hợp

Ghi một dòng cho mỗi lần thử, kể cả lần lỗi. Chưa có số đo thì ghi **CHƯA ĐO**, không điền số giả.

| Phiên | ID phân tích | Chế độ | Cảnh | Trạng thái | Mẫu hợp lệ | Ghi chú |
|---|---|---|---|---|---|---|
| | | | | | | |

Quay lại bước 4 để chủ động mở lượt mới. Không chọn lượt nhanh nhất, không loại lượt chậm hợp lệ. Nếu lỗi thu thì tạo ID mới và giữ lý do của lượt cũ.

Để tổng hợp, mỗi báo cáo đã xác minh có `batch_entry.json` gồm đúng sáu trường định danh. Chỉ định từng cặp ID bạn đã kiểm tra. Mỗi lần thêm đúng một phần tử. Không dùng lệnh quét tìm phiên gần nhất.

```powershell
$members = @()
```

Chạy khối dưới bằng tay một lần cho mỗi phiên B2 được chọn. Không đặt lại `$members` giữa các lần thêm.

```powershell
$chosen = Read-Host 'Session ID da kiem'
$chosenAnalysis = Read-Host 'Analysis ID da kiem'
$entry = "$ev/results/$chosen/$chosenAnalysis/frame/batch_entry.json"
$item = Get-Content -LiteralPath $entry -Raw -Encoding utf8 -ErrorAction Stop | ConvertFrom-Json
if ($item.session_id -ne $chosen -or $item.analysis_id -ne $chosenAnalysis -or $item.command -ne 'frame' -or $item.variant -ne 'B2') {
    throw 'Sai ho so'
}
$members += $item
$members | Format-Table session_id,analysis_id,variant
```

Xem lại danh sách rồi chạy lệnh tổng hợp. `batch` chỉ đọc và tính lại trên dữ liệu đã có.

```powershell
if ($members.Count -eq 0) { throw 'Chua chon phien' }
$batchId = 'manual-' + [guid]::NewGuid().ToString('N')
@{ batch_id = $batchId; sessions = $members } | ConvertTo-Json -Depth 6 |
    Set-Content -LiteralPath "$ev/inputs/$batchId.json" -Encoding utf8
& $py "$ev/blackhole_evaluation.py" batch --batch "inputs/$batchId.json" --out "results/$batchId"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiem tra lai danh sach va du lieu goc' }
Invoke-Item "$ev/results/$batchId/dashboard.html"
```

`summary.csv` giữ từng lượt thủ công. `batch.csv` liệt kê từng chỉ số và liên kết báo cáo con. `groups.csv` chỉ xuất khi có timing đủ điều kiện. Đọc trung vị và min–max của từng chỉ số giữa các lượt trong nhóm có cùng máy, GPU, driver, bản dựng, biến thể, cấu hình và cảnh. Nhóm dưới 5 lượt hiện **CHƯA ĐỦ LƯỢT**, chưa kết luận. Không gộp khung để tính lại P99. Một lần thu chỉ chọn một ID phân tích. ID phiên hoặc lần thu trùng sẽ làm batch bị từ chối.

**Chuẩn bị cho B3.** Hiện chỉ chấp nhận B2, cấu hình A, ba cờ adaptive, early termination và LOD đều tắt. DP5 bước cố định chưa dùng `atol`, `rtol`, `h_min`, `h_max` nên các cột này trống. Giữ h = 1/32, tối đa 8.192 bước, biên bắt 1,0625 và thoát 40 theo rₛ. Khi B3 được triển khai, thu lại A và B bằng tay trên cùng build. Ghép A/B bằng tay theo cặp chỉ định, có thể đảo thứ tự bằng tay. Chỉ so tốc độ trên cảnh tĩnh cùng đầu vào và gắn kết quả kiểm định độ chính xác solver riêng khi đã có bằng chứng. Chỉ mô tả hành vi tương tác khi hai đường chuột khác nhau.

## 8. Profiling bằng tay và xử lý bất thường

Nếu muốn xác định nơi CPU tốn thời gian, build `cmake --build $build --config RelWithDebInfo --target BlackHole3D`. Mở Visual Studio Performance Profiler, chọn CPU Usage, đúng `BlackHole3D.exe` RelWithDebInfo, thư mục làm việc chứa shader và PDB cùng build. Dùng ứng dụng tương tác bình thường, tự bắt đầu và dừng profiler. Thu cảnh tĩnh và cảnh đổi góc riêng. Chọn vùng sau khởi động, xem Call Tree, Total CPU, Self CPU, lưu phiên và ảnh. Gắn nhãn chẩn đoán. Không lấy tỷ lệ mẫu CPU để suy ra FPS.

Khi cần CPU/GPU utilization, RAM, VRAM, dùng lượt riêng với công cụ giám sát trên máy. Ghi thời điểm, PID, đúng GPU, đơn vị và loại bộ nhớ. Với GPU tích hợp, tách bộ nhớ chia sẻ và bộ nhớ chuyên dụng. Nếu thiếu bộ đếm thì ghi lý do. Tắt công cụ trước lượt timing.

| Dấu hiệu | Xử lý |
|---|---|
| Không có `READY`, không nhận F8 | Xác nhận đúng EXE mới, thư mục shader, `--manual-frame` và plan. |
| `VSYNC_UNVERIFIED` hoặc FPS sát tần số màn hình | Kiểm VSync đầu/cuối, driver và giới hạn FPS. Không suy nguyên nhân chỉ từ FPS. Đo phiên mới sau khi chỉnh. |
| Mất focus, thay đổi kích thước, thiếu F9 hoặc thiếu khung | Giữ hồ sơ bất thường, ghi lý do, mở phiên mới bằng tay. |
| Thiếu timestamp GPU | Xem số query hợp lệ và driver. Để trống chỉ số thiếu. Không thay bằng thời gian CPU. |
| Sai hash hoặc ID trùng | Kiểm đúng build, EXE, shader và raw. Không sửa tệp gốc để ép qua kiểm tra. |
| Chỉ có trace ba tia, ảnh chụp hay báo cáo test | Ghi **CHƯA ĐO** cho hiệu năng toàn khung. |
