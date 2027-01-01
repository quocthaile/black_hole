# Đo B0–B3 trên Windows từ một checkout B3

Dùng một checkout cho mọi **phiên mới**, nhưng không dùng chung lịch hay mẫu số giữa các loại thí nghiệm. Gõ từng bước khi sẵn sàng. Bản sửa thay định danh bộ thu replay: không đo tiếp plan đã chuẩn bị bằng bộ thu cũ. Khi chỉ đọc hồ sơ tương thích, giữ nguyên nguồn gốc, raw và hash; chọn ID phân tích mới. Hồ sơ khác giao thức hoặc phạm vi GPU phải đọc bằng phiên bản gốc.

## 1. Chuẩn bị một lần

Mở Developer PowerShell x64 của Visual Studio 2026 trong repo. Cần CMake ≥ 4.2, Python 3.12, vcpkg và driver OpenGL 4.3 core trên desktop thực. Không chuyển nhánh tự động.

~~~powershell
$ErrorActionPreference = 'Stop'
$repoRoot = git rev-parse --show-toplevel
if ($LASTEXITCODE -ne 0 -or !$repoRoot) { throw 'Hãy mở PowerShell trong repo black_hole' }
Set-Location -LiteralPath $repoRoot
$branch = git branch --show-current
if ($LASTEXITCODE -ne 0 -or $branch -cne 'research/blackhole-b3-adaptive') { throw 'Cần checkout B3' }
function CheckExit([string]$step) { if ($LASTEXITCODE -ne 0) { throw "$step : exit $LASTEXITCODE" } }
git rev-parse HEAD
CheckExit HEAD
git status --short
CheckExit status
$build = './build/msvc-vs2026'
$runner = './benchmarks/run.py'
$evaluation = './src/blackhole-evaluation'
$results = './benchmarks/results'
function NewSession([string]$kind) { Join-Path $results "$kind-$([guid]::NewGuid().ToString('N'))" }
if (!$env:VCPKG_ROOT -or !(Test-Path -LiteralPath "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake")) {
    throw 'Kiểm tra VCPKG_ROOT'
}
cmake --version
CheckExit CMake
if (!(Test-Path -LiteralPath './build/evaluation/Scripts/python.exe')) {
    py -3.12 -m venv ./build/evaluation
    CheckExit venv
}
$py = (Resolve-Path -LiteralPath './build/evaluation/Scripts/python.exe').Path
& $py --version
CheckExit Python
& $py -m pip install -r ./src/blackhole-evaluation/requirements.txt -r ./benchmarks/b2/precision/requirements.txt
CheckExit dependencies
& $py ./benchmarks/b0_b1/generate.py --check
CheckExit 'Snapshot B0/B1 và lịch sử Git'
& $py ./benchmarks/b2/check_snapshot.py --check
CheckExit 'Snapshot B2'
cmake --preset msvc-vs2026 -DBLACK_HOLE_B1_BENCHMARK=ON
CheckExit configure
cmake --build --preset MSVC-Release
CheckExit build
$targets = 'BlackHole3D','BlackHole3D_baseline','BlackHole3D_cpu_hotpath','BlackHole3D_fixed_step_dp5',
    'B0_validation','B1_validation','B1_negative_x','B0_profile','B1_profile','B0_timing','B1_timing',
    'B0_frame_only','B1_frame_only','B0_initial','B0_euler'
foreach ($target in $targets) {
    $bin = Join-Path $build "bin/Release/$target"
    foreach ($file in "$target.exe",'glew32.dll','glfw3.dll','geodesic.comp','grid.frag','grid.vert') {
        Get-Item -LiteralPath (Join-Path $bin $file)
    }
}
~~~

Đối chiếu HEAD, trạng thái Git, phiên bản in ra và GPU thực ghi trong manifest. Dừng khi thiếu lịch sử hoặc runtime; không sao chép EXE, DLL, shader. Cờ ON chỉ cho cây build này; mặc định repo vẫn OFF. Giữ nguyên đến hết các phiên. RelWithDebInfo chỉ để chẩn đoán.

## 2. Replay B0/B1

Chuẩn bị bằng chứng driver thật cho **từng EXE** theo [hướng dẫn replay, mục 3–4](HUONG_DAN_BENCHMARK_B1.md): VSync để ứng dụng điều khiển, tắt giới hạn FPS, ghi VRR và lưu ảnh/bản xuất cạnh JSON. Không có bằng chứng thì không khai đã xác minh.

~~~powershell
$driverArgs = @()
# Chỉ khi đã xác minh driver và lưu bằng chứng như mục 3:
# $driverArgs = @('--driver','./build/driver.json')
function PrepareReplay($session) {
    & $py $runner prepare --session $session --build $build --with-profile @driverArgs
    CheckExit prepare
    & $py $runner validate --session $session
    $code = $LASTEXITCODE
    $gate = Get-Content -LiteralPath "$session/validation_gate.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    $gate | Format-List equivalent,timing_allowed,frame_valid,reasons | Out-Host
    if (!$gate.equivalent -or ($code -ne 0 -and !($code -eq 2 -and $gate.context.vsync_status -eq 'VSYNC_UNVERIFIED'))) {
        throw 'Validation không đạt; xem gate, raw và controls'
    }
}
$trial = NewSession replay-trial
PrepareReplay $trial
& $py $runner profile --session $trial --gpu off --scene static
CheckExit 'Profile thử'
~~~

Phiên đầy đủ bên dưới độc lập với lượt thử. Runner tự mở EXE theo lịch; giữ focus, không thao tác camera. Không đo timing nếu chỉ đủ điều kiện profile.

~~~powershell
$replay = NewSession replay
PrepareReplay $replay
& $py $runner profile --session $replay
CheckExit profile
$gate = Get-Content -LiteralPath "$replay/validation_gate.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if ($gate.timing_allowed) {
    & $py $runner timing --session $replay
    CheckExit timing
}
$analysis = 'review-' + [guid]::NewGuid().ToString('N')
& $py ./benchmarks/b0_b1/analyze.py --session $replay --analysis-id $analysis
$code = $LASTEXITCODE
if ($code) {
    Get-Content -LiteralPath "$replay/derived/$analysis/issues.json"
    if (!(Test-Path -LiteralPath "$replay/derived/$analysis/analysis.json")) { throw 'Phân tích bị chặn' }
}
& $py ./benchmarks/b0_b1/report.py --session $replay --analysis-id $analysis
CheckExit report
Invoke-Item -LiteralPath "$replay/derived/$analysis/dashboard.html"
~~~

`equivalent` kiểm đầu ra; thiếu validation không được đo. Thiếu xác minh VSync chặn timing, không chặn profile đã lên lịch. `frame_valid=false` (ví dụ `UBO_UNDERSIZED`) loại kết luận FPS/P99; chỉ báo cáo CPU lưới nếu chính chỉ số đó đủ điều kiện. Đối chiếu plan, index, manifest từng lượt và các cặp trong dashboard.

## 3. Kiểm số B0 và B2

Hai probe B0 có phiên riêng; không thay kiểm so đầu ra B0/B1. B2 dùng EXE fixed-step, không đo toàn khung ở đây.

~~~powershell
foreach ($kind in 'initial','euler') {
    $session = NewSession "b0-$kind"
    & $py $runner $kind --session $session --build $build
    CheckExit $kind
    & $py $runner "$kind-analyze" --session $session --analysis-id check
    CheckExit "$kind-analyze (xem dashboard và derived/check khi không đạt)"
}
$b2 = NewSession b2
& $py $runner b2 --session $b2 --build $build
CheckExit b2
& $py $runner b2-analyze --session $b2 --analysis-id check
$b2Code = $LASTEXITCODE
$b2Report = Join-Path $evaluation "results/$(Split-Path -Leaf $b2)/check/b2"
Import-Csv -LiteralPath "$b2Report/convergence.csv" | Format-Table
Import-Csv -LiteralPath "$b2Report/events.csv" | Format-Table
$lock = Join-Path $b2Report 'b2_lock.json'
if ($b2Code -or !(Test-Path -LiteralPath $lock)) { throw 'Chưa có khóa B2 đạt; xem dashboard B2' }
Get-Content -LiteralPath $lock
~~~

Đọc h và control_h của khóa đúng phiên; so các bước h = 1/32 và h/2 = 1/64. Adapter giữ raw/manifest, index và log dưới phiên; báo cáo CSV và dashboard ở `src/blackhole-evaluation/results/<id>/check/<initial|euler|b2>/`. Khi gọi lại evaluator, đường dẫn `--experiment inputs/…/experiment.json` tính từ thư mục evaluator, không phải gốc Git.

## 4. Precision: xác minh bốn ô trước khi đo kernel

Chạy trên MX230 dự kiến đo. Lượt thử timestamp không phải mẫu timing. Nếu lỗi, vẫn đọc manifest của **chính phiên vừa tạo**. Đoạn kiểm sau chỉ chặn quy trình Precision, không quyết định replay hay đo tay.

~~~powershell
$pre = NewSession precision-check
& $py $runner precision-check --session $pre
$preCode = $LASTEXITCODE
$manifest = Join-Path $pre 'manifest.json'
if (!(Test-Path -LiteralPath $manifest)) { throw "Thiếu $manifest (exit $preCode)" }
$m = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json -ErrorAction Stop
function ReadField($obj, $name) {
    if ($obj -is [pscustomobject] -and $obj.PSObject.Properties.Name -ccontains $name) {
        return ,$obj.PSObject.Properties[$name].Value
    }
}
$rows = foreach ($label in 'FP32','Mixed Precision') {
    $variant = ReadField (ReadField $m 'variants') $label
    foreach ($key in 'h','half') {
        $value = ReadField (ReadField $variant 'numerical_gates') $key
        [pscustomobject]@{ Variant=$label; Step=$key; Value=$value
            Pass=(($value -is [bool]) -and ($value -eq $true))
            Status=$variant.status; Timestamp=$variant.timestamp }
    }
}
$rows | Format-Table
$bad = @($rows | Where-Object { !$_.Pass -or $_.Status -cne 'PASS' -or $_.Timestamp -cne 'PASS' })
if ($preCode -or $m.status -cne 'PASS' -or $bad.Count -or $m.RENDERER -notlike '*MX230*') {
    throw "Precision bị chặn: exit=$preCode GPU=$($m.RENDERER) $($m.reason); xem bảng và raw"
}
~~~

Giá trị thiếu/null không đạt; chuỗi và số không được ép sang boolean. Xem `raw/precision/<biến thể>/<h hoặc half>-summary.csv` và `-errors.csv`. Chỉ sau khi 4/4 đạt, đúng timestamp, MX230 và có khóa B2 đúng phiên/driver, **chủ động chạy riêng**:

~~~powershell
$timed = NewSession precision-timing
& $py $runner precision-timing --precision-session $pre --b2-session $b2 --b2-lock $lock --session $timed
CheckExit precision-timing
Get-Content -LiteralPath "$timed/manifest.json"
Import-Csv -LiteralPath "$timed/raw/precision-timing/summary.csv"
~~~

Python tự kiểm lại kể cả manifest cũ ghi PASS: số học, giao thức, cấu hình bước, dữ liệu, danh tính GPU, lock và timestamp. Không sửa hồ sơ bị chặn. `pairs.csv` và `summary.csv` ở đây chỉ đo chi phí dispatch, không suy FPS.

## 5. Hồi quy B2 → A và trace/ảnh A–F

~~~powershell
$a = NewSession af-A-trace
& $py $runner af --config A --mode trace --snapshot-session $b2 --session $a --build $build
CheckExit 'Thu A'
& $py $runner af-analyze --session $a --analysis-id check
$aCode = $LASTEXITCODE
$ar = Join-Path $evaluation "results/$(Split-Path -Leaf $a)/check/af"
Import-Csv -LiteralPath "$ar/regression.csv"
Import-Csv -LiteralPath "$ar/events.csv"
if ($aCode) { throw 'Hồi quy chưa đạt; xem dashboard và raw/AF' }
~~~

A phải thu mới bằng BlackHole3D.exe. Dùng cấu hình trong [development.json](../../src/blackhole-evaluation/configs/development.json); xem [lệnh trace, images và cách chọn đối chứng ảnh](../../src/blackhole-evaluation/README.md#af). Trace và ảnh không thay timing.

## 6. Đo tay toàn khung

Chuẩn bị bằng chứng driver **riêng** cho đúng đường dẫn EXE B2 hoặc phát triển theo [mục driver](HUONG_DAN_DO_TAY_B2_B3.md#driver). Đối chiếu GPU thực trong manifest. Ví dụ dưới là hai lượt timing/static riêng. Không có bằng chứng thì bỏ đối số driver và chỉ đọc như chẩn đoán.

~~~powershell
function MeasureFrame($variant, $target, $extra, $driverArgs) {
    $session = NewSession "frame-$variant"
    & $py $runner frame-prepare --session $session --build $build --variant $variant --mode timing --scene static @extra @driverArgs
    CheckExit frame-prepare
    $plan = Get-Content -LiteralPath "$session/plan.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($plan.target -cne $target -or $plan.variant -cne $variant) { throw 'Sai plan' }
    $fullSession = (Resolve-Path -LiteralPath $session).Path
    Push-Location -LiteralPath (Join-Path $build "bin/Release/$target")
    try {
        & ".\$target.exe" --manual-frame "$fullSession" | Out-Host
        CheckExit 'Mở EXE bằng ticket'
    } finally { Pop-Location }
    & $py $runner frame-analyze --session $session --analysis-id check
    $code = $LASTEXITCODE
    $report = Join-Path $evaluation "results/$(Split-Path -Leaf $session)/check/frame"
    Invoke-Item -LiteralPath "$report/dashboard.html"
    if ($code) { throw 'Lượt không đạt; xem dashboard, raw/frame và derived/check' }
}
$b2Driver = @()
$aDriver = @()
# Khi đã xác minh: $b2Driver = @('--driver',$duongDanJsonB2)
# và $aDriver = @('--driver',$duongDanJsonBlackHole3D)
MeasureFrame B2 BlackHole3D_fixed_step_dp5 @() $b2Driver
~~~

Đợi **READY → F8 → 60 khung warmup → 300 khung ghi → READY TO SAVE → F9**, chờ EXE đóng rồi mới phân tích. Không truyền config cho EXE: ticket quyết định cấu hình. Với static không kéo chuột; với camera kéo theo hướng dẫn; path chỉ dành cho phát triển, để chương trình chạy quỹ đạo. Giữ focus. Nếu gián đoạn, giữ phiên lỗi và tạo ID mới, không tái dùng ticket.

~~~powershell
MeasureFrame development BlackHole3D @('--config','A') $aDriver
~~~

Để thu B–F thay mã ở **frame-prepare**; chọn đúng một mode timing/profile/workload và một cảnh mỗi phiên. Đối chứng là A đo lại trên cùng EXE phát triển. Xem [ghép khối theo session ID, analysis ID và thứ tự](HUONG_DAN_DO_TAY_B2_B3.md#af-batch): ít nhất năm cặp hợp lệ mới kết luận, không chọn lượt nhanh nhất. Đọc `pairs.csv`, `speedups.csv` và lý do loại. Chỉ tính speedup từ timing đủ điều kiện **trong cùng phương pháp**; không chia trực tiếp thời gian replay cho thời gian đo tay, không suy FPS từ profile, trace, ảnh hay Precision.
