# Đo tay toàn khung hình B2/A trên Windows x64 và giao thức cho B3

**CHƯA ĐO – chờ người dùng thực hiện trên Windows**

**Mỗi lần đo do bạn điều khiển.** Bạn tạo phiên, mở đúng EXE, nhấn F8, thao tác trên cửa sổ, nhấn F9 rồi tự chạy lệnh phân tích. Chương trình ghi thời gian từng khung giữa các thao tác đó. Không cần bấm đồng hồ bằng tay. Không có lệnh chạy cả loạt hay tự chọn dữ liệu.

[Build và test](#build) · [Driver](#driver) · [Trace số học](#trace) · [Profile/static](#profile) · [Kiểm query](#queries) · [Phân tích](#analysis) · [Batch](#batch) · [Sự cố](#troubleshoot)

## 1. Chọn phép đo trước khi chạy

| Câu hỏi | Chọn `mode` | Cảnh |
|---|---|---|
| Toàn khung trung bình bao nhiêu ms, FPS và P99 là bao nhiêu? | `timing` | `static` trước, `camera` sau |
| CPU tốn thời gian ở phần nào, compute shader tốn bao lâu? | `profile` | Từng cảnh riêng |
| Mỗi tia cần bao nhiêu bước, RHS và phép kiểm tra cầu? | `workload` | Từng cảnh riêng |

Đề xuất tối thiểu cho B2 là 5 lượt `timing` hợp lệ mỗi cảnh để tổng hợp, thêm một lượt `profile` và một lượt `workload` mỗi cảnh để chẩn đoán ban đầu. Tổng cộng 14 lượt do bạn tự mở và điều khiển nếu thu đủ ngay lần đầu. Đây là kế hoạch lấy mẫu, chưa có số liệu thực nghiệm.

Dùng cùng máy, driver và chế độ nguồn. Cắm nguồn với laptop. Đóng ứng dụng nền nặng, trình ghi hình và overlay. Trong lúc đo timing, tắt debugger và mọi profiler. Giữ mặc định B2/A, h = 1/32, FOV 60°, cửa sổ và framebuffer 800 × 600, compute 200 × 150, Gravity tắt.

**Tách hai loại kiểm tra.** [Trace B2](#trace) dùng tia chỉ định để kiểm độ đúng. [Đo toàn khung](#profile) dùng cửa sổ thật; nên bắt đầu bằng **profile/static** để kiểm ba cặp GPU. Có thể thực hiện độc lập. Chỉ chấp nhận `BlackHole3D_fixed_step_dp5` Release, **không** dùng `BlackHole3D` phát triển. Không ghép kết quả trace, replay, ví dụ hay test vào số đo tay.

<a id="build"></a>

## 2. Kiểm mã, build Windows và thử ngoại tuyến

Mở **Developer PowerShell for VS 2026** x64 tại gốc repo. Dùng cùng phiên PowerShell từ đây; mỗi khối ngắn chạy riêng và trở về gốc. Các lệnh CMake dưới đây dành cho shell độc lập. Trong VS Code dùng CMake Tools với cùng preset, thư mục build, cấu hình và target. Cần Windows x64, MSVC C++20, CMake ≥ 4.2, vcpkg, Git có lịch sử snapshot, Python 3.12 và OpenGL 4.3 cho các lượt chạy thật.

### 2.1. Môi trường và snapshot

```powershell
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:B1_GL_TESTS = '0'
$env:B2_GL_TESTS = '0'
$build = 'build/b2-frame'
$ev = 'src/blackhole-evaluation'
$run = 'benchmarks/b1/run.py'
$target = 'BlackHole3D_fixed_step_dp5'
$exe = "$target.exe"
$driver = $null
git branch --show-current
$sha = git rev-parse HEAD
if ($LASTEXITCODE) { throw 'Git HEAD' }
$sha
git status --short
git diff --stat HEAD
git cat-file -e 'f5fef575128729595c6e8fa7d01d06db9240570c^{commit}'
if ($LASTEXITCODE) { throw 'Thieu lich su B0/B1' }
cmake --version
if (-not $env:VCPKG_ROOT -or -not (Test-Path "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake")) {
    throw 'Dat VCPKG_ROOT tro toi ban cai vcpkg'
}
if (!(Test-Path 'build/eval/Scripts/python.exe')) {
    py -3.12 -m venv build/eval
    if ($LASTEXITCODE) { throw 'Tao venv' }
}
$py = (Resolve-Path 'build/eval/Scripts/python.exe').Path
& $py --version
& $py -m pip install -r "$ev/requirements.txt"
if ($LASTEXITCODE) { throw 'Kiem tra Python va dependencies' }
& $py benchmarks/b1/generate.py --check
if ($LASTEXITCODE) { throw 'Snapshot B0/B1' }
& $py benchmarks/b1/check_b2.py --check
if ($LASTEXITCODE) { throw 'Snapshot B2' }
& $py $run --help
& $py $run b2 --help
& $py $run b2-analyze --help
& $py $run frame-prepare --help
& $py $run frame-analyze --help
& $py "$ev/blackhole_evaluation.py" batch --help
```

Đối chiếu nhánh `research/blackhole-b2-dp5`, SHA thực và **mọi** thay đổi chưa commit. [21fb040](https://github.com/quocthaile/black_hole/tree/21fb040a204ef1fa14001efab0985b4d469171ee) là **đầu vào** trước khi tách target, không mặc định là SHA bản mới. Nếu thiếu lịch sử, dùng bản clone đủ lịch sử. Hai lệnh kiểm phải trả 0: 11 tệp B0/B1, đúng 4 tệp B2 với CRLF chuẩn hóa về LF. Lệch hash, thừa tệp hoặc thiếu lệnh trong trợ giúp: dừng, đối chiếu lại checkout, không sửa manifest chuẩn để vượt kiểm tra.

### 2.2. Build riêng B2 và đối chiếu runtime

```powershell
cmake --preset msvc-vs2026 -B build/b2-frame
if ($LASTEXITCODE) { throw 'Configure B2' }
cmake --build build/b2-frame --config Release --target BlackHole3D_fixed_step_dp5
if ($LASTEXITCODE) { throw 'Build B2' }
$bin = (Resolve-Path "$build/bin/Release/BlackHole3D_fixed_step_dp5").Path
Get-Item "$build/$target.vcxproj","$bin/$exe","$bin/glew32.dll","$bin/glfw3.dll"
$assets = 'geodesic.comp','grid.vert','grid.frag'
foreach ($name in $assets) {
    $source = Get-FileHash "src/fixed_step_dp5/$name" -Algorithm SHA256
    $staged = Get-FileHash "$bin/$name" -Algorithm SHA256
    if ($source.Hash -ne $staged.Hash) { throw "Sai shader $name" }
    $staged
}
```

Mong đợi EXE, hai DLL và ba shader khớp từng byte ở `build/b2-frame/bin/Release/BlackHole3D_fixed_step_dp5/`. Sai hoặc thiếu: kiểm vcpkg x64, cấu hình, đường dẫn và build lại target, không chép tệp thủ công. Trong Visual Studio chọn thủ công **BlackHole3D_fixed_step_dp5** làm Startup Project khi kiểm B2. Mặc định của repo vẫn là **BlackHole3D**.

### 2.3. Kiểm độc lập và mã sinh (không chạy replay)

```powershell
cmake --build build/b2-frame --config Release --target BlackHole3D
if ($LASTEXITCODE) { throw 'Build phat trien' }
cmake --build $build --config Release --target BlackHole3D_baseline BlackHole3D_cpu_hotpath
if ($LASTEXITCODE) { throw 'Build B0/B1' }
cmake --build $build --config Release
if ($LASTEXITCODE) { throw 'Build chung' }
$bench = 'build/b2-profile-check'
cmake --preset msvc-vs2026 -B $bench -DBLACK_HOLE_B1_BENCHMARK=ON
if ($LASTEXITCODE) { throw 'Configure ON' }
cmake --build $bench --config Release --target B0_profile B1_profile
if ($LASTEXITCODE) { throw 'Build profile' }
& $py benchmarks/b1/tests/test_gpu_scope.py --generated "$bench/generated/b1"
if ($LASTEXITCODE) { throw 'Kiem tra moc GPU' }
Select-String -Path "$bench/generated/b1/B0/measured.cpp","$bench/generated/b1/B1/measured.cpp",`
    "src/fixed_step_dp5/black_hole.cpp" -Pattern 'glDrawElements\(|glDispatchCompute\(|glDrawArrays\(' -Context 4,4
```

Với `BLACK_HOLE_B1_BENCHMARK=OFF` (mặc định khi cấu hình mới) có bốn target; nếu tái dùng cache, kiểm cờ trong `CMakeCache.txt`. Mỗi EXE nằm trong `bin/Release/<target>/` riêng. Với ON, đối chiếu **cả hai** tệp sinh và host B2 với [bảng ba lệnh](#queries): đúng cặp mốc trong hàm vẽ, không bọc helper cũ hoặc dispatch một nhóm của trace. Sai vị trí thì dừng trước khi đo. Trên nhánh B2 chỉ kiểm tĩnh bản sinh B0/B1. Các lệnh replay `prepare`, `validate`, `timing`, `profile` của [quy trình khác](HUONG_DAN_BENCHMARK_B1.md) vẫn ràng buộc nhánh `research/bottleneck-corrected`, không dùng để thu B2.

Kiểm riêng khả năng build sạch và cách ly shader (tùy chọn, cần thêm thời gian và dung lượng). Target sau dùng bản sao tạm, không mở ứng dụng. Nếu sai, xem log của bước build và kiểm từng thư mục runtime; không chỉnh snapshot để thử:

```powershell
cmake --build $bench --config Release --target b2_build_check
if ($LASTEXITCODE) { throw 'Build hoac cach ly shader that bai' }
```

### 2.4. Hồi quy phần mềm không có OpenGL

```powershell
& $py -m unittest discover -s benchmarks/b1/tests -v
if ($LASTEXITCODE) { throw 'Collector' }
Push-Location $ev
try {
    & $py -m unittest discover -s tests -v
    if ($LASTEXITCODE) { throw 'Evaluation' }
} finally { Pop-Location }
$tmp = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString('N')))).FullName
cl /nologo /EHsc /std:c++20 /utf-8 /UNDEBUG benchmarks/b1/tests/frame_state.cpp "/Fo$tmp/state.obj" "/Fe$tmp/state.exe"
if ($LASTEXITCODE) { throw 'Compile state' }
& "$tmp/state.exe"
if ($LASTEXITCODE) { throw 'State' }
cl /nologo /EHsc /std:c++20 /utf-8 /UNDEBUG benchmarks/b1/tests/gpu_queries.cpp "/Fo$tmp/gpu.obj" "/Fe$tmp/gpu.exe"
if ($LASTEXITCODE) { throw 'Compile fake GL' }
& "$tmp/gpu.exe" "$tmp/queries.csv"
if ($LASTEXITCODE) { throw 'Fake GL' }
& $py benchmarks/b1/tests/test_gpu_reader.py "$tmp/queries.csv"
if ($LASTEXITCODE) { throw 'Doc query gia lap' }
git diff --check
if ($LASTEXITCODE) { throw 'Diff' }
```

Đạt khi không có lỗi hoặc assert; test tích hợp GL bị bỏ qua có chủ ý. Nếu thiếu `cl`, mở lại Developer PowerShell x64 và khởi tạo lại biến ở §2.1. Hai EXE test chạy không cần renderer, chỉ ghi dữ liệu tạm. Không dùng CSV giả lập làm phiên đo.

<a id="driver"></a>

## 3. Xác minh driver

Đối chiếu thông tin máy thật trước khi thu:

```powershell
$env:COMPUTERNAME
Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,PNPDeviceID,CurrentRefreshRate
powercfg /getactivescheme
Get-Item -LiteralPath "$bin/$exe"
```

Ghi mã máy, trạng thái cắm nguồn, gói nguồn, màn hình và tần số quét. Trên máy nhiều GPU, kiểm GPU engine của tiến trình ở lượt tương tác riêng và đối chiếu với `gl_renderer` trong startup sau thu. Không suy GPU thực chạy chỉ từ danh sách adapter.

1. Mở bảng điều khiển của GPU đang chạy `BlackHole3D_fixed_step_dp5.exe`. Kiểm cả cấu hình chung và cấu hình ứng dụng trỏ tới EXE Release vừa build.
2. Dùng thiết lập để ứng dụng điều khiển VSync. Tắt giới hạn FPS của driver nếu muốn đo không giới hạn. Ghi chính xác VRR đang bật, tắt hay không được phần cứng hỗ trợ. Nếu không xác định được, giữ trạng thái chưa xác minh.
3. Lưu ảnh hoặc bản xuất thực tế trong `build/`, định dạng PNG, JPG, PDF hoặc ZIP. Ảnh phải cho thấy cấu hình chung và hồ sơ đúng đường dẫn EXE (gộp ZIP nếu cần); ảnh của `BlackHole3D.exe` không xác nhận B2. Không chụp nội dung nhạy cảm.
4. Chỉ chạy khối sau khi **đã xác nhận** VSync do ứng dụng điều khiển ở cả hai nơi và driver không giới hạn FPS. Nếu chưa đủ bằng chứng, bỏ qua khối này và dùng chế độ chẩn đoán ở §5.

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
    applications = @{ 'BlackHole3D_fixed_step_dp5.exe' = 'application' }
    fps_limit = $false
    vrr = $vrr
    evidence = $proof
} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $driver -Encoding utf8
Get-Content -LiteralPath $driver
```

Dùng lại hồ sơ driver chỉ khi thiết lập, đường dẫn EXE và bằng chứng vẫn đúng. Phải kiểm thêm swap interval thực tế do chương trình ghi. Nội dung JSON riêng lẻ không xác nhận driver.

<a id="trace"></a>

## 4. Kiểm độ đúng B2 (độc lập với đo khung)

**Chỉ chạy khi muốn thu trace thật.** Lệnh `b2` tự mở bản sao `BlackHole3D_fixed_step_dp5.exe --trace` từ archive của phiên; không dùng F8/F9. Không coi thời gian của trace là FPS.

```powershell
$traceId = 'b2-' + [guid]::NewGuid().ToString('N')
$traceSession = "benchmarks/results/$traceId"
& $py $run b2 --session $traceSession --build $build
if ($LASTEXITCODE) { throw "Kiem tra $traceSession/raw/B2 va stderr.log" }
Get-Content -LiteralPath "$traceSession/raw/B2/startup.txt"
Get-Item "$traceSession/raw/B2/manifest.json","$traceSession/raw/B2/steps.csv","$traceSession/index.json"
```

Kiểm target, `capture_id`, cấu hình Release, GPU và shader thực nạp. Mã 0 ở đây mới xác nhận thu xong. Tiếp theo chạy ngoại tuyến trên chính ID đó:

```powershell
$traceAnalysis = 'a-' + [guid]::NewGuid().ToString('N')
& $py $run b2-analyze --session $traceSession --analysis-id $traceAnalysis
$traceCode = $LASTEXITCODE
if ($traceCode -notin 0,1) { throw "Ho so sai: xem $traceSession/derived/$traceAnalysis" }
$traceReport = "$ev/results/$traceId/$traceAnalysis/b2"
Import-Csv "$traceReport/solvers.csv" | Format-Table case,h,checkpoints,passed,max_xyz,max_angle
Import-Csv "$traceReport/errors.csv" | Group-Object h,case | Format-Table Name,Count
Import-Csv "$traceReport/events.csv" | Format-Table case,h,event,object,lambda_error,passed
Import-Csv "$traceReport/convergence.csv" | Format-Table
if (Test-Path "$traceReport/b2_lock.json") { Get-Content "$traceReport/b2_lock.json" }
Invoke-Item "$traceReport/dashboard.html"
```

Đây là **yêu cầu**, không phải kết quả: ở **mỗi** mức `1/32` và `1/64`, cần ba tia radial/circle/inclined với 33 + 33 + 17 = 83 mốc λ, năm ca capture/escape/sphere_hit/sphere_miss/disk. Đọc số nhóm, ngưỡng, sai số từng mốc, nhãn và ID giao đầu, sai số λ cùng số RHS ở hai mức. Chỉ khi tham chiếu R0 và mọi kiểm tra hai mức đều đạt mới có `b2_lock.json` chọn h = 1/32 cho lần thu này; đó không phải manifest nguồn. Mã 1: giữ sai lệch, không kết luận đạt. Xem [Data Protocol](../../src/blackhole-evaluation/DU_LIEU.md#b2).

<a id="profile"></a>

## 5. Chuẩn bị một lượt profile/static

Đầu tiên, chạy khối sau để chọn chế độ. Với lượt sau, chỉ đổi hai giá trị, thí dụ `$mode = 'timing'` hoặc `$mode = 'workload'` và `$scene = 'static'` hoặc `$scene = 'camera'`. **Chạy lại toàn bộ §5–8 cho từng lượt** để luôn dùng ID mới. Nếu thiếu bằng chứng thật hoặc đã thay đổi driver, đặt `$driver = $null`; lượt đó chỉ để chẩn đoán.

```powershell
$mode = 'profile'
$scene = 'static'
$id = 'frame-' + [guid]::NewGuid().ToString('N')
$session = "benchmarks/results/$id"
$driverArgs = @()
if ($driver) { $driverArgs = @('--driver',$driver) }
& $py $run frame-prepare --session $session --build $build --variant B2 --mode $mode --scene $scene @driverArgs
if ($LASTEXITCODE) { throw "Kiem tra $session va thong bao loi" }
$plan = Get-Content -LiteralPath "$session/plan.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$plan | Format-List session_id,capture_id,variant,target,schema,mode,scene,gpu_scope,runtime,build_id,branch,checkout_sha,dirty_paths
$scope = if ($mode -ceq 'profile') { 'gl_command_v1' } else { 'none' }
$snapshotHash = (Get-FileHash 'benchmarks/b1/b2_snapshot.json' -Algorithm SHA256).Hash
if ($plan.gpu_scope -cne $scope -or $plan.b2_snapshot_sha256 -ne $snapshotHash) { throw 'Sai scope hoac snapshot' }
$plan.settings
$plan.machine
$plan.driver_override
if ($plan.target -cne $target -or $plan.variant -cne 'B2' -or $plan.schema -cne 'manual-frame-v2' -or
    $plan.runtime -ne $bin -or $plan.session_id -cne $id -or $plan.checkout_sha -cne $sha -or
    $plan.mode -cne $mode -or $plan.scene -cne $scene) { throw 'Sai plan' }
foreach ($name in @($exe,'glew32.dll','glfw3.dll') + $assets) {
    $hash = (Get-FileHash -LiteralPath "$bin/$name" -Algorithm SHA256).Hash
    if ($hash -ne $plan.runtime_hash.$name) { throw "Sai hash $name" }
}
```

`frame-prepare` chỉ ghi kế hoạch, bản sao build và khóa dùng một lần, **chưa mở EXE**. Kiểm cả nhánh, trạng thái Git, hash, A = 000 (adaptive, early termination, LOD), h = 1/32, ngân sách 8.192, biên 1,0625 và 40 theo rₛ. Profile phải có `gl_command_v1`; timing và workload là `none`. Sai thì dừng, kiểm lại checkout và build rồi dùng ID mới. Không sửa plan, khóa hay raw.

## 6. Tự mở đúng EXE

Chạy duy nhất lệnh mở cửa sổ dưới đây. Chờ EXE đóng rồi mới phân tích.

```powershell
$bin = (Resolve-Path "$build/bin/Release/BlackHole3D_fixed_step_dp5").Path
$fullSession = (Resolve-Path $session).Path
Push-Location $bin
try {
    & .\BlackHole3D_fixed_step_dp5.exe --manual-frame "$fullSession"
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

Không Alt+Tab, thu nhỏ, resize, chạy profiler hay chỉnh driver giữa lượt. Không nhấn F9 trước khi đủ mẫu. Mỗi phiên chỉ mở một lần. Nếu EXE báo lỗi, kiểm tệp chẩn đoán của đúng phiên trước khi tiếp tục.

## 7. Kiểm hồ sơ gốc sau khi EXE đóng

```powershell
$raw = "$session/raw/frame"
Get-ChildItem -LiteralPath $raw
Get-Item "$session/index.json","$session/index.sig","$raw/manifest.json","$raw/clock.csv"
$index = Get-Content "$session/index.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if ($index.plan_sha256 -ne (Get-FileHash "$session/plan.json").Hash -or
    $index.manifest_sha256 -ne (Get-FileHash "$raw/manifest.json").Hash) { throw 'Sai hash chi muc' }
Get-Content "$session/index.json","$raw/manifest.json","$raw/startup.txt"
Import-Csv "$raw/events.csv" | Format-Table
$frames = @(Import-Csv "$raw/frames.csv")
if ($frames.Count -ne 360) { throw 'Thieu khung' }
for ($i=0; $i -lt 360; $i++) {
    if ([int]$frames[$i].frame -ne $i -or [int]$frames[$i].warmup -ne [int]($i -lt 60)) {
        throw "Sai thu tu khung $i"
    }
}
if (@(Import-Csv "$raw/clock.csv").Count -ne 10000) { throw 'Kiem tra hieu chuan dong ho' }
if ((Test-Path "$raw/queries.csv") -ne ($mode -eq 'profile')) { throw 'Sai loai ho so query' }
```

Mong đợi `READY → F8 → READY_TO_SAVE → F9 → END` tại số khung 0, 0, 360, 360, 360. Đối chiếu thời gian UTC, nguồn `renderer`, `manual`, trạng thái `OK`, target, hash host, build, `gl_renderer`, GPU, kích thước UBO, cửa sổ, camera, swap và cờ lỗi với plan. Nếu sai hoặc EXE thoát khác 0, ghi lý do; có thể phân tích để chẩn đoán, không công bố.

<a id="queries"></a>

### 7.1. Chỉ cho profile: ba cặp mốc ở B0, B1 và B2

| Stage / chỉ số | Trong hàm | Lệnh duy nhất giữa hai timestamp | Đồng hồ CPU bọc cả hàm |
|---|---|---|---|
| 0 · `grid` / `gpu_grid_ns` | `drawGrid` | `glDrawElements(...)` | `draw_grid_ns` |
| 1 · `compute` / `gpu_compute_ns` | `dispatchCompute` | `glDispatchCompute(groupsX, groupsY, 1)` của toàn ảnh | `dispatch_cpu_ns` |
| 2 · `quad` / `gpu_quad_ns` | `drawFullScreenQuad` | `glDrawArrays(...)` | `quad_cpu_ns` |

Kiểm cặp `gpuBegin`/`gpuEnd` trong mã ở §2.3 và [Collector](../../benchmarks/b1/gpu.hpp). Setup program, VAO, texture, uniform, blend, depth nằm ngoài cặp mốc. Cặp compute nằm **sau** upload UBO và bind image, **trước** barrier. Không đo `renderScene`, trace, snapshot, tương tác, trước F8, lúc chờ F9, timing hay workload. Khi GPU hỗ trợ, mỗi khung profile phát 6 timestamp. C++ chỉ đọc kết quả 64-bit khi cả hai đầu đã sẵn sàng, thăm dò từ khung phát + 8, thử lại nếu cần. Đuôi đọc sau cùng có `read_frame=360`, giới hạn chờ 2 giây. Đây không phải khung render thứ 361.

```powershell
if ($mode -cne 'profile') { throw 'Chi kiem khoi nay voi profile' }
$manifest = Get-Content "$raw/manifest.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$startup = Get-Content "$raw/startup.txt" -Encoding UTF8
if ($plan.gpu_scope -cne 'gl_command_v1' -or $manifest.gpu_scope -cne 'gl_command_v1' -or
    $startup -cnotcontains 'gpu_scope=gl_command_v1' -or $startup -cnotcontains "target=$target") {
    throw 'Sai pham vi hoac target'
}
$q = @(Import-Csv "$raw/queries.csv")
if ($q.Count -ne 1080) { throw 'Can 360 x 3 dong khoang do' }
$stages = 'grid','compute','quad'
for ($j=0; $j -lt $q.Count; $j++) {
    $r = $q[$j]
    $i = [int][Math]::Floor($j/3)
    if ($r.frame -cne "$i" -or $r.stage -cne $stages[$j%3]) { throw "Sai khoa dong $j" }
    if ($r.read_frame -ne '') {
        $read = [int]$r.read_frame
        if ($read -gt 360 -or ($read -ne 360 -and $read -lt ($i+8))) { throw "Sai read_frame dong $j" }
    }
    if ($r.available -ceq '1') {
        if ($r.reason -or '' -in @($r.start_ns,$r.stop_ns,$r.elapsed_ns,$r.read_frame)) {
            throw "Thieu dau moc dong $j"
        }
        # Decimal giu chinh xac so nguyen timestamp 64 bit.
        $delta = [decimal]$r.stop_ns - [decimal]$r.start_ns
        if ($delta -lt 0 -or $delta -ne [decimal]$r.elapsed_ns) { throw "Sai elapsed dong $j" }
    } elseif ($r.available -cne '0' -or !$r.reason -or $r.elapsed_ns -ne '') {
        throw "Sai ly do thieu dong $j"
    }
}
$q | Group-Object stage,available,reason | Format-Table Name,Count
$main = @($q | Where-Object { [int]$_.frame -ge 60 -and $_.available -ceq '1' })
$main | Group-Object stage | Format-Table Name,Count
Write-Host "Khoang hop le trong 300 khung chinh: $($main.Count)/900"
```

Số dòng không phải số kết quả: tối đa 300 mẫu chính cho mỗi stage. `GPU_UNSUPPORTED` hoặc `GPU_ALLOCATION_FAILED`: không có phép đo; `GPU_PENDING`: quá hạn; `GPU_MISSING`: thiếu mốc phát. `GPU_REVERSED` hoặc `GPU_OVERFLOW`: giữ hai đầu để kiểm nhưng bỏ thời lượng; kiểm thêm `counter_bits`. `GPU_OFF` dành cho profile B0/B1 tắt query. Để trống thời lượng thiếu, không điền 0. Khối trên giúp kiểm tay; bộ đọc vẫn phải xác minh đầy đủ, kể cả chữ ký.

<a id="analysis"></a>

## 8. Phân tích ngoại tuyến

Sau F9 và sau khi EXE đã đóng, kiểm `raw/frame/`, `index.json` và `index.sig`. Phân tích một lượt bằng ID mới.

```powershell
$analysis = 'a-' + [guid]::NewGuid().ToString('N')
& $py $run frame-analyze --session $session --analysis-id $analysis
$code = $LASTEXITCODE
Write-Host "Ma phan tich = $code"
$report = "$ev/results/$id/$analysis/frame"
if (Test-Path "$report/dashboard.html") { Invoke-Item "$report/dashboard.html" }
if (Test-Path "$report/summary.csv") { Import-Csv "$report/summary.csv" | Format-List }
if ($code -notin 0,1) { throw "Xem $session/derived/$analysis va dashboard" }
Import-Csv "$report/metrics.csv" | Format-Table
Import-Csv "$report/frames.csv" | Select-Object -Skip 60 -First 3 | Format-List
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

**Profile.** Xem `metrics.csv` để đọc trung bình từng công đoạn, số mẫu có dữ liệu và tổng số lần dựng lại lưới trong 300 khung chính. `objects_ns`, `grid_ns`, `matrix_ns`, `draw_grid_ns`, `dispatch_cpu_ns`, `quad_cpu_ns`, `swap_ns`, `poll_ns` dùng đồng hồ CPU. `gpu_grid_ns`, `gpu_compute_ns`, `gpu_quad_ns` dùng cặp timestamp GPU. Không cộng CPU với GPU hoặc khoảng con với khoảng cha. Kiểm từng ô trống và cột lý do. Đồng hồ CPU có thể gồm cả chi phí phát query. Timestamp đo khoảng trên dòng lệnh GPU, chịu ảnh hưởng phụ thuộc dữ liệu và lịch thực thi, không phải thời gian cô lập của riêng shader. Không lấy FPS ở đây.

**Workload.** Kiểm P = 30.000 và M = 2 với cảnh mặc định. M không tính lỗ đen. Để kiểm trung bình mỗi tia, chia từng tổng đếm của khung cho P thực (không đếm invocation đệm). `accepted` đếm bước hoàn chỉnh, `rejected` bằng 0 với A, `rhs` gồm 6 lần mỗi bước nhận và cả chi phí bước lỗi dở dang. `sphere_tests` là số ứng viên cầu đã xét. `errors` và `budget` đếm tia lỗi và tia hết ngân sách. Đọc `steps_per_ray` và `rhs_per_ray` trong bảng khung phân tích. Không suy tốc độ từ RHS hoặc suy độ chính xác từ FPS.

<a id="batch"></a>

## 9. Ghi nhật ký, lặp bằng tay và tổng hợp

Ghi một dòng cho mỗi lần thử, kể cả lần lỗi. Chưa có số đo thì ghi **CHƯA ĐO**, không điền số giả.

| Phiên | ID phân tích | Chế độ | Cảnh | Trạng thái | Mẫu hợp lệ | Ghi chú |
|---|---|---|---|---|---|---|
| | | | | | | |

Quay lại §5 để chủ động mở lượt mới. Không chọn lượt nhanh nhất, không loại lượt chậm hợp lệ. Nếu lỗi thu thì tạo ID mới và giữ lý do của lượt cũ.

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
if ($chosen -in $members.session_id) { throw 'Trung phien' }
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
Import-Csv "$ev/results/$batchId/summary.csv" | Format-Table session_id,mode,scene,eligible,status,reason
if (Test-Path "$ev/results/$batchId/groups.csv") { Import-Csv "$ev/results/$batchId/groups.csv" | Format-Table }
```

`summary.csv` giữ từng lượt thủ công. `batch.csv` liệt kê từng chỉ số và liên kết báo cáo con. `groups.csv` chỉ xuất khi có timing đủ điều kiện. Đọc trung vị và min–max của từng chỉ số giữa các lượt trong nhóm có cùng máy, GPU, driver, target, bản dựng, phạm vi, biến thể, cấu hình và cảnh. Nhóm dưới 5 lượt hiện **CHƯA ĐỦ LƯỢT**, chưa kết luận. Không gộp khung để tính lại P99. Một lần thu chỉ chọn một ID phân tích. ID phiên hoặc lần thu trùng sẽ làm batch bị từ chối.

**Chuẩn bị cho B3.** Hiện chỉ chấp nhận B2, cấu hình A, ba cờ adaptive, early termination và LOD đều tắt. DP5 bước cố định chưa dùng `atol`, `rtol`, `h_min`, `h_max` nên các cột này trống. Giữ h = 1/32, tối đa 8.192 bước, biên bắt 1,0625 và thoát 40 theo rₛ. Khi B3 được triển khai, thu lại A và B bằng tay trên cùng build **phát triển** có cả hai cấu hình, ghi đúng target, SHA, build và cấu hình mỗi lượt. Không thế lượt A đó bằng số đo B2 đã chốt. Ghép A/B bằng tay theo cặp chỉ định, có thể đảo thứ tự bằng tay. Chỉ so tốc độ trên cảnh tĩnh cùng đầu vào và gắn kết quả kiểm định độ chính xác solver riêng khi đã có bằng chứng. Chỉ mô tả hành vi tương tác khi hai đường chuột khác nhau.

<a id="troubleshoot"></a>

## 10. Profiling bằng tay và xử lý bất thường

Nếu muốn xác định nơi CPU tốn thời gian, build `cmake --build $build --config RelWithDebInfo --target BlackHole3D_fixed_step_dp5`. Mở Visual Studio Performance Profiler, chọn CPU Usage, đúng `BlackHole3D_fixed_step_dp5.exe` RelWithDebInfo, thư mục làm việc chứa shader và PDB cùng build. Dùng ứng dụng tương tác bình thường, tự bắt đầu và dừng profiler. Thu cảnh tĩnh và cảnh đổi góc riêng. Chọn vùng sau khởi động, xem Call Tree, Total CPU, Self CPU, lưu phiên và ảnh. Gắn nhãn chẩn đoán. Không lấy tỷ lệ mẫu CPU để suy ra FPS.

Khi cần CPU/GPU utilization, RAM, VRAM, dùng lượt riêng với công cụ giám sát trên máy. Ghi thời điểm, PID, đúng GPU, đơn vị và loại bộ nhớ. Với GPU tích hợp, tách bộ nhớ chia sẻ và bộ nhớ chuyên dụng. Nếu thiếu bộ đếm thì ghi lý do. Tắt công cụ trước lượt timing.

| Dấu hiệu | Xử lý |
|---|---|
| Không có `READY`, không nhận F8 | Xác nhận đúng EXE mới, thư mục shader, `--manual-frame` và plan. |
| `VSYNC_UNVERIFIED` hoặc FPS sát tần số màn hình | Kiểm VSync đầu/cuối, driver và giới hạn FPS. Không suy nguyên nhân chỉ từ FPS. Đo phiên mới sau khi chỉnh. |
| F9 trước F8, F9 sớm, thiếu F9 hoặc thiếu khung | `MISSING_F8`, `EARLY_F9` hoặc phiên dở không có chỉ mục ký: không bù mẫu. Mở lượt mới, chỉ nhấn F9 ở READY TO SAVE. |
| Mất focus, thu nhỏ, resize | Không dùng phiên đó. Kiểm cửa sổ và framebuffer đều 800 × 600, bỏ overlay, giữ focus suốt lượt mới. |
| Camera không đổi | Xem `changed_frames` và `horizontal_moves`. Với cảnh camera phải kéo trái theo chiều ngang trong RECORDING; cảnh static phải đứng yên. |
| Shader cũ, sai EXE hoặc dự án | Kiểm đúng thư mục target và ba hash ở §2.2; configure và build lại, sau đó lập plan mới. |
| UBO thiếu dung lượng hoặc layout sai | So kích thước yêu cầu/cấp trong startup và phiên bản shader. Với B2 cần 112, 16 và 528 byte; dừng nếu sai. Không dùng số toàn khung B0/B1 có UBO thiếu làm đối chứng. |
| Thiếu timestamp GPU | Xem số query hợp lệ và driver. Để trống chỉ số thiếu. Không thay bằng thời gian CPU. |
| Sai hash hoặc ID trùng | Kiểm đúng build, EXE, shader và raw. Không sửa tệp gốc để ép qua kiểm tra. |
| Chỉ có trace ba tia, ảnh chụp hay báo cáo test | Ghi **CHƯA ĐO** cho hiệu năng toàn khung. |

**Hồ sơ cũ.** Tại [21fb040](https://github.com/quocthaile/black_hole/tree/21fb040a204ef1fa14001efab0985b4d469171ee), B2 dùng `BlackHole3D.exe` và timestamp bọc cả hàm. Muốn phân tích lại, dùng **checkout riêng đúng SHA của phiên**, công cụ tương ứng và cây bằng chứng nguyên vẹn ở đúng vị trí, kể cả `.frame-locks` cho đo tay; chọn ID phân tích mới. Không sửa raw, gán `gl_command_v1` cho phiên cũ hoặc trộn vào batch mới. Cùng ranh giới timestamp cũng chưa đủ để so tốc độ giữa replay B0/B1 và đo tay B2: phải xét UBO, focus, VSync, cảnh, mô hình vật lý và loại công việc.
