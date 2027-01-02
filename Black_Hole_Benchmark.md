# Black Hole • Thu số liệu khóa luận trên bản sửa UBO từ b547c0ee

Windows x64 · dGPU đã chọn · MSVC Release · Python 3.12

Bản thực hành điều chỉnh từ [quy trình trong repository](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md) tại `b547c0eed6ba3873c8dee88467aa730df4740414`. B0/B1 hiện là biến thể sửa ABI, không phải snapshot giống từng byte. Chưa có số đo mới hay xác nhận layout từ driver dGPU. Phân biệt ba trường hợp trước khi bắt đầu:

- **Đo mới:** build từ worktree chứa bản sửa, dùng tag mới và xác nhận điều kiện thực tế. Không ghép lượt trước và sau sửa UBO.
- **Tiếp tục:** mở đúng tag, mức P và phiên đang dở. Không gọi lại prepare trên phiên đã tồn tại; giữ cả manifest, mã thoát và stderr của lượt lỗi.
- **Chấm lại:** dùng raw cũ với analysis ID mới. Kết quả lịch sử bị thiếu UBO không trở thành timing toàn khung hợp lệ sau khi sửa mã.

**Giới hạn hiện tại:** `integrity` chuyển sai khác nội dung B0/B1 so với blob lịch sử thành cảnh báo ở generator. Tên nhánh, checkout và diff là thông tin truy vết; replay không yêu cầu một tên nhánh cụ thể, kể cả khi HEAD tách rời. Các kiểm tra build, GPU, B2, precision, frame, batch, chữ ký và ticket vẫn hoạt động. Việc nhận nhánh không xác nhận số liệu hợp lệ.

## Lịch thực hiện

| Đợt | Hành động | Khi nào chuyển bước |
|---|---|---|
| 1 | §01–02, checkout riêng, build, test, GPU | Đủ runtime và bằng chứng driver. Lưu tag để tiếp tục. |
| 2 | §03–04, B0 và B0/B1 replay | Ghi riêng sai số vật lý, tương đương đầu ra và quyền công bố từng phạm vi timing. |
| 3 | §05–06, reference, B1.5, B2 và Precision Trade-off | B2 có khóa hợp lệ. Nếu kernel bị chặn, ghi lý do và chuyển sang §07. |
| 4 | §07–09, P3 | 12 phiên chẩn đoán, 42 phiên F8/F9. Kiểm 8 tỷ số rồi đóng gói §11 trước khi đổi lưới. |
| 5 | §09.1, P1, P2, P4, P5 | Mỗi mức thêm 4 phiên chẩn đoán và 14 phiên F8/F9. Chấm và đóng gói từng mức. |
| 6 | §09.1 và §10–11 | Khôi phục P3, ghép 5 batch, lưu cả thư mục trend và kiểm bảng số liệu. |

### Phạm vi cần đo lại và bằng chứng phải giữ

| Phần | Thu gì | Điều kiện để dùng số liệu |
|---|---|---|
| §03 | B0_initial và B0_euler, mỗi probe một phiên mới | Kiểm GPU, số mẫu và lỗi vật lý; giữ nguyên cả kết quả vật lý không đạt. Không suy ra FPS từ probe. |
| §04 | 19 + 3 ca tương đương và đối chứng âm; profile; 6 cặp timing mỗi cảnh, gồm đối chiếu primary/frame_only theo lịch | 60 frame warmup + 300 frame đo; xét riêng grid_valid và frame_valid. Không hạ giới hạn 60.000 bước để lấy timing. |
| §05 | R0 DOP853, B1.5 CPU FP64 (498 checkpoint); B2 ở h và half (83 checkpoint và 5 ca sự kiện mỗi mức) | Không lấy B0/B1 làm reference. Nếu tái sử dụng B2, chỉ tham chiếu phiên thật đã chấm, không gọi là số đo mới. |
| §06 | 4 tổ hợp precision; đối chiếu FP32 với B2; timing kernel 6 cặp/mức, 30.000 tia, chunk 3.000 | Kiểm checkpoint và liên kết phiên trước khi timing. Không nhập kernel timing vào bảng FPS renderer. |
| §07–09 | Tại P3: trace và ảnh cho A–F; 30 timing, 6 workload, 6 profile | Hồi quy B2→A bằng dữ liệu thật. Ghép đúng 5 khối xoay; tính AF trực tiếp từ cặp trong khối. F8/F9 là thao tác tay. |
| §09.1 | Tại mỗi mức P1/P2/P4/P5: A/B, 10 timing, 2 workload, 2 profile, 2 trace và 2 ảnh | 5 cặp đủ theo lịch mỗi mức; không gộp timing giữa các mức. Khôi phục P3 sau cùng. |
| §10–11 | FPS theo tổng thời gian, P99 theo hạng 297/300, tỷ số theo cặp; PerfMon riêng nếu báo cáo tài nguyên | Không cộng thời gian CPU và GPU, không điền 0 cho timestamp thiếu. Lưu raw, diff, điều kiện máy, lý do loại và số cặp thực; không đóng gói khóa riêng. |
| Phụ lục A/B | Nếu báo cáo renderer B2 độc lập: 14 phiên F8/F9 static/camera. Phụ lục B chỉ dùng chẩn đoán | Không dùng phiên B2 thay cấu hình A, không tính vào 98 phiên development; không dùng lượt chẩn đoán thay lượt chính. |

**Giữ nguyên Visual Studio CPU profiling đã đo.** Trong báo cáo, ghi SHA, máy, build và scene của hồ sơ đó nếu biết. Nếu khác điều kiện, dùng để giải thích hot path lịch sử. Giữ các lượt profile của chương trình vì chúng có GPU timestamp. R0 và B1.5 là kiểm chứng số học. Chỉ các lượt timing đủ điều kiện tham gia tính tốc độ renderer.

98 lượt F8/F9 là lịch dự kiến cho development gồm 70 timing, 14 workload và 14 profile. Chưa tính lượt bù, thu tài nguyên hoặc phụ lục A. Dùng tag mới cho mỗi mức. Giữ nguyên mã nguồn ngoài hai kích thước do công cụ chọn P thay đổi. Đọc §10 trước khi chọn bảng cho báo cáo.

## 01 · Dùng worktree chứa bản sửa UBO

Mở Developer PowerShell x64 tại gốc worktree đã sửa. Trên máy đo khác, chuyển đúng revision **và cả diff nếu chưa commit**. Không clone hoặc checkout riêng commit gốc: bản đó vẫn cấp 592 byte. Không dùng lại cây build cũ của một checkout khác.

Nếu vcpkg đã cài ở C:\vcpkg và biến môi trường chưa có, đặt `$env:VCPKG_ROOT = 'C:\vcpkg'`. Chạy lần lượt từng khối. Khi có lỗi, kiểm log của bước đó trước khi tiếp tục. Không chạy lại toàn bộ từ đầu với cùng tag.

### 01.1 · Khai báo chung

Đợt mới dùng tag tự sinh. Để tiếp tục đợt cũ, gõ đúng tag đã lưu khi được hỏi. Ghi lại tag, đường dẫn và SHA mà lệnh in ra.

```powershell
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$root = git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0 -or !$root) { throw 'Hãy mở thư mục black_hole' }
Set-Location -LiteralPath $root
$root = (Get-Location).Path
$env:BLACK_HOLE_BENCHMARK_POLICY = 'integrity'
$sha = git rev-parse HEAD
git status --short
$tag = Read-Host 'Tag cũ để tiếp tục, hoặc Enter để tạo đợt mới'
if (!$tag) { $tag = 'dgpu-' + (Get-Date -Format 'yyyyMMdd-HHmmss') }
if ($tag -cnotmatch '^[A-Za-z0-9_-]{1,40}$') { throw 'Kiểm tra tag' }
$build = 'build/msvc-vs2026'
$run = 'benchmarks/run.py'
$ev = 'src/blackhole-evaluation'
$cli = "$ev/blackhole_evaluation.py"
$raw = 'benchmarks/results'
$prefix = "$raw/$tag"
$aid = 'verify'
$b2Analysis = $null
$studyLevel = $null
$py = Join-Path $root 'build/evaluation/Scripts/python.exe'
$notes = Join-Path $root "build/$tag"
New-Item -ItemType Directory -Force -Path $notes | Out-Null
if (!(Test-Path "$notes/checkout.txt")) {
    git rev-parse HEAD | Set-Content "$notes/checkout.txt"
    git status --short | Set-Content "$notes/worktree.txt"
    git diff --binary "--output=$notes/checkout.diff" HEAD
    if ($LASTEXITCODE) { throw 'Không lưu được diff của đợt đo' }
}
$cpuRoot = $root
$cpuRun = $run
$cpuTools = 'benchmarks/b0_b1'
$replay = "$prefix-replay"
$b2 = "$prefix-b2"
$pre = "$prefix-precision-check"
$timed = "$prefix-precision-timing"
$frameDriver = "build/$tag-driver-development.json"
$cpuDriver = "build/$tag-driver-replay.json"
$schedule = "$notes/frame-schedule.csv"
$flags = @{ A='000'; B='100'; C='010'; D='110'; E='011'; F='111' }
function Invoke-BHChecked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Lỗi $LASTEXITCODE khi chạy $Program $Arguments" }
}
function Read-BHJson([string]$Path) {
    Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
}
function Get-BHReport([string]$Session, [string]$Kind, [string]$Analysis = $aid) {
    "$ev/results/$(Split-Path $Session -Leaf)/$Analysis/$Kind"
}
function Assert-BHNew([string]$Path) {
    if (Test-Path -LiteralPath $Path) { throw "Đã tồn tại $Path. Chọn ID khác khi thu mới." }
}
"Tag = $tag | B3 = $root | HEAD = $sha | Replay = $cpuRoot"
if (!(Test-Path "$notes/host.txt")) {
    "Tag=$tag HEAD=$sha" | Set-Content "$notes/host.txt" -Encoding utf8
    Get-CimInstance Win32_Processor | Select-Object Name | Out-File "$notes/host.txt" -Append -Encoding utf8
    Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | Out-File "$notes/host.txt" -Append -Encoding utf8
    powercfg /getactivescheme | Out-File "$notes/host.txt" -Append -Encoding utf8
    Copy-Item "$ev/configs/development.json" "$notes/config-at-start.json"
}
```


<a id="resume"></a>

### 01.2 · Tiếp tục đợt đang làm

- **Đo mới** đi đến §02. Mỗi lần thu tạo một `session_id` duy nhất. Mỗi lần chấm lại cùng dữ liệu dùng `analysis_id` mới, chẳng hạn `review2`. Tên dạng `<tag>-A-trace` cho biết đợt đo, cấu hình và việc đã làm.
- **Mở PowerShell mới** chạy lại §01.1 với tag cũ. Nếu đã có build và môi trường tương thích, giữ nguyên chúng. Nạp lại §05.2 để tạo `$base` và `$lock`, §07.1 để đọc lại `$first` trước khi đo tiếp, §08.2 để nạp hàm mở phiên. Bỏ qua các lệnh thu đã chạy. Nạp lại các hàm trong mục đang dùng. Các đoạn kiểm đọc lại manifest từ đĩa. Chỉ chạy khối thu cho phiên chưa tồn tại.
- **Đã có B2, precision hay kernel ở tag khác**, gán lại đường dẫn tương ứng trước bước cần dùng. Các dòng chú thích là mẫu đặt tên phiên. Thay chúng bằng ID trên máy. Xác nhận đường dẫn thật và ID phân tích của B2. Hai tên phiên tự chúng chưa chứng minh kết quả đạt.

```powershell
# Chỉ dùng khi đã xác nhận các phiên này có trên máy.
# $b2 = "$raw/<tag-cu>-b2"
# $timed = "$raw/<tag-cu>-precision-timing"
# $pre = "$raw/<ID-precision-check-da-co>"
# $b2Analysis = 'verify'
Get-ChildItem -LiteralPath $raw -Directory -ErrorAction SilentlyContinue |
    Select-Object -Property @('Name','LastWriteTime')
```

`--snapshot-session` luôn nhận **thư mục phiên B2 gốc**. `--b2-lock` nhận tệp khóa của phiên đó. `--precision-session` nhận phiên kiểm precision. Không truyền phiên kernel vào lệnh hồi quy. Nếu nguồn, EXE, shader, cấu hình hoặc driver đã đổi, giữ nguyên hồ sơ cũ và xác nhận tương thích trước khi ghép. Khi lệch định danh, tạo đợt mới cho phần bị ảnh hưởng.

<a id="build"></a>

## 02 · Build Release và xác nhận dGPU

### 02.1 · Cài môi trường và kiểm snapshot

Cần Windows x64, Visual Studio 18 2026 với Desktop development with C++, CMake ≥ 4.2, vcpkg, Python 3.12 x64 và driver OpenGL 4.3 Core. Dùng bản Release. Trong VS Code, chọn cùng configure preset, build preset và cây build như bên dưới. Tránh build đồng thời trong hai công cụ.

```powershell
if (!$env:VCPKG_ROOT -or !(Test-Path "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake")) {
    throw 'Kiểm tra VCPKG_ROOT, ví dụ C:\vcpkg'
}
Invoke-BHChecked cmake @('--version')
if (!(Test-Path $py)) { Invoke-BHChecked py @('-3.12','-m','venv','build/evaluation') }
Invoke-BHChecked $py @('-m','pip','install','-r',"$ev/requirements.txt")
Invoke-BHChecked $py @('-m','pip','install','-r','benchmarks/b2/precision/requirements.txt')
Invoke-BHChecked $py @('-c','import sys; print(sys.version,sys.executable,sys._base_executable)')
& $py -m pip freeze | Set-Content "$notes/packages.txt" -Encoding utf8
Invoke-BHChecked $py @('benchmarks/b0_b1/generate.py','--check')
Invoke-BHChecked $py @('benchmarks/b2/check_snapshot.py','--check')
```

Kích thước Objects phía CPU sau sửa là 784 byte: mass bắt đầu tại byte 528, mỗi phần tử cách nhau 16 byte. Kiểm tra biên dịch không thay thế truy vấn driver. Với replay, lưu cả ba cặp required/allocated; chỉ xác nhận bản sửa khi ubo3 là 784,784 và gl_status là OK. Camera cần 80 byte; cấp 128 byte không phải lỗi thiếu bộ nhớ. Probe Euler dùng tia định hướng, không dùng kết quả của probe làm bằng chứng layout cho replay.

Nếu chỉ gói Python bổ sung cho Precision gặp lỗi, ghi `BLOCKED` ở §06. Tiếp tục các bước độc lập khi môi trường cơ sở đã đạt. Generator kiểm 7 file B0, 4 file B1. B2 có manifest riêng và thay đổi trả màu cuối shader ở [shader B2](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/fixed_step_dp5/geodesic.comp). Kiểm hash và kiểm số học là hai việc riêng.

### 02.2 · Build một lần cho B0–B3

```powershell
$replayTargets = @('B0_validation','B1_validation','B1_negative_x','B0_profile','B1_profile',
    'B0_timing','B1_timing','B0_frame_only','B1_frame_only')
function Build-BHRelease([string]$Folder, [string]$Generator, [string]$Tests) {
    Push-Location -LiteralPath $Folder
    try {
        Invoke-BHChecked $py @($Generator,'--check')
        Invoke-BHChecked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=ON',
            "-DPython3_EXECUTABLE=$py")
        Invoke-BHChecked cmake @('--build','--preset','MSVC-Release','--parallel','4')
        Invoke-BHChecked $py @('-m','unittest','discover','-s',$Tests,'-v')
    } finally { Pop-Location }
}
Build-BHRelease $root 'benchmarks/b0_b1/generate.py' 'benchmarks/tests'
Push-Location $ev
try { Invoke-BHChecked $py @('-m','unittest','discover','-s','tests','-v') }
finally { Pop-Location }
$targets = @('BlackHole3D','BlackHole3D_fixed_step_dp5','BlackHole3D_baseline',
    'BlackHole3D_cpu_hotpath','B0_initial','B0_euler') + $replayTargets
foreach ($target in $targets) {
    $folder = if ($target -in $replayTargets) { $cpuRoot } else { $root }
    $bin = "$folder/$build/bin/Release/$target"
    foreach ($item in "$target.exe",'glew32.dll','glfw3.dll','geodesic.comp','grid.frag','grid.vert') {
        if (!(Test-Path -LiteralPath "$bin/$item")) { throw "Thiếu $bin/$item" }
    }
    "$bin/$target.exe"
}
```

Bật `BLACK_HOLE_B1_BENCHMARK` để có đủ probe và replay. Nếu nghiệm thu cả build mặc định, dùng cây riêng với `cmake --preset msvc-vs2026 -B build/check-off -DBLACK_HOLE_B1_BENCHMARK=OFF` rồi `cmake --build build/check-off --config Release`. Các lượt bên dưới dùng cây ON. Không chép EXE hoặc shader giữa hai cây.

Để kiểm riêng bản dựng trước khi thu, so SHA-256 của ba shader trong thư mục runtime B2 với bản nguồn đóng băng. Đối chiếu phạm vi timestamp của cả hai replay sinh ra với [bảng ba lệnh](#queries). Target tùy chọn `b2_build_check` kiểm build sạch, nhận diện EXE cũ và cách ly shader trong bản sao tạm, không mở renderer.

```powershell
$b2Bin = "$build/bin/Release/BlackHole3D_fixed_step_dp5"
foreach ($shader in 'geodesic.comp','grid.vert','grid.frag') {
    if ((Get-FileHash "$b2Bin/$shader").Hash -cne
        (Get-FileHash "src/fixed_step_dp5/$shader").Hash) { throw "Sai shader B2: $shader" }
}
Invoke-BHChecked $py @('benchmarks/tests/test_gpu_scope.py','--generated',"$cpuRoot/$build/generated/b1")
Invoke-BHChecked cmake @('--build','--preset','MSVC-Release','--target','b2_build_check')
```

**Kiểm thử OpenGL trên máy đích.** Test mặc định có thể bỏ qua phần cứng. Để chạy thêm, đặt `$env:B1_GL_TESTS`, `$env:B2_GL_TESTS`, `$env:AF_GL_TESTS` và `$env:PRECISION_GL_TESTS` thành `'1'`. Đặt `$env:B1_TEST_BUILD`, `$env:B2_TEST_BUILD` và `$env:AF_TEST_BUILD` bằng `$build`. Chạy lại hai lệnh `unittest discover` từ đúng thư mục, lưu số ca PASS, FAIL, skipped rồi đặt các cờ `*_GL_TESTS` về `'0'`. Đây là lượt kiểm phần mềm riêng.

<a id="driver"></a>

### 02.3 · Chọn dGPU và lưu bằng chứng VSync

Chạy khối xác nhận dGPU trong mỗi cửa sổ PowerShell dùng để thu GPU. Chọn adapter rời thực tế; tên hãng hoặc nhãn High performance không tự chứng minh đó là GPU rời. Không gộp kết quả của hai adapter khác nhau. Các bước CPU R0/B1.5 không cần biến này.

1. Cắm sạc, giữ power plan, màn hình và tần số quét. Đóng debugger, overlay và profiler lúc timing. Ghi lại cấu hình bằng `Get-CimInstance Win32_VideoController`, `Get-CimInstance Win32_Processor` và `powercfg /getactivescheme`.
2. Trong **Windows Settings → System → Display → Graphics**, chọn **High performance** với dGPU đã chọn cho Python và các EXE đã in. Kiểm cả Python gốc và venv. Một số lượt chạy bản sao EXE trong phiên. Xác nhận **từng phiên** qua `gl_renderer`, `RENDERER` hoặc cột `gpu`. Nếu nhận iGPU hoặc renderer phần mềm, lưu phiên đó riêng rồi thu lại sau khi sửa lựa chọn GPU.
3. Trong bảng điều khiển driver của dGPU (ví dụ NVIDIA Control Panel hoặc AMD Software), kiểm Global Settings và Program Settings cho đúng EXE. Vertical sync do ứng dụng điều khiển, Max Frame Rate tắt. Ghi VRR thực tế. Giữ ảnh chụp hoặc bản xuất trong `build/` của đúng checkout. Chỉ dùng bằng chứng đã xác minh. Bản thân JSON hoặc một giá trị WGL bằng 0 chưa đủ.
4. Lưu riêng bằng chứng cho 9 EXE replay, `BlackHole3D.exe` và, nếu đo phụ lục A, `BlackHole3D_fixed_step_dp5.exe`. Mỗi nhóm có thể gộp ảnh vào một ZIP. Hàm dưới tạo JSON khi bạn xác nhận. Nhấn Enter ở câu hỏi về tệp nếu chưa có bằng chứng.

```powershell
# Liệt kê adapter, sau đó đối chiếu renderer OpenGL với dGPU vật lý đã chọn.
Get-CimInstance Win32_VideoController | Format-Table Name,PNPDeviceID,DriverVersion
$renderer = & $py -c "import glfw; from OpenGL import GL; assert glfw.init(); glfw.window_hint(glfw.VISIBLE, glfw.FALSE); w=glfw.create_window(32,32,'probe',None,None); assert w; glfw.make_context_current(w); print(GL.glGetString(GL.GL_RENDERER).decode()); glfw.terminate()"
if ($LASTEXITCODE -ne 0 -or !$renderer) { throw 'Không đọc được OpenGL renderer' }
"OpenGL renderer: $renderer"
if ((Read-Host 'Đây đúng là GPU rời đã chọn ở Windows? Gõ YES') -cne 'YES') {
    throw 'Chọn lại GPU cho Python/EXE trước khi thu số liệu'
}
$env:BH_DGPU_RENDERER = $renderer.Trim()

function New-BHDriverFile([string]$Folder, [string]$Json, [string[]]$Names) {
    $dest = Join-Path $Folder $Json
    if (Test-Path $dest) { Get-Content $dest -Raw -Encoding utf8; return }
    $Names | ForEach-Object { "$Folder/$build/bin/Release/$_/$_.exe" }
    $proof = Read-Host "Tên file bằng chứng trong $Folder/build, hoặc Enter để bỏ qua"
    if (!$proof) { return }
    if ([IO.Path]::GetFileName($proof) -ne $proof -or $proof -notmatch '\.(png|jpg|pdf|zip)$' -or
        !(Test-Path -LiteralPath "$Folder/build/$proof" -PathType Leaf)) { throw 'Kiểm tra bằng chứng' }
    $answer = Read-Host 'Đã xác nhận VSync do ứng dụng quản lý và tắt giới hạn FPS cho cả nhóm? Gõ YES'
    if ($answer -cne 'YES') { return }
    $vrr = Read-Host 'VRR thực tế (on/off/unsupported)'
    if ($vrr -cne 'on' -and $vrr -cne 'off' -and $vrr -cne 'unsupported') { throw 'Chưa xác nhận VRR' }
    $apps = @{}
    foreach ($name in $Names) { $apps["$name.exe"] = 'application' }
    $settings = @{global='application'; applications=$apps; fps_limit=$false; vrr=$vrr; evidence=$proof}
    $settings | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $dest -Encoding utf8
}
New-BHDriverFile $cpuRoot $cpuDriver $replayTargets
New-BHDriverFile $root $frameDriver @('BlackHole3D')
```

Thiếu bằng chứng vẫn có thể kiểm số học, so đầu ra và chạy chẩn đoán. Tạo phiên mới sau khi xác minh để lấy timing chính. Mỗi hồ sơ driver được lưu cạnh ảnh hoặc ZIP trong `build/`. Nếu cấu hình đã đổi, dùng bằng chứng và tên tệp JSON mới. Trong phiên chính, kiểm cả `swap_requested`, `swap_error`, `swap_first`, `swap_last` và `glfw_error` theo [evaluator](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/core/frame.py).

<a id="baseline"></a>

## 03 · B0 — xác định sai lệch từ bước nào

Chạy hai probe sinh từ B0; đây không phải hai cấu hình B3. Mỗi probe tạo raw riêng. Nếu chỉ cần một phép, giữ một tên trong danh sách `foreach`. Hai probe không dùng `prepare` hoặc F8/F9.

```powershell
foreach ($kind in 'initial','euler') {
    $s = "$prefix-$kind"
    Assert-BHNew $s
    Invoke-BHChecked $py @($run,$kind,'--build',$build,'--session',$s)
    $meta = Read-BHJson "$s/raw/B0_$kind/manifest.json"
    $meta | Format-List -Property @('status','checkout_sha','gl_renderer','gl_version','gl_status')
    if ($meta.gl_renderer -cne $env:BH_DGPU_RENDERER) { throw "Sai GPU ở $s" }
    & $py $run "$kind-analyze" --session $s --analysis-id $aid
    $code = $LASTEXITCODE
    $out = Get-BHReport $s $kind
    $table = "$out/$($kind)_summary.csv"
    if ($code -notin 0,1 -or !(Test-Path $table) -or !(Test-Path "$out/dashboard.json")) { throw "Kiểm tra $s/derived/$aid" }
    Import-Csv $table | Format-List
    "Mã chấm $code | $out/dashboard.html"
}
```

| Câu hỏi | Dữ liệu phải xem |
|---|---|
| Tia ban đầu có đúng không? | `initial_summary.csv` và `initial_errors.csv`. Kiểm số mẫu hợp lệ, `reproduced`, `mapping_pass`, `null_pass_failures`, `state_pass_failures`, `eta_median`, `eta_p95`, `eta_max`. Có 200 × 150 pixel và 3 tia, tổng 30.003 mẫu. |
| Lỗi đến từ tích phân hay mô hình? | `euler_summary.csv` và `euler_errors.csv`. `max_integration_xyz` dùng cùng hệ lịch sử và gốc B0. `max_model_xyz` so với Schwarzschild độc lập, kể cả khởi tạo và phương trình. Hai cực đại có thể nằm ở hai mốc khác nhau. |

**Cách quyết định.** Kiểm dữ liệu đầu vào, số mẫu và dashboard trước. Chấm trả 1 có thể ghi nhận một baseline trượt điều kiện vật lý. Khi hồ sơ hợp lệ, giữ kết quả đó và tiếp tục kiểm B1. Mã 2 hoặc thiếu hồ sơ cần điều tra. Không thay đổi ngưỡng để B0 đạt.

<a id="replay"></a>

## 04 · Replay B0/B1 — kiểm đầu ra trước khi đo tốc độ CPU

B0 và B1 dùng Forward Euler. B1 tái sử dụng dữ liệu lưới và vị trí uniform. So tại **cùng trạng thái đầu vào** để biết thay đổi CPU có giữ đầu ra hay không. Replay chạy tự động, không bấm F8/F9. Ở mục này runner và evaluator đều nằm trong `$cpuRoot`.

### 04.1 · Chuẩn bị, kiểm 19 + 3 ca và đối chứng âm

Nếu lần trước dừng tại `Unexpected branch benchmark/ubo-fix`, dùng bản runner đã cập nhật trong cùng worktree. Không cần đổi nhánh. Nạp biến môi trường ở §01.1. Lỗi nhánh xảy ra trước khi tạo thư mục phiên: nếu `$replay` chưa tồn tại, chạy lại khối dưới với cùng ID. Nếu đã có phiên, không ghi đè hoặc chạy lại prepare trên phiên đó; dùng phiên mới nếu cần thu lại.

```powershell
Push-Location $cpuRoot
try {
    Assert-BHNew $replay
    $options = @($cpuRun,'prepare','--session',$replay,'--build',$build,'--with-profile')
    if (Test-Path $cpuDriver) { $options += @('--driver',$cpuDriver) }
    Invoke-BHChecked $py $options
    & $py $cpuRun validate --session $replay
    $code = $LASTEXITCODE
    $gate = Read-BHJson "$replay/validation_gate.json"
    $gate | Format-List -Property @('equivalent','timing_allowed','frame_valid','validation_id','reasons')
    $gate.context | Format-List -Property @('gl_renderer','gl_version','gl_status','vsync_status','ubo1','ubo2','ubo3')
    if (!$gate.equivalent -or $gate.context.gl_renderer -cne $env:BH_DGPU_RENDERER) { throw 'Kiểm tra đầu ra và GPU' }
    if ($code -ne 0 -and !($code -eq 2 -and $gate.context.vsync_status -eq 'VSYNC_UNVERIFIED')) {
        throw "Kiểm tra mã validate $code"
    }
} finally { Pop-Location }
```

| Trạng thái | Hành động |
|---|---|
| Thiếu gate hoặc `equivalent=false` | Dừng replay. Mở `cases.json`, `grid.json` nếu có, manifest và stderr của lượt hỏng. |
| `equivalent=true`, `timing_allowed=false` | Có thể chạy profile đã lên lịch và chấm tương đương. Với `VSYNC_UNVERIFIED`, tạo phiên mới có bằng chứng trước khi đo timing. |
| `timing_allowed=true`, `frame_valid=false` | Có thể đo và xét riêng CPU grid. Nếu `UBO_UNDERSIZED`, không công bố FPS, P99 hoặc speedup toàn khung. |
| Cả ba cờ đúng | Với bản sửa, kiểm thêm dGPU, VSync VERIFIED, gl_status OK và ubo3=784,784. Đo cả hai phạm vi. Cần tối thiểu 5 cặp hợp lệ cho **mỗi phạm vi trong từng cảnh**. |

### 04.2 · Profile, timing và báo cáo

Với phiên đầy đủ, giữ focus và không can thiệp camera. Profile chạy riêng trước timing. Muốn thử nhanh, dùng một session khác ở §04.1 rồi thêm `--gpu off --scene static` thay cho `--gpu if-supported` trong lệnh profile. Không chạy lại ID đã dùng.

```powershell
Push-Location $cpuRoot
try {
    $gate = Read-BHJson "$replay/validation_gate.json"
    if (!$gate.equivalent -or $gate.context.gl_renderer -cne $env:BH_DGPU_RENDERER) { throw 'Dừng replay' }
    & $py $cpuRun profile --session $replay --gpu if-supported
    if ($LASTEXITCODE) { Write-Warning "Profile lỗi (exit $LASTEXITCODE); giữ log. Xét timing riêng theo gate." }
    if ($gate.timing_allowed) {
        & $py $cpuRun timing --session $replay
        if ($LASTEXITCODE) { Write-Warning 'Kiểm tra các lượt timing bị ngắt ở báo cáo' }
    } else { Write-Warning 'Bỏ timing vì chưa đủ điều kiện' }
} finally { Pop-Location }
```

Có thể chạy riêng khối phân tích dưới đây sau validate hoặc khi thu bị gián đoạn. Để chấm lại, đổi `$cpuAnalysis`. Nếu đã chạy profile và chỉ muốn chạy timing khi đủ điều kiện, bỏ hai dòng gọi và kiểm mã thoát profile trong khối trước. Không gọi lại `prepare`.

```powershell
$cpuAnalysis = $aid
Push-Location $cpuRoot
try {
    $derived = "$replay/derived/$cpuAnalysis"
    Assert-BHNew $derived
    $options = @('--session',$replay,'--analysis-id',$cpuAnalysis)
    & $py "$cpuTools/analyze.py" @options
    if ($LASTEXITCODE) {
        Get-Content "$derived/issues.json" -Raw -Encoding utf8
        if (!(Test-Path "$derived/analysis.json")) { throw 'Không đủ hồ sơ replay' }
    }
    Invoke-BHChecked $py (@("$cpuTools/report.py") + $options)
    Import-Csv "$derived/validation.csv" | Group-Object -Property @('mode','status') | Format-Table -Property @('Name','Count')
    if (Test-Path "$derived/scenes.csv") {
        Import-Csv "$derived/scenes.csv" | Format-Table -Property @('scene','metric','pairs','median','minimum','maximum','status')
    }
    Invoke-Item "$derived/dashboard.html"
} finally { Pop-Location }
```

<a id="b1-validation"></a>

### 04.3 · Kiểm đầu ra và đối chứng âm

Trong `validation.csv`, mong đợi 19 `diagnostic` và 3 `original` đều `MATCH`. Mỗi ca so 676 đỉnh, 2.500 chỉ số, ma trận gửi và đọc lại. Kiểm `different_vertices`, `different_indices`, `max_abs_dy_m`, `same_matrix` và các cột pixel. Có 19 cặp ảnh lưới. Texture compute và ảnh cuối chỉ thu ở `initial`, `orbit`, `mass_only` của `diagnostic` và `initial`, `orbit`, `x_only` của `original`. Số lần ghi VBO/EBO/tra cứu uniform kỳ vọng của B0 và B1 lần lượt là 19/19/19 và 9/1/1 ở `diagnostic`, 3/3/3 và 2/1/1 ở `original`. Chỉ lấy bộ đếm lookup tích lũy ở cuối từng bộ ca. Đối chứng âm `B1_negative_x` phải phát hiện sai ở `x_only` và `repeat_x` rồi khớp lại ở `z_only`. Xem `controls/negative.json` và `controls/detector.json` cho `MISSING` và `FRAME_ORDER`. Tách các lỗi chủ động này khỏi kết quả B1.

<a id="b1-timing"></a>

### 04.4 · Đọc timing theo cảnh và phạm vi

Chỉ công bố `S_grid` hay `S_frame` khi có ít nhất 5 cặp timing hợp lệ cho chỉ số tương ứng trong từng cảnh. Xem [quy tắc tính](#report).

| Cảnh | Thay đổi trong 300 frame thống kê | Số lần dựng lưới kỳ vọng B0 / B1 |
|---|---|---:|
| `static` | Không đổi | 300 / 0 |
| `camera` | Chỉ đổi camera | 300 / 0 |
| `mass10` | Khối lượng thay đổi mỗi 10 frame | 300 / 30 |
| `mass50` | Mỗi 2 frame | 300 / 150 |
| `mass100` | Mỗi frame | 300 / 300 |

Mỗi cảnh có 6 cặp đổi thứ tự B0→B1 rồi B1→B0. Lịch đầy đủ gồm **60 lượt chính**, 40 lượt kiểm nhiễu `primary` so với `frame_only` và tối đa 20 profile khi đủ GPU query. Kiểm `runs.csv`, `comparisons.csv`, `scenes.csv`, `overhead.csv`, `profile.csv` và `analysis.json`. Nếu `instrumentation_sensitive` đúng, nêu giới hạn khi diễn giải chênh lệch nhỏ. Ghi lý do loại trong `issues.json`.

<a id="reference"></a>

## 05 · R0, đối chứng B1.5 CPU FP64 và B2 gốc

### 05.1 · Thu mới

Hai khối chạy độc lập tại `$root`. Nếu đã có reference hoặc phiên B2 tương thích, bỏ qua đúng khối thu đó. Giữ nguyên build sau khi chốt phiên B2 để hồi quy A.

```powershell
Set-Location $root
Assert-BHNew "$ev/results/$tag-reference"
Invoke-BHChecked $py @($cli,'reference','--out',"results/$tag-reference")
Import-Csv "$ev/results/$tag-reference/reference.csv" | Format-Table -Property @('case','samples','checkpoints','max_control_xyz','passed')
```

```powershell
# Đối chứng B1.5 sau R0, trước B2. Chạy một lần trên CPU.
Invoke-BHChecked $py @($cli,'b15','--out',"results/$tag-b15")
foreach ($entry in @{checkpoints=498;summary=18;comparison=12}.GetEnumerator()) {
    $rows = @(Import-Csv "$ev/results/$tag-b15/b15_$($entry.Key).csv")
    if ($rows.Count -ne $entry.Value) { throw "Sai số dòng $($entry.Key)" }
}
Import-Csv "$ev/results/$tag-b15/b15_comparison.csv" | Format-Table
```

Đọc sai lệch ban đầu trong `b15_summary.csv`; E của B1 được tái dựng. Tách bảng CPU khỏi `initial_summary.csv`, `euler_summary.csv` của B0 và `solvers.csv`, `events.csv` của B2 GPU thật. Không đổi nhãn trace B0 sang B1.

```powershell
Assert-BHNew $b2
Invoke-BHChecked $py @($run,'b2','--build',$build,'--session',$b2)
Invoke-BHChecked $py @($run,'b2-analyze','--session',$b2,'--analysis-id',$aid)
```

### 05.2 · Kiểm tra phiên mới hoặc mở lại phiên cũ

Chạy khối sau trước §06 và §07. Chọn đúng ID phân tích đang có. Nếu cần chấm lại, chạy riêng `b2-analyze` với ID mới và cập nhật `$b2Analysis`. Giữ nguyên phiên B2 gốc.

```powershell
if (!$b2Analysis) { $b2Analysis = $aid }
$b2Report = Get-BHReport $b2 'b2' $b2Analysis
$lock = "$b2Report/b2_lock.json"
$base = Read-BHJson "$b2/raw/B2/manifest.json"
$base | Format-List -Property @('session_id','status','gl_renderer','gl_version','checkout_sha','capture_id','build_id')
if ($base.gl_renderer -cne $env:BH_DGPU_RENDERER -or $base.status -ne 'OK') { throw 'Kiểm tra phiên B2' }
$solvers = @(Import-Csv "$b2Report/solvers.csv")
$events = @(Import-Csv "$b2Report/events.csv")
$solvers | Format-Table -Property @('case','h','max_xyz','max_angle','max_N','max_dE','max_dLz','max_dL','passed')
$events | Format-Table -Property @('case','h','event','object','lambda_error','passed')
if ($solvers.Count -ne 6 -or $events.Count -ne 10 -or !(Test-Path $lock)) { throw 'B2 chưa đủ điều kiện' }
$keyB2 = Read-BHJson $lock
if ($keyB2.capture_id -ne $base.capture_id -or $keyB2.build_id -ne $base.build_id -or
    $keyB2.index_sha256 -ne (Get-FileHash "$b2/index.json" -Algorithm SHA256).Hash) {
    throw 'Khóa B2 không khớp phiên'
}
$keyB2 | Format-List -Property @('h','control_h','capture_id','build_id')
```

| Kiểm tra | Điều kiện nghiệm thu |
|---|---|
| CPU reference | `radial`, `circle`, `inclined` đều đạt. `tight` và `control` lệch XYZ tối đa 10⁻¹⁰ rₛ. CPU tự kiểm lần lượt 33, 33, 4.097 mẫu. |
| B2 FP32 | `h=1/32` và `half=1/64`. Mỗi mức chấm 33 + 33 + 17 = 83 mốc λ. Xem `checkpoints_h.csv`, `checkpoints_half.csv`, `convergence.csv`. |
| Trạng thái | Độ lớn N₀ và sai lệch E₀ so với 1 ≤ 2×10⁻⁵. Sai lệch trạng thái đầu và nghiệm giải tích khi có ≤ 5×10⁻⁵. |
| Quỹ đạo | XYZ ≤ 5×10⁻⁴ rₛ, góc ≤ 5×10⁻⁴ rad. Kiểm `max_N`, `max_dE`, `max_dLz`, `max_dL` theo giới hạn 5×10⁻⁴. |
| Giao đầu | `capture`, `escape`, `sphere_hit`, `sphere_miss`, `disk`. Đúng loại và ID, sai số λ giao ≤ 5×10⁻⁴ khi có giao. Giữ ô trống nếu không có giao. |

**Chuyển bước** sau khi cả hai mức đạt và có khóa B2 đúng phiên. Chỉ evaluator của B2 tạo khóa này. Nếu thiếu, mở dashboard và log `derived/<analysis_id>`. Các tia chỉ định chỉ chứng minh độ đúng trong bộ ca đã chấm.

<a id="precision"></a>

## 06 · Precision Trade-off — FP32 và Mixed Precision

Thí nghiệm này đo riêng kernel Fixed-step DP5 tại B2. Mixed Precision lưu trạng thái và tính đại số DP5 bằng FP64, lượng giác vẫn dùng FP32. Renderer A–F tiếp tục dùng FP32. Nếu precision bị chặn, giữ log và chuyển sang §07 khi B2 đạt.

### 06.1 · Kiểm bốn tổ hợp

Nếu đã có `precision-check`, chỉ gán lại `$pre` và chạy khối kiểm bên dưới. Phiên mới dùng hai lệnh sau.

```powershell
Assert-BHNew $pre
& $py $run precision-check --session $pre
"Exit precision-check = $LASTEXITCODE"
```

```powershell
$precisionReady = $false
$pm = Read-BHJson "$pre/manifest.json"
$pm | Format-List -Property @('session','commit','RENDERER','VERSION','status','timestamp_bits','reason')
$checks = foreach ($label in 'FP32','Mixed Precision') {
    $v = $pm.variants.$label
    foreach ($level in 'h','half') {
        $gateValue = $v.numerical_gates.$level
        [pscustomobject]@{Variant=$label; Level=$level; Status=$v.status; Timestamp=$v.timestamp
            Passed=(($gateValue -is [bool]) -and $gateValue)}
    }
}
$checks | Format-Table
$bad = @($checks | Where-Object { !$_.Passed -or $_.Status -cne 'PASS' -or $_.Timestamp -cne 'PASS' })
$precisionReady = ($checks.Count -eq 4 -and !$bad.Count -and $pm.status -ceq 'PASS' -and
    $pm.timestamp_bits -gt 0 -and $pm.RENDERER -ceq $env:BH_DGPU_RENDERER -and
    $pm.RENDERER -ceq $base.gl_renderer -and $pm.VERSION -ceq $base.gl_version)
if (!$precisionReady) { throw 'Precision bị chặn. Giữ manifest và xem từng tổ hợp.' }
```

Xem cả bốn `numerical_gates` ngay cả khi trạng thái tổng là `PASS`. Dưới `raw/precision/<FP32 hoặc Mixed Precision>/`, mỗi mức có `*-summary.csv`, `*-errors.csv`, bộ đếm và trạng thái nguyên kiểu. Mỗi tổ hợp có 83 mốc, cả bốn có **332 trạng thái**. Hai tệp `h-paired.csv` và `half-paired.csv` so hai kiểu của shader thử với nhau. Nếu chỉ thiếu timestamp, giữ kết quả sai số đủ điều kiện và ghi timing bị chặn.

### 06.2 · Đối chiếu FP32 thử với B2 gốc

Đoạn dưới chạy trực tiếp trong PowerShell bằng Python của dự án. Sao chép trọn khối, kể cả hai dòng mở và đóng chuỗi Python. Nó ghép 166 cặp theo tia và λ, kiểm bộ đếm và lưu một CSV phụ trong `build/<tag>/`. Không sửa raw. Khi chấm lại, đổi tên CSV nếu đã tồn tại.

```powershell
$bridge = "$notes/b2-vs-fp32.csv"
Assert-BHNew $bridge
@'
import csv, json, sys
from pathlib import Path
import numpy as np
p, report, dest = map(Path, sys.argv[1:])
sys.path[:0] = ["benchmarks", "src/blackhole-evaluation"]
from common.session import inventory
from core.files import digest, RAYS, read_json
from core import b2, precision
from core.reference import STATE
m = read_json(p / "manifest.json")
rays = read_json(RAYS)
raw = p / "raw/precision"
def check(test, label):
    if not test:
        raise ValueError(label)
check(inventory(raw) == m["artifacts"] and m["levels"] == b2.LEVELS, "preflight")
for file in [RAYS, b2.SPEC_FILE, Path("src/blackhole-evaluation/configs/protocol.json").resolve()]:
    check(digest(file) == m["inputs"][file.relative_to(Path.cwd()).as_posix()], "config")
hashes = read_json(report / "manifest.json")["b2_outputs"]
results = []
for level, h in b2.LEVELS.items():
    src = report / f"checkpoints_{level}.csv"
    check(digest(src) == hashes[src.name], "B2 checkpoint")
    with src.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    initial, steps, labels = precision.jobs(rays, h, np.float32)
    check(len(rows) == 83 and [(r["case"],float(r["lambda"])) for r in rows] == labels, "lambda")
    load = lambda name: np.load(raw/"FP32"/f"{level}-{name}.npy", allow_pickle=False)
    q, counts = load("states"), load("counts")
    check(q.shape == (83,8) and q.dtype == np.float32 and np.isfinite(q).all(), "FP32")
    check(np.array_equal(initial, load("initial")), "initial")
    check(np.array_equal(counts[:,:2], np.column_stack([steps,6*steps])), "FP32 work")
    check(all((int(r["accepted"]),int(r["rhs"]),int(r["rejected"])) == (n,6*n,0)
              for r,n in zip(rows,steps,strict=True)), "B2 work")
    base = np.array([[float(r[k]) for k in STATE] for r in rows], dtype=np.float64)
    check(np.isfinite(base).all(), "B2")
    paired = precision.paired(labels,q,base)
    results.extend(dict(level=level,**row) for row in paired)
    for ray in rays:
        group = [r for r in paired if r["case"] == ray["case"]]
        peak = max(group, key=lambda r:r["distance_xyz"])
        print(level,ray["case"],"XYZ(0)",group[0]["distance_xyz"],
              "max XYZ",peak["distance_xyz"],"lambda",peak["lambda"])
with dest.open("x",encoding="utf-8-sig",newline="") as f:
    writer = csv.DictWriter(f,fieldnames=list(results[0]))
    writer.writeheader()
    writer.writerows(results)
'@ | & $py - $pre $b2Report $bridge
if ($LASTEXITCODE) { throw 'Kiểm tra sai khác B2 và FP32 thử' }
```

Xem λ=0 trước, rồi tìm mốc lệch lớn nhất. Shader thử nhận dữ liệu CPU chuyển kiểu khi đóng gói. Snapshot dùng `initRay()`. Phải tách khác biệt khởi tạo khỏi sai số tích phân. Các cột tám biến trong CSV này là **độ lệch tuyệt đối**, có xử lý chu kỳ của φ. Đây là kiểm tra chẩn đoán, không tự đặt thêm ngưỡng đạt.

### 06.3 · Đo kernel sau khi đã xem đối chiếu

```powershell
if (!$precisionReady -or !(Test-Path $bridge)) { throw 'Hoàn tất 06.1 và 06.2 trước' }
Assert-BHNew $timed
Invoke-BHChecked $py @($run,'precision-timing','--precision-session',$pre,
    '--b2-session',$b2,'--b2-lock',$lock,'--session',$timed,'--chunk-rays','3000')
```

Nếu đã có phiên kernel, đọc trực tiếp bằng khối này với đúng `$timed`. Kiểm ID nguồn nếu có nhiều phiên cùng máy.

```powershell
$tm = Read-BHJson "$timed/manifest.json"
$tm | Format-List -Property @('status','RENDERER','VERSION','precision_session','b2_session','formal_timing_runs')
$ks = @(Import-Csv "$timed/raw/precision-timing/summary.csv")
$kp = @(Import-Csv "$timed/raw/precision-timing/pairs.csv")
$ks | Format-Table -Property @('level','precision','valid_pairs','median_ms','median_rays_s','cost_ratio_median')
if ($tm.b2_session -cne (Split-Path $b2 -Leaf) -or $tm.precision_session -cne (Split-Path $pre -Leaf)) {
    throw 'Hãy gán lại đúng $b2 và $pre theo ID mà manifest phiên kernel đã ghi'
}
if ($tm.status -cne 'PASS' -or $tm.RENDERER -cne $env:BH_DGPU_RENDERER -or $tm.formal_timing_runs -ne 24 -or
    $ks.Count -ne 4 -or $kp.Count -ne 12 -or @($ks | Where-Object { [int]$_.valid_pairs -ne 6 }).Count) {
    throw 'Chưa đủ 6 cặp hợp lệ ở mỗi h'
}
```

Mỗi mức có 1 cặp warmup và 6 cặp chính luân phiên thứ tự. Hai mức có **24 lượt chính**. Một lượt gồm 30.000 tia, mặc định chia 10 dispatch × 3.000 tia. Chỉ cộng thời gian GPU quanh dispatch. Chi phí Mixed Precision bằng trung vị **t_Mixed / t_FP32** theo cặp ở cùng h. Tỷ số lớn hơn 1 nghĩa là tốn thời gian hơn. Báo riêng sai số từng tia và ray/s. Hai mức h dùng để khảo sát độ nhạy bước, chưa đủ suy bậc hội tụ.

<a id="regression"></a>

## 07 · Hồi quy B2 → A và kiểm chứng toàn bộ A–F

| Cấu hình | Cờ | Solver | Early Termination | Dynamic Ray/Resolution LOD |
|---|---|---|---|---|
| A | `000` | Fixed-step DP5 | Tắt | Tắt |
| B | `100` | Adaptive DP5(4) | Tắt | Tắt |
| C | `010` | Fixed-step DP5 | Bật | Tắt |
| D | `110` | Adaptive DP5(4) | Bật | Tắt |
| E | `011` | Fixed-step DP5 | Bật | Bật |
| F | `111` | Adaptive DP5(4) | Bật | Bật |

Cả sáu dùng FP32, cùng EXE development, preset `default`, Gravity tắt, FOV 60°. A dùng cờ `000` trên EXE development. B2 gốc chạy EXE riêng. Việc so B2→A nhằm phát hiện sai khác khi chuyển bản dựng.

### 07.1 · Thu A ở từng mức và kiểm hồi quy ở P3

Bắt đầu với P3. Khi quét các mức mở rộng, xem [§09.1](#scalability) trước khi gọi hàm. Đã có B2 thì nạp §05.2. Nếu chỉ cần chạy tiếp A–F của một tag cũ, đặt lại đúng tag trong §01.1 và trỏ `$b2` về phiên nguồn tại §01.2. Trace và ảnh không dùng F8/F9. Hàm sau gọi runner từng phiên và chỉ định đúng chiều `--against`. Giữ cùng một `$prefix` cho 12 phiên tại P3 hoặc 4 phiên ở mỗi mức phụ.

```powershell
$afSpec = Read-BHJson "$ev/configs/development.json"
$gridKey = ($afSpec.compute -join 'x') + '/' + ($afSpec.lod_compute -join 'x')
$levelsByGrid = @{
    '100x75/48x36'='P1'
    '160x120/80x60'='P2'
    '200x150/100x75'='P3'
    '320x240/160x120'='P4'
    '400x300/200x150'='P5'
}
$afLevel = $levelsByGrid[$gridKey]
if (!$afLevel) { throw "Lưới ngoài thiết kế P1–P5 $gridKey" }
if ($studyLevel -and $studyLevel -cne $afLevel) { throw 'Mức đã chọn khác JSON' }
"$afLevel | $gridKey | $tag"
function Invoke-BHDiagnostic([string]$Label, [string]$Mode, [string]$Control = '') {
    $s = "$prefix-$Label-$Mode"
    Assert-BHNew $s
    $opts = @($run,'af','--session',$s,'--build',$build,'--config',$Label,
        '--mode',$Mode,'--tolerance','default')
    if ($Label -eq 'A' -and $Mode -eq 'trace' -and $afLevel -eq 'P3') {
        if (!$lock -or !(Test-Path $lock)) { throw 'Nạp khóa B2 ở 05.2' }
        $opts += @('--snapshot-session',$b2)
    }
    Invoke-BHChecked $py $opts
    $m = Read-BHJson "$s/raw/AF/manifest.json"
    $first = Read-BHJson "$prefix-A-trace/raw/AF/manifest.json"
    $capturedGrid = ($m.settings.compute -join 'x') + '/' + ($m.settings.lod_compute -join 'x')
    if ($capturedGrid -cne $gridKey) { throw "Sai lưới $s" }
    if ($m.gl_renderer -cne $env:BH_DGPU_RENDERER -or $m.gl_renderer -cne $base.gl_renderer -or
        $m.gl_version -cne $base.gl_version -or $m.build_id -ne $first.build_id -or
        $m.config -cne $Label -or $m.mode -cne $Mode) { throw "Kiểm tra $s" }
    $opts = @($run,'af-analyze','--session',$s,'--analysis-id',$aid)
    if ($Control) { $opts += @('--against',"$prefix-$Control-$Mode") }
    Invoke-BHChecked $py $opts
    "$(Get-BHReport $s 'af')/dashboard.html"
}
```

```powershell
Invoke-BHDiagnostic 'A' 'trace'
```

Nếu đã có A trace, bỏ lệnh thu trên và kiểm hồ sơ trước khi chạy B–F.

```powershell
$aReport = Get-BHReport "$prefix-A-trace" 'af'
$first = Read-BHJson "$prefix-A-trace/raw/AF/manifest.json"
$firstGrid = ($first.settings.compute -join 'x') + '/' + ($first.settings.lod_compute -join 'x')
if ($firstGrid -cne $gridKey -or $first.config -cne 'A' -or $first.mode -cne 'trace' -or
    $first.gl_renderer -cne $base.gl_renderer -or $first.gl_version -cne $base.gl_version) {
    throw 'Sai lưới, thiết bị hoặc phiên A'
}
if ($afLevel -eq 'P3') {
    $reg = @(Import-Csv "$aReport/regression.csv")
    $reg | Format-Table -Property @('level','case','differences','first','passed')
    if ($first.snapshot.capture_id -ne $base.capture_id -or !$reg.Count -or
        !($reg.case -contains 'frame.ppm') -or
        @($reg | Where-Object { $_.passed -ne 'True' -or [int]$_.differences -ne 0 }).Count) {
        throw 'Hồi quy B2 sang A chưa đạt'
    }
} else {
    if ($first.snapshot) { throw 'Chỉ P3 đối chiếu snapshot' }
    "Kiểm trace A và các sự kiện ở $afLevel trong $aReport/dashboard.html"
}
```

Kiểm thêm dashboard A đạt tiêu chí vật lý và sự kiện. Riêng P3 yêu cầu mọi hàng hồi quy trùng, kể cả ảnh RGB 800 × 600. Khi lệch, xem `differences.csv`, `difference.ppm` nếu có và kiểm build gốc. Không thay EXE snapshot bằng EXE khác.

### 07.2 · Chỉ P3: thu nốt 5 trace và 6 phiên ảnh

Chạy lần lượt. Nếu đã có một số phiên, chỉ chạy các dòng còn thiếu sau khi kiểm lại ID, build và trạng thái. Khi một lệnh bị chặn, xử lý phiên đó trước các phiên dùng nó làm đối chứng.

```powershell
Invoke-BHDiagnostic 'B' 'trace'
Invoke-BHDiagnostic 'C' 'trace' 'A'
Invoke-BHDiagnostic 'D' 'trace' 'B'
Invoke-BHDiagnostic 'E' 'trace'
Invoke-BHDiagnostic 'F' 'trace'
Invoke-BHDiagnostic 'A' 'images'
Invoke-BHDiagnostic 'B' 'images'
Invoke-BHDiagnostic 'C' 'images' 'A'
Invoke-BHDiagnostic 'D' 'images' 'B'
Invoke-BHDiagnostic 'E' 'images' 'C'
Invoke-BHDiagnostic 'F' 'images' 'D'
```

| Phép kiểm | Tiêu chí trước khi diễn giải tốc độ |
|---|---|
| Trace từng solver | Đọc `solvers.csv`, `events.csv`, `convergence.csv`. A/C/E có `h` và `half`. B/D/F có `adaptive`. Chấm 83 mốc và 5 sự kiện mỗi mức. So tại cùng λ. So Adaptive chính với fixed `h=1/32`. |
| Trace AC và BD | C và D phải giữ giao đầu, ID, λ giao và màu. Bước kết thúc có thể thay đổi. |
| Ảnh AC và BD | `images.csv` phải khớp RGBA, nhãn sự kiện và ID trên cùng lưới. |
| Ảnh CE và DF | Kiểm lưới đầy đủ và khôi phục ở frame 150, 270. Lúc giảm lưới, báo `mae_rgb` thang 0–255 cùng `event_fraction` và `id_fraction` nhân 100 để ra %. Ô trống khác giá trị 0. Chưa có ngưỡng chất lượng chung cho lúc giảm. |

Có 12 mốc ảnh mỗi cấu hình. [Collector](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/development/capture.py) chỉ nhận `--against` cho AC, BD ở trace và AC, BD, CE, DF ở ảnh. **AB, CD, EF vẫn có đối chứng đầy đủ** bằng cách chấm mỗi solver với cùng reference rồi so timing theo khối. Không truyền `--against A` cho B.

<a id="frame"></a>

## 08 · Đo toàn khung trên đường camera path

### 08.1 · Chỉ P3: tạo lịch đúng một lần

Mẫu này lưu lịch vào `build/<tag>/frame-schedule.csv`. Mỗi dòng ứng với một lần mở EXE. Chưa có số đo ở bước tạo lịch. Để tiếp tục lịch sẵn có, bỏ khối tạo và xem lại bằng `Import-Csv $schedule | Format-Table`.

| Dòng | Chế độ | Thứ tự | Đưa vào speedup |
|---|---|---|---|
| 1–6 | `workload` | ABCDEF | Không |
| 7–12 | `timing` khối 1 | ABCDEF | Có |
| 13–18 | `timing` khối 2 | BCDEFA | Có |
| 19–24 | `timing` khối 3 | CDEFAB | Có |
| 25–30 | `timing` khối 4 | DEFABC | Có |
| 31–36 | `timing` khối 5 | EFABCD | Có |
| 37–42 | `profile` | ABCDEF | Không |

```powershell
Assert-BHNew $schedule
$orders = @('ABCDEF','ABCDEF','BCDEFA','CDEFAB','DEFABC','EFABCD','ABCDEF')
$n = 0
$rows = foreach ($i in 0..6) {
    $mode = if ($i -eq 0) { 'workload' } elseif ($i -eq 6) { 'profile' } else { 'timing' }
    $part = if ($mode -eq 'timing') { "timing-$i" } else { $mode }
    foreach ($ch in $orders[$i].ToCharArray()) {
        $n++
        [pscustomobject]@{row=$n; mode=$mode; block=$(if ($mode -eq 'timing') { $i } else { '' })
            config=[string]$ch; session_id="$tag-$part-$ch"; analysis_id=$aid}
    }
}
$rows | Export-Csv -LiteralPath $schedule -NoTypeInformation -Encoding UTF8
Import-Csv $schedule | Format-Table
```

### 08.2 · Nạp hàm mở một phiên

Hàm này chỉ mở **một** phiên bạn chọn. Nó kiểm plan, chờ thao tác trên cửa sổ thật và chấm offline khi EXE đóng. Chạy khối định nghĩa một lần mỗi cửa sổ PowerShell. Tham số `Variant` và `Scene` cuối cùng chỉ cần đổi nếu thực hiện phụ lục A. Trước lượt đầu, nạp `$first` tại §07.1 để đối chiếu build khi chuyển từ trace sang renderer.

```powershell
function Invoke-BHFrame {
    param([string]$Id,[string]$Mode,[string]$Label,[string]$Analysis,[string]$DriverFile,
          [string]$Variant='development',[string]$Scene='path')
    $s = "$raw/$Id"
    Assert-BHNew $s
    $opts = @($run,'frame-prepare','--variant',$Variant,'--session',$s,'--scene',$Scene,
        '--mode',$Mode,'--build',$build)
    if ($Variant -eq 'development') {
        $target = 'BlackHole3D'
        $schema = 'manual-frame-v3'
        $opts += @('--config',$Label)
    } else {
        $target = 'BlackHole3D_fixed_step_dp5'
        $schema = 'manual-frame-v2'
        if ($Label -ne 'A' -or $Scene -eq 'path') { throw 'Kiểm tra cảnh B2' }
    }
    if ($DriverFile -and (Test-Path -LiteralPath $DriverFile)) { $opts += @('--driver',$DriverFile) }
    elseif ($Mode -eq 'timing') { throw 'Cần bằng chứng driver cho timing chính' }
    Invoke-BHChecked $py $opts
    $p = Read-BHJson "$s/plan.json"
    $bin = (Resolve-Path "$build/bin/Release/$target").Path
    $full = (Resolve-Path -LiteralPath $s).Path
    if ($p.schema -cne $schema -or $p.target -cne $target -or $p.variant -cne $Variant -or
        $p.session_id -cne $Id -or $p.mode -cne $Mode -or $p.scene -cne $Scene -or
        $p.settings.configuration -cne $Label -or $p.runtime -ne $bin -or
        $p.machine.ac -ne 'Online') { throw "Kiểm tra plan $s" }
    if ($Variant -eq 'development' -and $p.settings.flags -cne $flags[$Label]) { throw 'Sai cờ' }
    if ($Variant -eq 'development' -and (!$first -or $p.build_id -cne $first.build_id)) {
        throw 'Kiểm tra build của trace A và kế hoạch đo frame'
    }
    if ($Scene -eq 'path' -and $p.camera_path -cne 'path-v1') { throw 'Sai đường camera' }
    "$Id | $target | $Mode | $Scene | $Label | READY → F8 | READY TO SAVE → F9"
    Push-Location -LiteralPath $bin
    try { Invoke-BHChecked ".\$target.exe" @('--manual-frame',$full) | Out-Host }
    finally { Pop-Location }
    & $py $run frame-analyze --session $s --analysis-id $Analysis
    $code = $LASTEXITCODE
    $folder = Get-BHReport $s 'frame' $Analysis
    "$folder/dashboard.html"
    if ($code -ne 0) { throw "Xem $s/derived/$Analysis và dashboard" }
    $r = Import-Csv "$folder/summary.csv" | Select-Object -First 1
    $r | Format-List -Property @('session_id','configuration','mode','gpu','samples','eligible','reason','frame_ms','fps','p99_ms')
    if ($r.gpu -cne $env:BH_DGPU_RENDERER -or $r.samples -ne '300' -or $r.session_id -cne $Id) {
        throw 'Kiểm tra thiết bị, phiên và cửa sổ thống kê'
    }
    if ($Mode -eq 'timing' -and $r.eligible -ne 'True') { Write-Warning "Loại timing $Id, xem reason" }
}
```

### 08.3 · Lặp khối này cho đúng một dòng mỗi lần

Đọc thao tác F8/F9 trước khi chạy. Nhập `1` cho lượt đầu. Khi xong, xác nhận kết quả rồi chạy lại khối và nhập số kế tiếp. Khi tiếp tục sau gián đoạn, đối chiếu thư mục đã thu với lịch trước khi chọn dòng.

```powershell
$line = [int](Read-Host 'Số dòng cần đo')
$pick = @(Import-Csv $schedule | Where-Object { [int]$_.row -eq $line })
if ($pick.Count -ne 1) { throw 'Không có đúng một dòng kế hoạch' }
$item = $pick[0]
Invoke-BHFrame $item.session_id $item.mode $item.config $item.analysis_id $frameDriver
```

| Cửa sổ | Thao tác |
|---|---|
| `READY` | Kiểm nhãn và chế độ. Giữ focus. Nhấn thả **F8** một lần. Dùng Fn nếu cần. |
| `WARMUP` | Để yên 60 frame đầu, từ 0 đến 59. |
| `RECORDING` | Để máy tự chạy `path` ở frame 60–359. Không kéo chuột, cuộn, đổi Gravity, Alt+Tab hay resize. |
| `READY TO SAVE` | Nhấn thả **F9** một lần và chờ ứng dụng đóng. Không bấm F9 sớm. |
| Báo cáo | Mở `dashboard.html` vừa in. Kiểm `gpu`, `power_source=Online`, cờ, build, `samples=300`. Chỉ timing đủ điều kiện có `eligible=True`. |

**Sau dòng 6**, xem `metrics.csv`, `frames.csv` và `distribution.csv` của từng lượt workload. Dùng [bảng P1–P5](#scalability) cho mức đang đo. Riêng P3, A–D dự kiến 9.000.000 tia trong 300 frame. E/F giảm từ 200 × 150 xuống 100 × 75 khi chuyển động ở 90–149 và 210–269, dự kiến 6.300.000 tia, 120 frame giảm lưới. Cửa sổ vẫn 800 × 600. Đây là mức giảm **30% số tia**, cần đo riêng thời gian. Kiểm `M=2`, `accepted`, `rejected`, `rhs`, `sphere_tests`, `errors`, `budget` và `stop_*`. Nếu còn lỗi hoặc hết ngân sách, xác định mức ảnh hưởng trước khi giải thích speedup.

**Sau dòng 7**, xác nhận timing A đầu tiên thực sự hợp lệ trước khi chạy cả loạt. **Sau dòng 36**, có thể ghép timing. **Sau dòng 42**, dùng profile để giải thích chi phí từng công đoạn. Chỉ 30 lượt timing tham gia xếp hạng ở lịch ban đầu. Trước khi chuyển sang chấm, đối chiếu `raw/frame/events.csv` với thứ tự READY → F8 → READY_TO_SAVE → F9 → END và 360 dòng `frames.csv` từ 0 đến 359. Lưu `clock.csv`, 10.000 cặp đọc đồng hồ, cùng mọi tệp phiên. Riêng profile có `queries.csv`.

**Khi bị gián đoạn.** Giữ ID cũ, ghi lý do, thứ tự và giờ. Nếu chưa chuyển sang dòng kế tiếp, có thể sao lưu lịch ngoài raw và thay riêng `session_id` của dòng thu hỏng bằng ID mới, ví dụ thêm `-retry1`. Nếu đã qua thứ tự, không ghép một lượt cuối vào giữa khối. Phiên hoàn chỉnh nhưng không đủ điều kiện vẫn giữ trong khối để lưu lý do loại. Khi cần thêm cặp, thêm cả khối xoay tiếp theo, bắt đầu với `FABCDE` cho khối 6, mỗi ID mới duy nhất. Với một khối mất hẳn hồ sơ, chỉ ghép chuỗi khối đầy đủ theo phép xoay hợp lệ. Không sửa giờ F8/F9, chữ ký, plan hay CSV do ứng dụng tạo.

<a id="batch"></a>

## 09 · P3: ghép khối và giữ đủ tám tỷ số

Đoạn dưới đọc **lịch đã chọn**, không quét lấy phiên mới nhất. Chỉ `timing` được thêm vào `blocks`. Đặt `$includeDiagnostics = $true` sau khi đủ 42 dòng và 12 phiên trace/ảnh. Đặt `$false` nếu muốn xem riêng timing sau dòng 36. Nếu lịch có thêm lượt bù, chỉ chọn các khối đầy đủ và hợp lệ về thứ tự, đồng thời giữ nguyên nhật ký của lượt bị loại. Mỗi lần tổng hợp sinh một batch ID mới.

```powershell
$includeDiagnostics = $true
$batchId = "$tag-batch-" + (Get-Date -Format 'HHmmss')
$selection = "$ev/inputs/$batchId.json"
$bundle = "$ev/results/$batchId"
Assert-BHNew $selection
Assert-BHNew $bundle
$members = @()
$blocks = @()
function Get-BHEntry([string]$Id,[string]$Analysis,[string]$Kind) {
    $entry = Read-BHJson "$ev/results/$Id/$Analysis/$Kind/batch_entry.json"
    if ($entry.variant -cne 'development' -or $entry.command -cne $Kind -or
        $entry.session_id -cne $Id -or $entry.analysis_id -cne $Analysis) { throw "Kiểm tra định danh $Id" }
    return $entry
}
$rows = @(Import-Csv $schedule)
$timing = @($rows | Where-Object { $_.mode -eq 'timing' })
if ($timing.Count -lt 30 -or ($timing.Count % 6) -ne 0) { throw 'Thiếu khối timing đầy đủ' }
$shared = $null
for ($i=0; $i -lt $timing.Count; $i+=6) {
    $ids = @()
    $order = ''
    foreach ($r in $timing[$i..($i+5)]) {
        $id = $r.session_id
        $analysis = $r.analysis_id
        $info = Import-Csv "$ev/results/$id/$analysis/frame/summary.csv" | Select-Object -First 1
        if (!$shared) { $shared = $info.pair_conditions }
        if (!$shared -or $info.pair_conditions -cne $shared -or $info.gpu -cne $env:BH_DGPU_RENDERER -or
            $info.mode -cne 'timing' -or $info.camera_path -cne 'path-v1' -or
            $info.power_source -ne 'Online' -or $info.configuration -cne $r.config -or
            $info.samples -ne '300' -or [int]$r.block -ne (1+$i/6)) { throw "Kiểm tra dòng $id" }
        $members += Get-BHEntry $id $analysis 'frame'
        $ids += $id
        $order += $r.config
    }
    if ($order -cne ('ABCDEFABCDEF'.Substring(($i/6)%6,6))) { throw "Sai thứ tự $order" }
    $blocks += ,$ids
}
if ($includeDiagnostics) {
    foreach ($r in $rows | Where-Object { $_.mode -in 'profile','workload' }) {
        $members += Get-BHEntry $r.session_id $r.analysis_id 'frame'
    }
    foreach ($label in 'A','B','C','D','E','F') {
        foreach ($mode in 'trace','images') {
            $members += Get-BHEntry "$tag-$label-$mode" $aid 'af'
        }
    }
}
$members | Format-Table -Property @('session_id','analysis_id','command')
@{batch_id=$batchId; sessions=$members; blocks=$blocks} | ConvertTo-Json -Depth 8 |
    Set-Content -LiteralPath $selection -Encoding utf8
& $py $cli batch --batch "inputs/$batchId.json" --out "results/$batchId"
$code = $LASTEXITCODE
if ($code -notin 0,1) { throw 'Xem dashboard, chữ ký, index và thứ tự F8/F9' }
if ($code -eq 1) { Write-Warning 'Có kết quả trượt. Kiểm từng dashboard con.' }
Invoke-Item "$bundle/dashboard.html"
Import-Csv "$bundle/speedups.csv" | Format-Table -Property @('pair','pairs','excluded','median','minimum','maximum','status')
Import-Csv "$bundle/pairs.csv" | Where-Object { $_.reason } | Format-Table -Property @('block','pair','control','candidate','reason')
```

Ở một đợt cùng điều kiện, 5 khối tạo **40 dòng cặp** trong `pairs.csv` trước khi loại và **8 hàng** trong `speedups.csv`. `batch.csv` dẫn tới từng kết quả. `summary.csv` giữ từng lượt, `groups.csv` tổng hợp theo cấu hình khi đủ dữ liệu. Nếu đã chọn chẩn đoán, đọc thêm `accuracy.csv` và `image_summary.csv`. Kiểm cột `diagnostics` và xác nhận đúng build, máy và cấu hình. Nếu trace/ảnh nằm ở tag khác, chọn đích danh ID và analysis ID đó trong phần thêm chẩn đoán. Giữ lịch timing nguyên vẹn.

| Cặp | Phân tích | Điều kiện giữ nguyên |
|---|---|---|
| **A→B** | Adaptive Geodesic Marching | Tắt Early Termination và LOD |
| C→D | Adaptive Geodesic Marching | Bật Early Termination, tắt LOD |
| E→F | Adaptive Geodesic Marching | Bật Early Termination và LOD |
| **B→D** | Early Termination | Adaptive DP5(4), tắt LOD |
| A→C | Early Termination | Fixed-step DP5, tắt LOD |
| **D→F** | Dynamic Ray/Resolution LOD | Adaptive DP5(4), bật Early Termination |
| C→E | Dynamic Ray/Resolution LOD | Fixed-step DP5, bật Early Termination |
| **A→F** | Hiệu quả tổng hợp | Đổi cả ba cờ, cùng EXE và đường camera |

Phải có **ít nhất 5 cặp hợp lệ riêng cho từng kết luận**. Khi có `CHƯA ĐỦ CẶP`, xem lý do loại và bổ sung khối đúng thứ tự. Giữ cả cặp cho kết quả chậm hơn. Hai trạng thái `001` và `101` nằm ngoài thiết kế, nên kết luận LOD chỉ áp dụng khi Early Termination bật.

<a id="scalability"></a>

## 09.1 · Scalability Study theo số tia P1–P5

**Đo cả B2 và B3 trong cùng bản phát triển.** Cặp chính là A (Fixed-step DP5, `000`) và B (Adaptive DP5(4), `100`). Cả hai tắt Early Termination và Dynamic LOD. Mỗi điểm trên đường A hoặc B dùng số tia cố định trong mọi frame. Chỉ thay độ phân giải compute giữa các mức. Giữ nguyên cửa sổ và framebuffer 800 × 600, FOV 60°, FP32, `h=1/32` ở A, preset `default` ở B, `path-v1`, Gravity tắt và hai vật thể được xét giao.

P3 là cấu hình gốc. Chạy [hồi quy snapshot B2 → A](#regression) tại P3 trước. Dùng chính các phiên P3 đạt điều kiện ở [§08](#frame) và [§09](#batch) cho điểm giữa của đồ thị. Tại P1, P2, P4 và P5, tạo build riêng cho từng mức, chỉ thu A/B. Không lấy timing của `BlackHole3D_fixed_step_dp5.exe` ghép với B. Không lặp B0/B1 hay Precision Trade-off theo P.

### Năm mức tải và số tia dự kiến

Đặt P bằng chiều rộng nhân chiều cao của lưới compute đầy đủ. P thay đổi số tia ở đầu vào. A–D giữ mức này suốt phiên. E/F dùng lưới nhỏ khi camera di chuyển. Bảng dưới là **số tia tính từ cấu hình** cho từng phiên 300 frame sau warmup. Kiểm lại bằng lượt `workload` trước khi đưa vào báo cáo.

| Mức | Lưới đầy đủ | P/từng frame A/B | Tổng tia A/B sau warmup |
|---|---:|---:|---:|
| P1 | 100 × 75 | 7.500 | 2.250.000 |
| P2 | 160 × 120 | 19.200 | 5.760.000 |
| P3 | 200 × 150 | 30.000 | 9.000.000 |
| P4 | 320 × 240 | 76.800 | 23.040.000 |
| P5 | 400 × 300 | 120.000 | 36.000.000 |
- **Kiểm số tia tại P3.** Trong 300 frame thống kê có 180 frame đầy đủ và 120 frame chuyển động từ 90–149 và 210–269. Chỉ P3 đo E/F: 6.300.000 tia. Tổng của E/F là 180 × P đầy đủ + 120 × P giảm. Kiểm khôi phục ở frame 150, 270. Loại invocation đệm ngoài biên. Đối chiếu tổng P thực, số bước nhận, bước bị loại, RHS và số lỗi ở từng mức.
- **Đối chứng đầy đủ.** Chỉ P3 dùng 5 khối xoay A–F; mức phụ dùng AB/BA. Đọc AB trước, CD khi bật Early Termination và EF khi bật thêm LOD. AC/BD đo dừng sớm. CE/DF đo LOD khi đã bật dừng sớm. AF đo tác động tổng hợp. Riêng CE, DF và AF có thể khác số tia giữa hai vế nên phải báo cả sai lệch ảnh. B0/B1 vốn đã dừng sớm; cờ ET phát triển chỉ đổi việc dừng sau DISK/OBJECT. Đối chiếu giao đầu, ID, λ và màu riêng với lý do dừng; AF không phải speedup so với B0.

| Mức | Cấu hình | Timing | Workload | Profile | Trace | Ảnh | F8/F9 | Tổng |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P1 | A/B | 10 | 2 | 2 | 2 | 2 | 14 | 18 |
| P2 | A/B | 10 | 2 | 2 | 2 | 2 | 14 | 18 |
| P3 | A–F | 30 | 6 | 6 | 6 | 6 | 42 | 54 |
| P4 | A/B | 10 | 2 | 2 | 2 | 2 | 14 | 18 |
| P5 | A/B | 10 | 2 | 2 | 2 | 2 | 14 | 18 |
| Tổng | 14 tổ hợp | 70 | 14 | 14 | 14 | 14 | 98 | 126 |

Có P3 hợp lệ thì còn 72 phiên, trong đó 56 phiên F8/F9. Không tính lượt hỏng, đo tài nguyên, B0/B1, R0, B1.5, snapshot hay Precision.

### Chọn mức trong bản đã tích hợp

Thực hiện §01–02 từ checkout có [công cụ chọn lưới](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/tools/b3/select_scalability_level.py). Đặt thư mục hiện tại ở gốc repo. [CMake](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/CMakeLists.txt) đọc hai mảng `compute` và `lod_compute` từ [development.json](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/configs/development.json) khi cấu hình `BlackHole3D`. Cửa sổ hiển thị giữ nguyên. Đổi mức cần cấu hình và biên dịch lại target development.

**Xem trước P4.** Lệnh dưới in kích thước, số tia dự kiến và SHA-256 của JSON đích. Không có `--apply` thì tệp hiện hành giữ nguyên.

```powershell
Invoke-BHChecked $py @('tools/b3/select_scalability_level.py','P4')
```

[Bộ chấm ảnh](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/core/development/images.py) lấy nhãn sự kiện và ID theo ô nguồn chứa tâm pixel hiển thị. Cách này xử lý được cả P4 và lưới giảm P1, nơi hệ số phóng không nguyên. Khi tâm pixel trùng đường biên, lấy chỉ số lớn hơn. Màu RGB dùng bilinear. Với cặp cùng kích thước cần khớp chính xác, đối chiếu byte RGBA và nhãn trên lưới gốc theo §07 trước khi diễn giải kết quả.

[Hồi quy với snapshot](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/development/capture.py) yêu cầu đúng 200 × 150. Giữ nguyên điều kiện này tại P3. Dùng riêng [mã build và hồ sơ của từng mức](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/development/build.py). Phép kiểm thử công cụ không cung cấp số đo dGPU.

### Chạy một mức từ đầu đến cuối

1. Hoàn thành P3 trước và giữ ID phiên B2, A, batch P3. Nếu đã có P3, kiểm lại SHA, build, driver, giao thức, evaluator, raw và kết quả chấm trước khi dùng lại. Giữ đúng lịch sử nguồn. Một hồ sơ chỉ được tính một lần.
2. Với mỗi mức tiếp theo, mở Developer PowerShell ở gốc repo, nạp lại §01.1 với **tag riêng** như `dgpu-p1-r01`. Dùng cùng mã nguồn và môi trường. Thứ tự gợi ý là P3 → P1 → P2 → P4 → P5. Ghi thứ tự thật, nguồn điện, nhiệt độ và xung khi có. Đưa máy về điều kiện tương đương trước mỗi mức. Không đổi lưới trong khi còn phiên đang chạy.
3. Chạy khối dưới một lần cho mức mới. Lệnh `--apply` của `select_scalability_level.py` chỉ đổi hai kích thước trong JSON. Cấu hình và biên dịch lại là bắt buộc khi đổi mức. Chỉ dùng một `BlackHole3D.exe` cho A–F trong cùng mức. Lưu revision, hash cấu hình và các thay đổi cục bộ đi kèm hồ sơ.

```powershell
$studyLevel = (Read-Host 'Chọn P1, P2, P3, P4 hoặc P5').Trim().ToUpperInvariant()
if ($studyLevel -cnotmatch '^P[1-5]$') { throw 'Sai mức P' }
$selector = 'tools/b3/select_scalability_level.py'
if (!(Test-Path -LiteralPath $selector)) { throw 'Kiểm tra revision và đường dẫn tools/b3/select_scalability_level.py' }
$studyFile = "$ev/configs/development.json"
Assert-BHNew "$notes/development.json"
Invoke-BHChecked $py @($selector,$studyLevel)
Invoke-BHChecked $py @($selector,$studyLevel,'--apply')
Copy-Item -LiteralPath $studyFile -Destination "$notes/development.json"
Copy-Item -LiteralPath $selector -Destination "$notes/select_scalability_level.py"
Invoke-BHChecked git @('diff','--binary',"--output=$notes/study.diff",'HEAD')
Get-FileHash $studyFile -Algorithm SHA256
Invoke-BHChecked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=ON',
    "-DPython3_EXECUTABLE=$py")
Invoke-BHChecked cmake @('--build','--preset','MSVC-Release','--target','BlackHole3D','--parallel','4')
Invoke-BHChecked $py @('-m','unittest','discover','-s','benchmarks/tests','-v')
Push-Location $ev
try { Invoke-BHChecked $py @('-m','unittest','discover','-s','tests','-v') }
finally { Pop-Location }
```

4. Xác nhận GPU và bằng chứng driver của `BlackHole3D` theo §02.3. Trỏ `$b2` về **phiên snapshot gốc** đã kiểm ở P3 theo §01.2. Nạp lại §05.2 để đọc `$base` và `$lock`. Nạp lại phần khai báo và hàm ở §07.1 trong cửa sổ đang dùng để đọc đúng lưới mới, sau đó thu A. Tại P1, P2, P4 và P5, A chạy trace độc lập và chấm với reference. Không gắn `--snapshot-session`, không yêu cầu ảnh bằng snapshot và không ghi nhận đã vượt qua hồi quy B2→A ở các mức này. Dùng manifest của A tại chính mức hiện tại làm `$first`.
5. **Mức phụ**: bỏ §07.2, §08.1 và batch §09. Giữ $aid='verify'. Sau A trace ở bước 4, không thu lại A:

```powershell
Invoke-BHDiagnostic 'B' 'trace'
Invoke-BHDiagnostic 'A' 'images'
Invoke-BHDiagnostic 'B' 'images'
Invoke-BHChecked $py @('tools/b3/plan_ab_scalability.py','plan',$tag,'--pairs','5')
Get-Content "build/$tag/ab-level.json"
Import-Csv -LiteralPath $schedule | Format-Table
```

Nạp hàm §08.2, chạy lại khối **chọn một dòng** §08.3 cho từng phiên. Dòng 1–2 workload AB, 3–12 timing AB/BA/AB/BA/AB, 13–14 profile AB. Kiểm điều kiện timing từ dòng 3. Sau gián đoạn mở lịch cũ, không chạy lại plan. Giữ phiên hỏng và lý do; không chèn lượt muộn vào khối đã qua. Planner yêu cầu các khối timing xen kẽ trước profile. Nếu đã qua profile và thiếu cặp, dùng tag mới, dự trù thêm khối bằng --pairs ngay khi lập lịch.

```powershell
$batchId = "$tag-batch-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
Invoke-BHChecked $py @('tools/b3/plan_ab_scalability.py','select',$tag,'--batch-id',$batchId)
& $py $cli batch --batch "inputs/$batchId.json" --out "results/$batchId"
$code = $LASTEXITCODE
if ($code -notin 0,1) { throw 'Kiểm tra hồ sơ, ID, lưới và thứ tự capture' }
if ($code -eq 1) { Write-Warning 'Có kết quả trượt, xem từng báo cáo con' }
Import-Csv "$ev/results/$batchId/speedups.csv" | Format-Table
```

Mỗi mức phụ chỉ có tỷ số AB. Luôn chia thời gian trung bình A cho B ngay cả khi thu BA. Báo trung vị, min–max và số cặp hợp lệ/bị loại. Đọc được batch không đồng nghĩa đủ năm cặp.
6. Chấm xong và đóng gói theo §11 **trước khi chuyển mức**. Nếu mở lại, chọn đúng mức trong checkout của cùng revision và kiểm SHA256 của `development.json` với bản sao trong hồ sơ. Khôi phục đúng build và phiên gốc. Bộ kiểm [đối chiếu cấu hình đã lưu với checkout](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/development/build.py). Sau đợt cuối, trở về mặc định bằng khối sau. Đối chiếu SHA-256 với bản P3 gốc đã lưu. Nếu khác, xem diff trước khi tiếp tục. Bảo toàn các sửa đổi khác của người dùng.

```powershell
Invoke-BHChecked $py @('tools/b3/select_scalability_level.py','P3','--apply')
Invoke-BHChecked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=ON',
    "-DPython3_EXECUTABLE=$py")
Invoke-BHChecked cmake @('--build','--preset','MSVC-Release','--target','BlackHole3D','--parallel','4')
Get-FileHash "$ev/configs/development.json" -Algorithm SHA256
Invoke-BHChecked git @('diff','HEAD','--','src/blackhole-evaluation/configs/development.json')
```

### Kiểm bảng Complexity trước khi đổi mức

Lưu complexity_gpu.csv của batch với manifest và bảng pairs, speedups, accuracy, image_summary. Mỗi dòng là một cấu hình tại một mức: trung vị giữa các lượt trong từng chế độ; chỉ timing eligible tham gia. complexity_captures.csv giữ riêng từng lượt, số query và lý do loại. Ô trống là chưa có số đo. Sau khi trở về P3, chỉ định rõ các batch đã lưu:

```powershell
$folders = @((Read-Host 'Các batch ID cách nhau bởi dấu cách') -split ' ' | Where-Object { $_ } | ForEach-Object { "results/$_" })
Invoke-BHChecked $py (@("$ev/merge_complexity.py") + $folders + @('--out',"results/$tag-trend"))
```

Replay xuất complexity_cpu.csv theo nguồn và phiên. V=676, I=2500, N_c=3 cho 2028 đóng góp mỗi lần dựng đủ (suy từ mã, khác M=2 cầu GPU). B0: O(V(1+N_c)+I) mỗi lần. B1: khởi tạo O(V+I), kiểm tối đa O(1+N_c), khi đổi cộng O(V(1+N_c)+N_c). Tái sử dụng vẫn phải vẽ. VBO/EBO theo ca, lookup_total tích lũy. grid_ns bao cả trả về sớm; draw_grid_ns và frame_ns khác phạm vi.

GPU khởi tạo O(P), rồi thử bước, kiểm đĩa/biên và duyệt cầu. Khi số vòng tinh chỉnh bị chặn, công việc O(P + Σ(Aᵢ+Jᵢ+Rᵢ+Xᵢ)); Xᵢ ≤ M(1+Aᵢ) kể cả ứng viên loại nhanh. Chưa đếm riêng vòng tinh chỉnh. Euler/fixed/adaptive đủ stage dùng 1/6/7 RHS, báo RHS thực. Chia ns cho 10⁶ để ra ms; timestamp compute bao dispatch, không tách thời gian từng RHS, không cộng thời gian CPU và GPU. Năm điểm khảo sát P ở M=2, không chứng minh tiệm cận.

### Đọc kết quả và tìm khoảng giao hiệu năng

Mỗi mức tạo một batch riêng. Lấy năm tỷ số cùng khối tại P đang xét, rồi tính trung vị như §10.1. Mỗi tỷ số cần ít nhất 5 cặp hợp lệ. Thiếu cặp thì bổ sung theo thiết kế đang dùng (§08 ở P3, planner AB ở mức phụ), tuyệt đối không mượn cặp của P khác.

| Câu hỏi | Cách lập bảng hoặc biểu đồ |
|---|---|
| B2 và B3 thay đổi ra sao khi tăng P? | Trục hoành là số tia đầy đủ, trục tung là trung vị của frame time trung bình từng lượt, tính bằng ms. Vẽ riêng A và B, thêm khoảng min–max. Đối chiếu FPS và P99 của cùng các lượt. |
| Ở mức nào B3 bắt đầu có lợi? | Vẽ median của năm tỷ số thời gian A/B theo P với đường chuẩn 1. Lớn hơn 1 nghĩa là B nhanh hơn. Nếu hai điểm kề nhau nằm hai phía của 1, chỉ báo khoảng giao giữa hai mức. Nếu khoảng dao động chứa 1, ghi nhận kết quả chưa ổn định. Không nội suy thành ngưỡng chính xác. |
| Công việc thay đổi ở đâu? | Đối chiếu bước nhận/tia, bước loại/tia, RHS/tia, số lần xét giao, lỗi và budget từ `workload`. Tách thời gian GPU compute từ `profile`, CPU/GPU utilization và RAM/VRAM từ phiên tài nguyên. |
| Có đánh đổi chất lượng ảnh không? | Đọc sai số quỹ đạo và sự kiện so với DOP853 FP64. Báo riêng MAE RGB, event/ID của CE và DF theo pha. Những phép này chưa đo sai lệch của từng độ phân giải đầy đủ so với ảnh độ phân giải cao. |

Mẫu bảng tổng hợp thủ công cho báo cáo, mỗi dòng ứng với một mức và một cấu hình. Giữ bảng tỷ số ghép cặp trong `pairs.csv` và `speedups.csv` riêng. Các tên cột dưới đây chỉ là gợi ý cho bảng tự lập.

```csv
level,config,full_width,full_height,full_rays,lod_width,lod_height,observed_rays_300,valid_runs,median_mean_frame_ms,median_fps,median_p99_ms,accepted_per_ray,rejected_per_ray,rhs_per_ray,errors,budget,build_id,batch_id
```

**Giới hạn kết luận.** Thí nghiệm quét P trong khoảng 7.500–120.000 tia ở cùng cảnh với M = 2. Phân bố số bước S được quan sát theo các tia, chưa được điều khiển độc lập. Không suy rộng đến một triệu tia, các số lượng vật thể khác hoặc phần cứng khác. Xem [Scalability Study trong báo cáo](https://github.com/quocthaile/astrophysical-simulation-thesis/blob/HEAD/chapters/experiments-blackhole.tex#L229-L246).

<a id="report"></a>

## 10 · Lấy số liệu cho khóa luận

### 10.1 · Quy tắc tính

Với 300 frame sau warmup, tổng thời gian T tính bằng ns và dãy thời gian đã sắp tăng theo hạng từ 1, dùng [frame_stats](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/core/timing.py).

$$
\bar t_{\mathrm{ms}}=\frac{T}{300\times10^6},\qquad
\mathrm{FPS}=\frac{300\times10^9}{T},\qquad
P99_{\mathrm{ms}}=\frac{t_{(297)}}{10^6}.
$$

Với X là đối chứng và Y là cấu hình khảo sát, tính cho từng khối i trước khi lấy trung vị.

$$
S_i(X\to Y)=\frac{\bar t_{X,i}}{\bar t_{Y,i}},\qquad
\Delta t_i(\%)=100\left(1-\frac{\bar t_{Y,i}}{\bar t_{X,i}}\right).
$$

- **Speedup** lớn hơn 1 nghĩa là Y nhanh hơn. Báo median, min–max, số cặp hợp lệ và số cặp loại. Tính A→F trực tiếp trong từng khối. Không nhân các median, không cộng tỷ lệ phần trăm, không gộp 9.000 frame thành quan sát độc lập.
- **B0/B1** dùng `grid_ns` cho cả lời gọi `generateGrid()`, bao gồm lần trả về sớm. `draw_grid_ns` đo phạm vi khác. `S_grid` và `S_frame` được xét riêng. Không so thời gian replay với timing F8/F9.
- **Workload** dùng tổng `accepted` chia tổng `P` và tổng `rhs` chia tổng `P` trong 300 frame. Fixed-step đủ bước dùng 6 RHS. Adaptive có 7 stage khi hoàn thành và thêm công việc do bước bị loại. Đọc bộ đếm thực khi xảy ra lỗi.
- **Profile** đối chiếu `grid_ns`, `draw_grid_ns`, `dispatch_cpu_ns`, `swap_ns` và `gpu_grid_ns`, `gpu_compute_ns`, `gpu_quad_ns` trong bảng phù hợp. Một cặp GPU timestamp đo phạm vi lệnh GL. Không cộng CPU với GPU hoặc cộng thời gian con vào thời gian cha. Chia ns cho 10⁶ để đổi ra ms. Báo số mẫu query thực có. Ô thiếu không tính là 0.
- **Tài nguyên** dùng một lượt riêng với Performance Monitor. Ghi PID và khoảng UTC từ manifest hoặc `events.csv`. Ghép `Process\ID Process` với `% Processor Time`, `Working Set - Private`, `Private Bytes`, `GPU Engine\Utilization Percentage` và `GPU Process Memory\Dedicated Usage`, `Shared Usage`. Ghi rõ adapter, engine, kỳ lấy mẫu và cách chuẩn hóa CPU. Không cộng tùy ý các engine. Báo riêng RAM, bộ nhớ GPU dùng chung và chuyên dụng.

<a id="queries"></a>

#### Kiểm timestamp trong phiên profile

Đọc `gpu_scope` của đúng phiên. Với `gl_command_v1`, mỗi cặp mốc GPU chỉ bao một lệnh. Không gán phạm vi này cho dữ liệu replay cũ nếu manifest của nó không xác nhận.

| Stage | Cột thời gian GPU | Lệnh giữa hai mốc | Cột CPU cho cả hàm |
|---|---|---|---|
| `grid` | `gpu_grid_ns` | `glDrawElements` | `draw_grid_ns` |
| `compute` | `gpu_compute_ns` | `glDispatchCompute` | `dispatch_cpu_ns` |
| `quad` | `gpu_quad_ns` | `glDrawArrays` | `quad_cpu_ns` |

Kiểm `queries.csv` với 360 × 3 = 1.080 dòng theo thứ tự frame và stage. Chỉ tính frame 60–359 có `available=1`, tối đa 300 mẫu cho mỗi stage. Đối chiếu `stop_ns − start_ns` với `elapsed_ns` bằng số nguyên đủ rộng và xem `read_frame`. Giá trị 360 chỉ thời điểm đọc đuôi, không thêm vào số frame. Khi thiếu mẫu, ghi `reason`. Xem [phạm vi và bộ đọc](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/common/evidence.py) và [hợp đồng dữ liệu](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/DU_LIEU.md#frame).

### 10.2 · Bản đồ từ CSV đến từng phần báo cáo

| Phần khóa luận | Bảng hoặc hình cần điền | Nguồn |
|---|---|---|
| Chương 1 và 3 | Phạm vi B0–B3, RQ1, RQ3, DOP853 FP64 và B2 Mixed Precision | Manifest từng phiên, revision, cấu hình và bảng §07 |
| Chương 5 · baseline | Số mẫu B0, null, sai số trạng thái, sai số tích phân và mô hình | `initial_summary.csv`, `euler_summary.csv` |
| Chương 5 · CPU Hot Path Optimization | Ca khớp, số lần VBO/EBO/lookup, `S_grid`, `S_frame`, lý do loại | Replay `validation.csv`, `scenes.csv`, `comparisons.csv`, `issues.json` |
| Chương 5 · độ chính xác | Tia, bước, XYZ, góc, N, E, Lz, L, sự kiện, hồi quy B2→A | `reference.csv`, `solvers.csv`, `events.csv`, `regression.csv` |
| Chương 5 · Precision Trade-off | 4 tổ hợp, sai số từng tia, GPU ms, ray/s, tỷ số chi phí | `*-summary.csv` ở preflight, `b2-vs-fp32.csv`, `raw/precision-timing/summary.csv` và `pairs.csv` |
| Chương 5 · Ba kỹ thuật renderer | 7 cặp ở §09, FPS, frame time, P99, RHS/tia, tỷ lệ sai ảnh và speedup | Batch `accuracy.csv`, `image_summary.csv`, `groups.csv`, `speedups.csv` và workload |
| Chương 5 · Scalability Study | Đường thời gian A/B theo P, khoảng giao, P thực và các cặp bổ sung | [§09.1](#scalability), 5 batch riêng, workload, profile và báo cáo sai số |
| Sau Ablation Study | A→F riêng, cùng đường camera. Nêu giới hạn chất lượng khi giảm lưới | `pairs.csv` lọc `pair=AF`, `speedups.csv` và báo cáo ảnh CE, DF |
| Chương 6, 7 và phụ lục | Điều kiện đo, quy trình, số bị loại, kết luận theo RQ, phạm vi một máy và một đường camera | `plan.json`, manifest, ID, bằng chứng driver, nhật ký và checksum |

Trong [Chương 5](https://github.com/quocthaile/astrophysical-simulation-thesis/blob/HEAD/chapters/chapter5.tex#L858-L868), phần thực nghiệm nạp [experiments-blackhole.tex](https://github.com/quocthaile/astrophysical-simulation-thesis/blob/HEAD/chapters/experiments-blackhole.tex#L257-L303). Giữ bốn tiểu mục đồng cấp **Precision Trade-off**, **Adaptive Geodesic Marching**, **Early Termination**, **Dynamic Ray/Resolution LOD**. Biểu đồ tốc độ nên có đủ 7 cặp và một hàng AF riêng, đường chuẩn S=1. Khi vẽ sai số ảnh, đặt điểm đúng 12 frame đã thu. Với năm mức cùng đường `path`, chỉ kết luận về xu hướng theo số tia P trong phạm vi khảo sát.

### 10.3 · Tra cứu kết quả các đợt trước

Xem [Tổng hợp kết quả đo B0–B2](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/benckmark/TONG_HOP_KET_QUA_DO_B0_B2.md) để tra đúng thiết bị, phiên, revision và giới hạn của từng phép đo. Giữ kết quả các đợt trước tách biệt với bảng dGPU hiện hành.

<a id="archive"></a>

## 11 · Lưu hồ sơ và kiểm tra khả năng chấm lại

Ghi vào nhật ký ngoài raw cho từng lượt tối thiểu các trường sau. Có thể lưu dưới `build/<tag>/log.csv`.

```csv
session_id,analysis_id,checkout_sha,build_id,gpu,driver,mode,scene,config,block,start_utc,end_utc,status,reason
```

Đoạn sau tạo ZIP **ngoài repository**, giữ đường dẫn tương đối. Danh sách chọn theo tag hiện tại, cộng các ID cũ bạn đã gán tại §01.2. Bổ sung ID khác ở `$extraIds` khi cần, kể cả phiên A–F hoặc batch cũ. Xem lại danh sách trước khi xác nhận. Nếu có phiên còn `ready.key`, đoạn mã bỏ qua thư mục phiên đó và cảnh báo. Giữ riêng phiên dở, không xóa khóa thủ công. Chỉ chọn các phiên đã đóng để bàn giao. Nếu cần giữ log lỗi của phiên dở, lưu bản sao log đã kiểm tra trong thư mục nhật ký. Lệnh này không gửi dữ liệu đi.

```powershell
$extraIds = @()
$ids = @($b2,$pre,$timed,$replay) | ForEach-Object { Split-Path $_ -Leaf }
$zip = Join-Path (Split-Path $root -Parent) "$tag-results.zip"
Assert-BHNew $zip
$paths = @()
$relativeRoot = Split-Path $root -Leaf
foreach ($sub in $raw,"$ev/inputs","$ev/results") {
    if (!(Test-Path "$root/$sub")) { continue }
    foreach ($entry in Get-ChildItem -LiteralPath "$root/$sub" -Force) {
        $name = $entry.Name
        $label = if ($entry.PSIsContainer) { $name } else { $entry.BaseName }
        if ($name -notlike "$tag-*" -and $label -notin $ids -and $label -notin $extraIds) { continue }
        if ($sub -eq $raw -and $entry.PSIsContainer) {
            if (Test-Path -LiteralPath "$($entry.FullName)/ready.key") {
                Write-Warning "Giữ riêng phiên dở $name. Bỏ qua phiên này."
                continue
            }
            $pin = "$raw/.frame-locks/$name"
            if (Test-Path -LiteralPath "$root/$pin") { $paths += "$relativeRoot/$pin" }
        }
        $paths += "$relativeRoot/$sub/$name"
    }
}
foreach ($driverPath in @($cpuDriver,$frameDriver,"build/$tag-driver-b2.json")) {
    if (Test-Path -LiteralPath $driverPath) {
        $proofName = (Read-BHJson $driverPath).evidence
        if (!$proofName -or [IO.Path]::GetFileName($proofName) -ne $proofName) { throw 'Kiểm tra evidence' }
        $paths += "$relativeRoot/$driverPath"
        $paths += "$relativeRoot/build/$proofName"
    }
}
$paths += "$(Split-Path $root -Leaf)/build/$tag"
$paths = @($paths | Sort-Object -Unique)
$paths
if ((Read-Host 'Đã kiểm đúng danh sách và không có dữ liệu riêng tư ngoài dự kiến? Gõ YES') -cne 'YES') {
    throw 'Chưa đóng gói'
}
Push-Location (Split-Path $root -Parent)
try {
    foreach ($path in $paths) {
        if ((Test-Path -LiteralPath $path -PathType Container) -and
            (Get-ChildItem -LiteralPath $path -Recurse -Force -File -Filter 'ready.key')) {
            throw "Không đưa khóa riêng vào ZIP. Kiểm tra $path"
        }
    }
    Invoke-BHChecked tar.exe (@('-a','-cf',$zip) + $paths)
    $listing = & tar.exe -tf $zip
    if ($LASTEXITCODE -ne 0 -or $listing -match '(^|/)ready\.key$') { throw 'Kiểm tra lại ZIP' }
    $listing | Select-Object -First 20
    Get-FileHash -LiteralPath $zip -Algorithm SHA256
} finally { Pop-Location }
```

Giữ bản gốc, SHA-256 của ZIP, mã phiên và kết luận từng phép kiểm. Khi trao đổi, kiểm thông tin nhận diện máy trong ảnh và manifest. Nếu cần công bố bản đã ẩn thông tin, tạo bản riêng. Không sửa hồ sơ đã ký. Khi chấm lại, khôi phục đúng cấu trúc ở checkout tương thích, dùng `analysis_id` mới. Các đường `inputs/...` và `results/...` truyền cho `blackhole_evaluation.py` tính từ thư mục evaluator. Đường `--session` của runner tính từ gốc Git.

### Danh sách kiểm trước khi đưa số vào báo cáo

- [ ] Xác nhận đúng dGPU, driver, build, nguồn điện, môi trường và thời gian đo. Có giải thích cho phần thiếu.
- [ ] B0 ghi riêng số mẫu thu được và số trượt điều kiện vật lý. B1 có 19 + 3 ca và đối chứng âm.
- [ ] Tách quyền công bố thời gian lưới và toàn khung B0/B1. Ghi số cặp và nguyên nhân loại theo cảnh.
- [ ] CPU reference và B2 đúng hai mức. Có khóa đúng phiên. Precision có 4 tổ hợp, 166 cặp chẩn đoán FP32 với B2, 332 trạng thái và 24 lượt timing chính hoặc lý do bị chặn.
- [ ] A khớp snapshot B2 tại P3. Đủ trace, ảnh và workload A–F tại P3; chỉ A/B tại mức phụ. Xem riêng lỗi ảnh ở lưới giảm và hai mốc phục hồi.
- [ ] Bảy cặp thay một yếu tố và A→F trực tiếp đều có số cặp hợp lệ. Đánh dấu kết luận nào còn thiếu 5 cặp.
- [ ] Mỗi P có JSON, build ID, tag, batch và dữ liệu riêng. Kiểm P thực ở E/F. Ghi những mức còn thiếu trước khi vẽ đường scalability.
- [ ] ZIP gồm raw, index, chữ ký và pin của phiên frame, inputs, reports, batch JSON, lịch, nhật ký và bằng chứng driver. Không có khóa riêng.

<a id="manual-b2"></a>

## Phụ lục A · Đo tay snapshot B2 khi cần số liệu riêng

Đây là phép đo bổ sung của `BlackHole3D_fixed_step_dp5.exe` theo `manual-frame-v2`. Đối chứng A trong khối A–F vẫn là `BlackHole3D.exe` theo `manual-frame-v3`. Không dùng snapshot thay A và không thêm các lượt này vào lịch §08.

Nạp hàm §02.3 và §08.2. Ví dụ chạy một lượt profile tĩnh. Muốn đổi mode hoặc cảnh, đổi cả ID. Dùng cùng thao tác F8/F9 ở §08.3.

```powershell
$b2Driver = "build/$tag-driver-b2.json"
New-BHDriverFile $root $b2Driver @('BlackHole3D_fixed_step_dp5')
Invoke-BHFrame "$tag-b2-static-profile-01" 'profile' 'A' $aid $b2Driver 'B2' 'static'
```

Với `static`, không đổi camera. Với `camera`, chỉ kéo chuột trái ngang đều tay khi RECORDING, thả khi READY TO SAVE. Ghi số frame thực có chuyển động. Nếu thực hiện đủ khảo sát B2 riêng, mỗi cảnh có tối thiểu 5 timing hợp lệ, 1 profile và 1 workload, tổng 14 phiên dự kiến. Giữ riêng cảnh kéo tay và không xếp hạng cùng đường `path`.

<a id="manual-b2-batch"></a>

### Tổng hợp riêng các phiên snapshot B2

Chọn các phiên đã chấm thành công cùng điều kiện. Dùng `batch_entry.json` của từng phiên, chỉ lấy một lần phân tích cho mỗi lần thu. Nhập lần lượt các session ID và analysis ID. Nhấn Enter ở ô session ID để kết thúc chọn. Batch snapshot B2 không có khối A–F.

```powershell
$b2Members = @()
while ($true) {
    $sid = Read-Host 'Session ID của snapshot B2 hoặc Enter để kết thúc'
    if (!$sid) { break }
    $analysis = Read-Host 'Analysis ID'
    if ($sid -notmatch '^[A-Za-z0-9_-]{1,80}$' -or $analysis -notmatch '^[A-Za-z0-9_-]{1,80}$') {
        throw 'Kiểm tra ID'
    }
    $entry = Read-BHJson "$ev/results/$sid/$analysis/frame/batch_entry.json"
    if ($entry.command -cne 'frame' -or $entry.variant -cne 'B2' -or
        $entry.session_id -cne $sid -or $entry.analysis_id -cne $analysis -or
        $sid -in $b2Members.session_id) { throw 'Phiên sai hoặc trùng' }
    $b2Members += $entry
}
if (!$b2Members.Count) { throw 'Hãy chọn ít nhất một phiên B2' }
$b2BatchId = "$tag-b2-batch-" + (Get-Date -Format 'HHmmss')
$b2Selection = "$ev/inputs/$b2BatchId.json"
Assert-BHNew $b2Selection
Assert-BHNew "$ev/results/$b2BatchId"
@{batch_id=$b2BatchId; sessions=$b2Members} | ConvertTo-Json -Depth 8 |
    Set-Content -LiteralPath $b2Selection -Encoding utf8
& $py $cli batch --batch "inputs/$b2BatchId.json" --out "results/$b2BatchId"
if ($LASTEXITCODE -notin 0,1) { throw 'Kiểm tra hồ sơ B2 đã chọn' }
Invoke-Item "$ev/results/$b2BatchId/dashboard.html"
```

Xem `summary.csv` từng lượt và `groups.csv` nếu có. Chỉ công bố thống kê tốc độ cho nhóm có ít nhất 5 lượt timing hợp lệ cùng điều kiện. Kiểm lý do loại và tình trạng từng báo cáo con.

<a id="trouble"></a>

## Phụ lục B · Chẩn đoán nhanh

| Dấu hiệu | Việc cần kiểm tra |
|---|---|
| `CONFIG_HASH`, `MANIFEST_HASH`, `B2_SNAPSHOT_HASH` | Kiểm revision đầy đủ, byte cấu hình, shader và manifest. Đọc hồ sơ cũ bằng revision tương thích. Không sửa hash. |
| `PROCESS_EXIT` | Giữ mã thoát, stdout, stderr, run ID, chế độ, trạng thái query và manifest. Không ghi thời gian bằng 0, không suy ra watchdog từ mã thoát. Chỉ chạy bước độc lập khi gate của bước đó đạt; không dùng lượt thiếu frame để ghép cặp. |
| `STALE_EXE`, `AF_STALE_EXE`, `AF_SNAPSHOT_BUILD`, `FRAME_STAGE` | Kiểm đúng Release, đường runtime, EXE, DLL và shader nạp thật. Nếu phải build lại, thu lại các phiên phụ thuộc. |
| `VSYNC_UNVERIFIED` hoặc `POWER_UNVERIFIED` | Kiểm bằng chứng theo đúng EXE, swap interval, nguồn và power plan. Không suy tốc độ từ profile. |
| `UBO_UNDERSIZED` | Kiểm kích thước yêu cầu và cấp thực ở máy đang đo. Với B0/B1, đọc riêng `grid_valid` và `frame_valid`. |
| `PRECISION_PREFLIGHT`, `PRECISION_B2_LOCK`, `PRECISION_CONTEXT` | Đọc từng gate, trạng thái timestamp, phiên B2, lock, renderer, version, shader và cấu hình. Chỉ chạy tiếp phần độc lập. |
| `AF_PAIR_CONFIG` | Kiểm chiều `--against` ở §07.2. Chỉ dùng cặp collector hỗ trợ. |
| `FRAME_PATH`, `FRAME_WINDOW`, `FRAME_RAYS` | Kiểm focus, framebuffer 800 × 600, camera path, cờ và số tia. Không sửa raw. |
| Thiếu file sau F9 | Kiểm `plan.json`, `index.json`, `index.sig`, `raw/frame/manifest.json`, `startup.txt`, `clock.csv` và `events.csv`. Cần 360 frame đúng thứ tự. Ticket chỉ dùng một lần. |
| `AF_BLOCK_ORDER`, `AF_BLOCK_ROTATION`, `AF_BLOCK_UTC` | Đối chiếu đúng thứ tự F8/F9 thật với lịch và 6 ID trong mỗi khối. Giờ phân tích không xác định thứ tự thu. |
| `CONDITIONS_MISMATCH` hoặc số cặp thiếu | Kiểm `pair_conditions` và `pairs.csv`. Tách series khác build, driver, máy hoặc đường camera. Giữ lý do loại. |
| Thiếu số GPU | Profile xem `queries.csv` và số mẫu theo stage. Timing chính không thu query từng stage. Không điền 0 vào ô thiếu. |

<a id="sources"></a>

## Nguồn và phạm vi đối chiếu

[Thiết kế B2](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/design/B2_design.md) · [Thiết kế B3](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/design/B3_design.md) · [Giao thức B1](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/benckmark/B1_performance_validation.md) · [Nhật ký kiểm chứng B1](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/benckmark/B1_verification.md) · [Tổng hợp kết quả B0–B2](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/docs/benckmark/TONG_HOP_KET_QUA_DO_B0_B2.md)

**Nguồn đối chiếu:** [runner](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/run.py), [protocol B0/B1](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/benchmarks/b0_b1/protocol.json), [ngưỡng số học](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/configs/protocol.json) và [cấu hình A–F](https://github.com/quocthaile/black_hole/blob/b547c0eed6ba3873c8dee88467aa730df4740414/src/blackhole-evaluation/configs/development.json).

**Phạm vi sử dụng.** Lịch chạy và các ngưỡng trong tài liệu là căn cứ kiểm tra. Chỉ ghi nhận kết quả thực nghiệm khi có hồ sơ của đúng phiên, thiết bị và bản dựng.

