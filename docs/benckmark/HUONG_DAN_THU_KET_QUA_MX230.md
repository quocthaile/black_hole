# Thu và bàn giao kết quả Black Hole trên GeForce MX230

**Nếu đã thấy `NVIDIA GeForce MX230/PCIe/SSE2`, OpenGL 4.3 NVIDIA 556.12 và cả hai biến thể PASS:** giữ nguyên phiên `precision-check` đó. Làm phần 1 để khai báo đường dẫn, chọn **dùng phiên hiện có** ở phần 2, rồi sang phần 3. Không cần thu lại chỉ để đổi tên thư mục.

| Cần lấy | Bằng chứng | Có thể kết luận |
|---|---|---|
| Bước 4: precision preflight | Manifest, trạng thái GPU, bộ đếm và bảng sai số ở 4 tổ hợp | Công cụ chạy được trên MX230. Timestamp PASS không phải số đo tốc độ. |
| Bước 5: reference và B2 gốc | Dashboard reference, manifest B2, checkpoints, events, khóa B2 khi đạt | B2 gốc đạt hay trượt ở h và h/2. |
| Bước 5: Precision Trade-off | Đối chiếu FP32 thử với B2 gốc, 332 trạng thái precision, sau đó 24 lượt timing | Chỉ kết luận về chi phí khi đủ cặp timing hợp lệ. |
| Bước 6–8: renderer | Hồi quy B2 → A, trace/ảnh A–F, phiên F8/F9, batch | Hiệu năng toàn khung hình, tách biệt với thời gian kernel precision. |

Các lệnh dưới đây dùng **PowerShell trên máy MX230**, từ gốc repo, trong cùng cửa sổ. Công cụ đã đối chiếu ở commit `43a93eda37aab45c688ccecec079f7fcc8e4393d`. Không cần làm lại việc đổi tên mã nguồn của bước 2–3 hoặc sửa cấu hình để “chọn NVIDIA”.

## 1. Chuẩn bị đúng checkout, Python và bản build

Nếu máy chưa có repo, clone nhánh `research/blackhole-b3-adaptive` từ `https://github.com/quocthaile/black_hole.git` với lịch sử Git, không chỉ tải ZIP nguồn. Phép kiểm snapshot cần đọc commit cũ. Ghi lại commit thực dùng; giữ nguyên revision, shader và cấu hình trong một đợt so sánh.

```powershell
Set-Location 'D:\project\black_hole'   # sửa nếu máy của bạn dùng đường dẫn khác
$ErrorActionPreference = 'Stop'
git rev-parse HEAD
git status --short

if (-not (Test-Path '.venv/Scripts/python.exe')) {
    py -3.12 -m venv .venv
    if ($LASTEXITCODE) { throw 'Tạo venv thất bại' }
}
$py = (Resolve-Path '.venv/Scripts/python.exe').Path
function RunPy {
    & $py @args
    if ($LASTEXITCODE -ne 0) { throw "Python exit $LASTEXITCODE : $args" }
}
RunPy -c "import sys; print(sys.version); print(sys.executable); print(sys._base_executable)"
RunPy -m pip install -r benchmarks/b2/precision/requirements.txt

$tag = 'mx230-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$ev = 'src/blackhole-evaluation'
$run = 'benchmarks/run.py'
$build = 'build/msvc-vs2026'
$b = "benchmarks/results/$tag-b2"
$a = "benchmarks/results/$tag-A-trace"
RunPy benchmarks/b0_b1/generate.py --check
RunPy benchmarks/b2/check_snapshot.py --check
```

Không cần activate venv. Nếu mở lại PowerShell, khai báo lại hàm và biến; **dùng lại đúng ID khi đọc phiên cũ**, dùng ID mới khi thu. Cắm nguồn, ghi chế độ điện, driver, GPU và nếu có thì nhiệt độ/xung. Trong Windows Graphics chọn **High performance – GeForce MX230** cho Python và renderer. B2/A–F có thể chạy bản sao EXE trong thư mục phiên: tên EXE trong build hoặc GPU liệt kê bởi Windows chưa chứng minh GPU thực chạy.

Để thu B2 và renderer: kiểm `VCPKG_ROOT` trỏ tới vcpkg có `scripts/buildsystems/vcpkg.cmake`; dùng VS 2026 C++ x64, CMake ≥ 4.2. Trong **VS Code → CMake Tools**, chọn configure preset **msvc-vs2026**, build preset **MSVC-Release**, cấu hình lại và **Clean Rebuild** cả `BlackHole3D_fixed_step_dp5` lẫn `BlackHole3D` từ nguồn cuối. Không cần bật target B1 chỉ để thu B2/A–F. Preflight Python không cần EXE C++. Nếu cần kiểm riêng build OFF/ON và test của bước 2, xem [quy trình build và kiểm snapshot](B1_performance_validation.md).

## 2. Giữ trọn phiên precision trên MX230

**Chọn một** trong hai cách dưới đây:

```powershell
# A. Đã có PASS: nếu $p vẫn trỏ đúng phiên thì không chạy lại dòng này.
$p = Read-Host 'Nhập đường dẫn phiên đã PASS, ví dụ benchmarks/results/gpu-check-20270101-140000'
```

```powershell
# B. Chưa có phiên, hoặc cần thu mới sau khi đổi nguồn/driver:
$p = "benchmarks/results/$tag-precision"
RunPy $run precision-check --session $p
```

```powershell
$pm = Get-Content "$p/manifest.json" -Raw -Encoding utf8 | ConvertFrom-Json
$pm | Select-Object session,commit,RENDERER,VERSION,status,timestamp_bits,formal_timing_runs
if ($pm.RENDERER -notmatch 'MX230') { throw 'Đây không phải dữ liệu MX230' }
foreach ($name in 'FP32','Mixed Precision') {
    $v = $pm.variants.$name
    $v | Format-List
    if ($v.status -ne 'PASS' -or $v.timestamp -ne 'PASS' -or
        -not $v.numerical_gates.h -or -not $v.numerical_gates.half) {
        throw "Chưa đạt đầy đủ: $name. Giữ phiên này để chẩn đoán."
    }
}
```

Dưới `$p/raw/precision/`, hai thư mục **FP32** và **Mixed Precision** có shader thực nạp, input, trạng thái output và counters nguyên kiểu, cùng `h-summary.csv`, `half-summary.csv`, `h-errors.csv`, `half-errors.csv`. Hai bảng `h-paired.csv` và `half-paired.csv` ở cấp cha so trực tiếp hai precision. Mỗi tổ hợp có 33 mốc radial + 33 circle + 17 inclined = 83; tổng 332 trạng thái. Dòng λ=0 đo ảnh hưởng biểu diễn đầu vào. Nếu chỉ timestamp bị chặn, giữ các bảng accuracy đã tạo và ghi timing **BLOCKED**, không thay bằng CPU time.

## 3. Thu CPU reference và B2 gốc cho bước 5

```powershell
RunPy "$ev/blackhole_evaluation.py" reference --out "results/$tag-reference"
RunPy $run b2 --build $build --session $b
$bm = Get-Content "$b/raw/B2/manifest.json" -Raw -Encoding utf8 | ConvertFrom-Json
$bm | Select-Object session_id,gl_renderer,gl_version,capture_id,checkout_sha,frame_id,status
if ($bm.gl_renderer -notmatch 'MX230') { throw 'EXE B2 không dùng MX230; giữ phiên và thu lại bằng ID mới' }
if ($bm.gl_version -ne $pm.VERSION) { throw 'Kiểm lại driver/context trước khi ghép hai phiên' }
RunPy $run b2-analyze --session $b --analysis-id verify
$bId = Split-Path $b -Leaf
$report = "$ev/results/$bId/verify/b2"
Import-Csv "$report/convergence.csv" | Format-Table
Import-Csv "$report/events.csv" | Format-Table
Get-Content "$report/b2_lock.json"
```

Mở `$ev/results/$tag-reference/dashboard.html` và `$report/dashboard.html`. Reference phải đạt tự kiểm giữa DOP853 tight/control. B2 phải đạt trên 83 checkpoint và 5 ca sự kiện ở **mỗi** mức h. Exit 1 khi chấm là trượt tiêu chí, không phải lý do xóa raw; lỗi đầu vào/định danh phải được xử lý riêng. Chỉ evaluator của B2 gốc được tạo khóa B2.

### Đối chiếu FP32 thử với B2 gốc — không nhầm với FP32 so Mixed

Sau khi xác nhận cùng thiết bị, driver, rays, h và protocol, chạy đoạn dưới từ gốc repo. Nó chỉ **đọc** hai phiên, kiểm tên tia, λ, số bước/RHS và in sai lệch từng tia. XYZ tính theo đơn vị bán kính Schwarzschild. Không đặt ngưỡng mới hoặc coi khác biệt ở λ=0 là sai số do Mixed Precision.

```powershell
@'
import csv, json, sys
from pathlib import Path
import numpy as np

p, report, ev = map(Path, sys.argv[1:])
sys.path.insert(0, str(ev.resolve()))
from core.reference import STATE, delta, geometry
from core.precision import jobs

rays = json.loads((p / "source/src/blackhole-evaluation/configs/rays.json").read_text())
m = json.loads((p / "manifest.json").read_text(encoding="utf-8"))
for level, h in m["levels"].items():
    with (report / f"checkpoints_{level}.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    _, steps, labels = jobs(rays, h, np.float32)
    assert labels == [(r["case"], float(r["lambda"])) for r in rows]
    raw = p / "raw/precision/FP32"
    counts = np.load(raw / f"{level}-counts.npy")
    assert np.array_equal(counts[:, 0], steps) and np.array_equal(counts[:, 1], 6 * steps)
    assert all(int(r["accepted"]) == n and int(r["rhs"]) == 6*n for r,n in zip(rows, steps))
    q = np.load(raw / f"{level}-states.npy").astype(np.float64)
    b2 = np.array([[float(r[k]) for k in STATE] for r in rows])
    xyz = np.linalg.norm(geometry(q)[0] - geometry(b2)[0], axis=1)
    errors = delta(q, b2)
    for ray in rays:
        ix = [i for i,(name,t) in enumerate(labels) if name == ray["case"]]
        print(level, ray["case"], "xyz0", xyz[ix[0]], "max_xyz", max(xyz[ix]),
              "abs_state0", errors[ix[0]], "max_abs_by_component", errors[ix].max(axis=0))
'@ | & $py - $p $report $ev | Tee-Object -FilePath "$ev/results/$tag-fp32-vs-b2.txt"
if ($LASTEXITCODE) { throw 'Đối chiếu chưa hợp lệ' }
```

Nếu có sai lệch, kiểm trạng thái đầu do CPU FP64 chuyển sang FP32 so với `initRay()` của snapshot, thứ tự phép tính và điểm dừng trước khi diễn giải. Không đổi manifest, ngưỡng vật lý hoặc fixture để biến FAIL thành PASS.

### Đo timing kernel chính thức sau khi đã đối chiếu B2

`precision-check` chỉ kiểm công cụ. Trên MX230, dùng phiên accuracy và B2 đã PASS,
giữ nguyên nguồn điện/chế độ hiệu năng, đóng profiler và chương trình dùng GPU.
Revision cũ chỉ có preflight: kiểm tra `precision-timing --help` sau khi cập nhật runner.

```powershell
$t = "benchmarks/results/mx230-kernel-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
RunPy $run precision-timing --precision-session $p --b2-session $b --b2-lock "$report/b2_lock.json" --session $t
Get-Content "$t/manifest.json" -Raw | ConvertFrom-Json | Select-Object status,RENDERER,VERSION,formal_timing_runs
Import-Csv "$t/raw/precision-timing/summary.csv" | Format-Table
```

Không nhấn F8/F9. Mỗi lượt có 10.000 bản sao mỗi tia (30.000 tia). Mặc định
mỗi dispatch xử lý 3.000 tia, cùng cách chia cho hai biến thể. Chỉ cộng hiệu
timestamp GPU quanh dispatch; không tính upload, readback hoặc kiểm output.
Sau warmup (pair 0), mỗi mức h có 6 cặp luân phiên thứ tự. Xem timestamps và
bộ đếm trong từng JSON, tỷ số Mixed/FP32 theo cặp ở `pairs.csv`. Chỉ báo đủ
chiến dịch khi manifest PASS và có 24 lượt chính thức. Nếu lỗi, giữ nguyên
phiên, điều tra lý do và dùng ID mới; không ghép các lượt dở. Khi đóng gói
ở phần 5, thêm đường dẫn `$t` nếu ID timing không bắt đầu bằng `$tag`.

## 4. Những kết quả tiếp theo trong kế hoạch

### Bước 6 — kiểm hồi quy B2 → A trước, rồi kiểm A–F

Với đợt MX230 đã thu, phiên B2 là `mx230-step5-20270101-135846-b2`;
phiên kernel `mx230-kernel-20270101-144357` **không** phải đầu vào của
`--snapshot-session`. Giữ nguyên build Release, GPU và driver khớp phiên B2.
Chạy tại gốc repo trên máy MX230, sau khi khai báo `$py` và hàm `RunPy` ở
phần 1. Không cần F8/F9 khi thu trace hoặc ảnh. Đặt tag mới cho mỗi đợt:

```powershell
$run = 'benchmarks/run.py'
$ev = 'src/blackhole-evaluation'
$build = 'build/msvc-vs2026'
$b = 'benchmarks/results/mx230-step5-20270101-135846-b2'
$tag = 'mx230-step6-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$prefix = "benchmarks/results/$tag"
$a = "$prefix-A-trace"
RunPy $run af --build $build --session $a --config A --mode trace --snapshot-session $b
RunPy $run af-analyze --session $a --analysis-id verify
$aId = Split-Path $a -Leaf
Import-Csv "$ev/results/$aId/verify/af/regression.csv" | Format-Table
```

Chỉ đi tiếp khi A được chấm PASS và mọi dòng regression (cả trace lẫn ảnh
snapshot RGB 800×600) đều đạt. Nếu báo sai build/driver, không sửa manifest
hoặc thay bằng phiên kernel. Nếu khác số học, xem `differences.csv` và
`difference.ppm` (nếu có). Không dùng A để kết luận speedup so với B2.

**Các lượt còn lại:** A trace ở trên đã có, không thu lại. Khối sau chạy
tuần tự, mỗi phiên một mode và preset mặc định. B được chấm với cùng CPU
reference như A, không so từng bước adaptive với bước cố định. Các cặp
`--against` chỉ dùng theo hướng collector hỗ trợ.

```powershell
$base = Get-Content "$b/raw/B2/manifest.json" -Raw | ConvertFrom-Json
$dev = Get-Content "$a/raw/AF/manifest.json" -Raw | ConvertFrom-Json
if ($dev.gl_renderer -notmatch 'MX230' -or $dev.gl_renderer -ne $base.gl_renderer -or
    $dev.gl_version -ne $base.gl_version) { throw 'Không khớp GPU/driver B2 → A' }
foreach ($mode in 'trace','images') {
    $against = @{ C='A'; D='B' }
    if ($mode -eq 'images') { $against.E='C'; $against.F='D' }
    foreach ($label in 'A','B','C','D','E','F') {
        if ($mode -eq 'trace' -and $label -eq 'A') { continue }
        $s = "$prefix-$label-$mode"
        RunPy $run af --build $build --session $s --config $label --mode $mode
        $meta = Get-Content "$s/raw/AF/manifest.json" -Raw | ConvertFrom-Json
        if ($meta.gl_renderer -ne $dev.gl_renderer -or $meta.gl_version -ne $dev.gl_version -or
            $meta.build_id -ne $dev.build_id) { throw "Không cùng build/GPU/driver: $s" }
        $pairArgs = @()
        if ($against.ContainsKey($label)) {
            $pairArgs = @('--against', "$prefix-$($against[$label])-$mode")
        }
        RunPy $run af-analyze --session $s --analysis-id verify @pairArgs
    }
}
```

**Nghiệm thu trước bước 7:**

1. Trace: xem `convergence.csv`, `events.csv` và dashboard từng phiên ở
   `src/blackhole-evaluation/results/<session>/verify/af/`. Kiểm 83 mốc và
   5 ca sự kiện mỗi mức; A/C/E có h và h/2, B/D/F dùng adaptive. C/A và D/B
   phải giữ đúng giao đầu, ID, λ và màu; bước dừng cuối có thể khác.
2. Ảnh: trong `images.csv`, A/C và B/D phải khớp cùng lưới. Với C/E và
   D/F, kiểm lưới đầy đủ và frame phục hồi 150, 270; ở lưới giảm chỉ báo
   MAE RGB, tỷ lệ khác event/ID, không coi ô trống là lỗi bằng 0.
3. Giữ cả raw, report, build ID và capture ID. Các lượt timing/workload/profile
   đo toàn khung theo bước 7 bên dưới, không suy từ các lượt trace hoặc ảnh.
   Khi đóng gói nhiều đợt có tag khác nhau, thêm từng tag/phiên vào danh sách.

### Sau khi bước 6 đạt
- **Bước 7 — timing renderer:** theo [hướng dẫn đo tay, §§11–12](HUONG_DAN_DO_TAY_B2_B3.md). Với mỗi lượt: `frame-prepare --variant development --config <A..F> --mode timing --scene path` kèm build, session và bằng chứng driver; mở đúng EXE theo ticket, **F8** ở READY, **F9** ở READY TO SAVE, rồi `frame-analyze`. Giữ focus, không di chuột ở cảnh path. Mỗi lượt 360 frame, bỏ 60 warmup. Chạy 5 khối **ABCDEF, BCDEFA, CDEFAB, DEFABC, EFABCD**; giữ log lượt loại và lý do. Thu `workload` và `profile` trong phiên riêng để giải thích chi phí. 30 phiên timing renderer không thay 24 lượt timing kernel.
- **Bước 8 — batch và báo cáo:** dùng các `batch_entry.json` đã xác minh, ghép đúng 6 ID/khối theo thứ tự trên; dùng mẫu batch ở §12 của cùng hướng dẫn. Chỉ báo speedup khi đủ 5 cặp hợp lệ của đúng build, thiết bị, driver và điều kiện chung. Báo riêng Precision Trade-off, Adaptive, Early Termination, Dynamic LOD và A → F. Nêu rõ mọi phép chưa đo.

## 5. Đóng gói để gửi hoặc kiểm tra lại

Chạy sau các phần đã hoàn thành. Tạo một archive **ngoài** repo, giữ đường dẫn tương đối để phân biệt raw, đầu vào của evaluator và báo cáo. Đoạn này lấy cả phiên precision đã có dù tên phiên không bắt đầu bằng `$tag`.

```powershell
$repo = (Get-Location).Path
$pId = Split-Path (Resolve-Path $p).Path -Leaf
$paths = @("benchmarks/results/$pId")
$paths += @(Get-ChildItem 'benchmarks/results' -Directory -Filter "$tag*" |
    ForEach-Object { "benchmarks/results/$($_.Name)" })
foreach ($sub in 'inputs','results') {
    $paths += @(Get-ChildItem "$ev/$sub" -Filter "$tag*" |
        ForEach-Object { "$ev/$sub/$($_.Name)" })
}
# Với các phiên frame, giữ cả pin công khai cần cho frame-analyze.
foreach ($s in @(Get-ChildItem 'benchmarks/results' -Directory -Filter "$tag*")) {
    if (Test-Path "$($s.FullName)/ready.key") {
        throw "Phiên $($s.Name) còn khóa riêng dùng một lần; không gửi khóa."
    }
    $pin = "benchmarks/results/.frame-locks/$($s.Name)"
    if (Test-Path $pin) { $paths += $pin }
}
$paths = @($paths | Sort-Object -Unique)
$paths    # kiểm danh sách; thêm ID ngoài $tag, batch JSON và bằng chứng driver nếu có
$zip = Join-Path (Split-Path $repo -Parent) "$tag-results.zip"
if (Test-Path $zip) { throw "Archive đã tồn tại: $zip" }
& tar.exe -a -cf $zip @paths
if ($LASTEXITCODE) { throw 'Đóng gói thất bại' }
& tar.exe -tf $zip | Select-Object -First 20
Get-FileHash $zip -Algorithm SHA256
```

Khi gửi, kèm **ID phiên, commit, tên GPU/driver, SHA-256 của ZIP và trạng thái từng phép đo**. Bên nhận giữ archive gốc và dùng checkout tương thích khi chấm lại; không sửa đường dẫn hoặc SHA trong manifest. Nếu chỉ cần kiểm nhanh bước 5, chỉ rõ dashboard reference, manifest B2, báo cáo B2 và phiên precision trong ZIP, đồng thời nói rõ đã có hay chưa có 24 lượt timing.
