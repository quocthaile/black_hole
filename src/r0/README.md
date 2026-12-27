# Black Hole R0 · Kiểm chứng ngoại tuyến

**Mã R0 nằm trong `src/r0/`.** Có thể mang riêng thư mục này sang máy khác. R0 dùng Python và tệp dữ liệu. Không cần Visual Studio, CMake, vcpkg, OpenGL, GPU hay bản build Black Hole để chạy ví dụ.

- Mở [báo cáo mẫu](examples/report/dashboard.html) bằng trình duyệt sau khi giải nén để xem ngay.
- Đọc [thiết kế và đối chiếu mã nguồn](THIET_KE.md) để xem ranh giới giữa renderer, bộ thu và R0.
- Xem [quy ước CSV và JSON](DU_LIEU.md) cho dữ liệu của bộ thu.

## Chạy trên Windows

Mở PowerShell ở thư mục gốc của repo. Lệnh đầu chuyển vào `src/r0/`. Nếu đã đứng trong thư mục đó, bỏ qua lệnh đầu.

```powershell
Set-Location .\src\r0
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe r0.py demo --out results/lan-01
Start-Process .\results\lan-01\dashboard.html
```

Mỗi lần chạy cần thư mục đầu ra mới. Bỏ `--out` để tự đặt tên theo giờ UTC. Các đường dẫn đầu vào và đầu ra tính từ vị trí của `r0.py`. Khi gọi từ gốc repo, có thể dùng `.\src\r0\.venv\Scripts\python.exe .\src\r0\r0.py demo`. Đường dẫn kết quả vẫn nằm trong `src/r0/results/`.

Nếu chỉ muốn xem B0/B1 lịch sử, dùng `py -3.12 r0.py cpu` ngay trong `r0/`. Chế độ này chỉ cần thư viện chuẩn.

## Đọc phiên B1

Chạy theo [§9 từ gốc repo](../../docs/B1_performance_validation.md#9-quy-trình-powershell).
`analyze.py` ghi đầu vào dưới `src/r0/inputs/<session>/<analysis>/<scene>/` và tự gọi CLI.
Để đọc lại riêng cảnh static, dùng các biến phiên và ID phân tích của §9.

```powershell
python src/r0/r0.py benchmark --experiment "inputs/$id/$analysis/static/experiment.json"
if ($LASTEXITCODE -ne 0) { throw 'R0 benchmark' }
```

Với dữ liệu mới, xem riêng `grid_valid`, `frame_valid`, `pairs.csv` và `metrics.csv`.
Khi thiếu bằng chứng VSync, chỉ có thể xác nhận đầu ra. Khi UBO thiếu,
FPS và P99 nếu có chỉ dùng chẩn đoán. Tỷ số bị khóa hiển thị bằng dấu gạch ngang.
Để kiểm tra lại raw và tạo thêm dashboard, dùng ID phân tích mới.

## Năm lệnh của bản thử

| Lệnh sau `python r0.py` | Nguồn | Kết quả |
|---|---|---|
| `demo` hoặc để trống | Bảng Mesa cũ và ba tia định nghĩa trước | Kiểm tra B0/B1, sinh R0, quét DP5 CPU |
| `cpu` | `examples/cpu-archive.csv` | Đọc lại bằng chứng 19 + 3 ca. Không đo thời gian |
| `reference` | `configs/rays.json` | Tạo 83 mốc chung, tự kiểm tra R0 và thử hội tụ |
| `benchmark --experiment inputs/static/experiment.json` | Hai CSV kiểm chứng mới, tùy chọn thêm thời gian | Kiểm tra cặp B0/B1 rồi tổng hợp thống kê nếu đủ điều kiện |
| `compare --variant B2 --csv inputs/b2/checkpoints.csv` | Mốc GPU do bộ thu xuất | So ba đoạn cơ sở với R0. Dùng `B3` cho bộ thích nghi |

Hai lệnh cuối cần dữ liệu của renderer. Các tệp `*.template.*` chỉ mô tả định dạng. Không đổi tên kết quả R0 thành đầu vào GPU.

## Bố trí thư mục

| Đường dẫn trong `black_hole/src/r0/` | Mục đích |
|---|---|
| `r0.py` | Xử lý lệnh, lưu nguồn gốc và mã thoát |
| `core/grid.py` · `core/timing.py` | Kiểm chứng B0/B1 và thống kê theo cặp |
| `core/reference.py` · `core/convergence.py` · `core/compare.py` | Nghiệm độc lập, quét bước DP5 CPU và chấm mốc B2/B3 |
| `core/files.py` · `core/report.py` | Đọc ghi dữ liệu, dựng báo cáo HTML cục bộ |
| `configs/` | Ngưỡng và điều kiện đầu có phiên bản |
| `examples/` | Dữ liệu lịch sử, mẫu đầu vào, báo cáo đã chạy |
| `inputs/` | Một thư mục cho mỗi lần thu dữ liệu thực |
| `results/` | Một thư mục mới cho mỗi lần phân tích |
| `tests/` | Kiểm thử tự động, dữ liệu giả chỉ tồn tại trong lúc thử |
| `.venv/` | Môi trường Python được tạo tại máy sử dụng |

## Đọc kết quả

Mở `dashboard.html` trong thư mục kết quả. `dashboard.json` lưu bảng tổng hợp, `manifest.json` ghi môi trường Python cùng SHA-256 của đầu vào và mã phân tích. CSV giữ số liệu chi tiết. Tài liệu HTML tự chứa, dùng ngoại tuyến.

- Mã thoát `0` cho biết các kiểm tra đã chọn đạt trong phạm vi dữ liệu được cung cấp.
- Mã `1` báo vượt ngưỡng hoặc chưa đủ điều kiện cho chỉ số chính.
- Mã `2` báo dữ liệu, đường dẫn hoặc môi trường không hợp lệ. Với lỗi xảy ra sau khi tạo thư mục đầu ra, xem `issues` trong `dashboard.json`.

Chạy kiểm thử trong `r0/` bằng `.\.venv\Scripts\python.exe -m unittest -v`. Bản mẫu được chạy với Python 3.12.16, NumPy 2.3.5 và SciPy 1.17.0 trên Linux x86-64. Dữ liệu mẫu tách biệt với các phiên Windows.

## Phạm vi

R0 chạy độc lập với [bộ thu C++/OpenGL](../../benchmarks/b1/run.py). Phần so quỹ đạo giới hạn ở ba đoạn không có giao điểm. Xem [lộ trình](THIET_KE.md#5-thứ-tự-triển-khai) cho các phép thử sự kiện, ca biên, profiling và LOD.
