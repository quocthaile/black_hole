# Giao diện dữ liệu R0-sketch-1

Các mẫu trong `examples/` là đề xuất cho phiên bản thử. Chúng không phải định dạng xuất đã có trong các target của commit `f5fef575`. CSV dùng UTF-8, có thể có BOM, phân cách bằng dấu phẩy và số thập phân dùng dấu chấm. Giữ nguyên tên cột, không ghi đơn vị vào ô số. Giá trị thiếu để trống.

## 1. Dữ liệu B0/B1 mới

Tạo `inputs/static/` cho một thí nghiệm, chép các mẫu `experiment.template.json`, `diagnostic.template.csv`, `original.template.csv` và `frames.template.csv` vào đó. Bỏ `.template` trong tên. Bổ sung dữ liệu từ bộ thu. Giữ bản gốc, ảnh, log và tệp băm cạnh các bảng. Khi chỉ xác nhận đầu ra, bỏ khóa `frames` khỏi JSON. Với các cảnh khác, dùng thư mục khác.

```powershell
.\.venv\Scripts\python.exe r0.py benchmark --experiment inputs/static/experiment.json
```

### Manifest của thí nghiệm

- `protocol` bằng `R0-sketch-1`. Ghi `scene`, `os`, `cpu`, `gpu`, `driver`, `build`, quy tắc `replay`, `clock` và ranh giới `frame_scope`. Giữ `compute` bằng [200,150] và `vsync` bằng false. Lưu thêm FOV, cửa sổ, camera, Gravity, số vật thể, chế độ nguồn, trình biên dịch và cách đồng bộ trong log hoặc khóa bổ sung.
- `B0` và `B1` mỗi bên có `target` đúng tên executable, `commit` đủ 40 ký tự hex thường và `config` riêng cho đúng bản đo. Gắn mã này với cấu hình và bộ shader thực nạp. `grid_floor_ns` là mức sàn đo dương, xác định từ kiểm tra đồng hồ trên máy, dùng để loại phép chia không đáng tin. Bản thử dùng cùng manifest cho lượt validation và timing.
- `input_sha256` chỉ chuỗi đầu vào của cảnh timing. `shader_sha256` chỉ bộ shader chung. Nên băm nội dung shader theo thứ tự tên cố định, quy đổi CRLF thành LF trước khi tính băm chung, lưu riêng băm byte gốc của từng tệp. Dùng 64 ký tự hex thường. Bộ thu có trách nhiệm xác nhận hai phía nạp đúng tệp.
- `diagnostic`, `original` và `frames` trỏ tới tệp nằm trong cây thư mục chứa JSON. R0 kiểm tra sự nhất quán các mã và băm lại các tệp đã đọc. Các chuỗi khai báo không chứng minh xuất xứ của phép đo.

### Kiểm tra đầu ra

Mỗi dòng là kết quả so một cặp B0/B1 tại cùng trạng thái. Hai lượt bổ sung metadata ở từng dòng. `b0_config` và `b1_config` khớp manifest. `shader_sha256` khớp mã chung. `b0_state_sha256` và `b1_state_sha256` là mã băm bằng nhau của đầu vào từng trạng thái, gồm camera và dãy vật thể theo thứ tự.

| Chế độ | Thứ tự và dữ liệu bắt buộc |
|---|---|
| `diagnostic` | 19 dòng theo bảng dưới. Ảnh lưới ở mọi dòng. Texture và ảnh cuối tại initial, orbit, mass_only |
| `original` | initial → orbit → x_only. Texture và ảnh cuối ở cả 3 dòng |

| Thứ tự diagnostic | Ca | B1 ghi VBO |
|---|---|---|
| 1 | initial | Có |
| 2–8 | static, orbit, zoom, y_only, radius_only, color_only, velocity_only | Không |
| 9–10 | x_only, repeat_x | Có, rồi không |
| 11–16 | z_only, mass_only, reorder, add, remove, empty | Có ở mỗi ca |
| 17–19 | empty_static, restore, restored_static | Không, có, không |

Mỗi chế độ khởi động lại bộ đếm. `b0_vertices` và `b1_vertices` đều bằng 676. `b0_indices` và `b1_indices` đều bằng 2.500. Mọi dòng yêu cầu `same_matrix=1`, `status=MATCH`, các cột đếm sai khác và `max_abs_dy_m` bằng 0. Ảnh không bắt buộc được phép bỏ trống, nếu cung cấp thì cũng phải trùng. Hai cột `vbo`, `ebo` theo tiền tố từng bản đếm số lần ghi trong ca. `viewProj_lookups_total` là số lũy kế. Chấp nhận tiền tố `b1a_` thay cho `b1_` khi bộ thu dùng tên cũ.

B0 ghi VBO và EBO mỗi ca, đồng thời tăng bộ đếm tra uniform mỗi lần. B1 ghi EBO và tra vị trí uniform một lần đầu chế độ. Việc cập nhật giá trị ma trận mỗi khung vẫn diễn ra. Quy tắc đếm này chỉ áp dụng cho chuỗi phát lại quy định. `cpu-archive.csv` là bảng lịch sử riêng từ `UIT-KLTN/data/` tại mốc Mesa `2c2a34b`, không dùng thay CSV mới.

### Thời gian

Theo `frames.template.csv`, ghi trọn từng lượt theo thời gian thực hiện, hai lượt cùng `pair_id` ở cạnh nhau. Mỗi `run_id` duy nhất. Dùng ít nhất 5 cặp, xen kẽ B0→B1 và B1→B0. `variant`, `scene`, `config`, `input_sha256` và `shader_sha256` phải nhất quán với cấu hình. `mode=timing` và `trace=0`.

- Mỗi lượt gồm đúng 360 dòng `frame` từ 0 đến 359. Giữ 300 dòng cuối. `frame_ms` dương, `cpu_grid_ns` là thời gian gọi `generateGrid()` trên CPU. `gpu_ms` dùng cho phép đo GPU riêng và có thể bỏ trống. `grid_rebuilt` là 0 hoặc 1 theo quan sát thực. Ghi mẫu khung đầu để phân tích khởi tạo riêng.
- FPS bằng $1000/\overline{t_\mathrm{frame,ms}}$. P99 lấy phần tử thứ 297 trong 300 giá trị tăng dần. Mỗi cặp cho một tỷ số $\overline{t_{B0}}/\overline{t_{B1}}$ ở từng phạm vi. Báo trung vị và khoảng nhỏ nhất–lớn nhất. Tỷ số dưới 1 nghĩa là B1 chậm hơn.
- Sai cấu trúc, thiếu một phía hoặc sai thứ tự làm lần nhập không hợp lệ. Sai đầu ra hoặc bộ đếm chặn tỷ số. Nếu một đồng hồ phụ thiếu mẫu hoặc trung bình lưới không vượt mức sàn, để trống tỷ số tương ứng cho toàn cảnh. Thiếu GPU vẫn giữ CPU. Không trừ chi phí đồng hồ vào từng mẫu.
- `runs.csv` ghi từng lượt, `ratios.csv` chỉ có khi có tỷ số hợp lệ, `comparisons.csv` tổng hợp theo chỉ số. Tệp xuất nằm trong thư mục kết quả mới, tách khỏi đầu vào.

## 2. Dữ liệu B2/B3

Dùng `checkpoints.template.csv`. Ghi theo thứ tự radial, circle, inclined, tổng cộng 83 dòng. Quy ước vị trí theo $r_s$, $T=ct/r_s$, $E_0=1$, góc radian và trục cực $+z$. Cột `dT,dr,dtheta,dphi` là đạo hàm theo λ. Dùng lưới λ chung ghi trong `configs/rays.json`. Các mốc này biểu diễn chính xác bằng số nhị phân nên bản thử yêu cầu khớp λ tuyệt đối.

```powershell
.\.venv\Scripts\python.exe r0.py compare --variant B2 --csv inputs/b2/checkpoints.csv
.\.venv\Scripts\python.exe r0.py compare --variant B3 --csv inputs/b3/checkpoints.csv
```

- `accepted,rejected,rhs` là tổng lũy kế từ 0 cho từng tia, không giảm. B2 có `rejected=0`. Đếm cả lần gọi RHS bị loại, tách riêng đánh giá chỉ phục vụ chẩn đoán. Bản thử kiểm tra tính hợp lệ cơ bản của bộ đếm. Cần trace bước để xác nhận chi phí thực.
- `reason` bằng `running` ở các dòng trước cuối và `end` tại mốc cuối mỗi tia. `object` để trống hoặc −1. Nhãn `budget`, sự kiện hoặc thiếu mốc không đủ điều kiện cho ba đoạn cơ sở. Không tự sửa nhãn.
- `checkpoints.csv` trong kết quả là nghiệm Python. `errors.csv` lưu sai số tại từng λ, `solvers.csv` ghi cực đại và bộ đếm cuối mỗi tia. Bộ đọc so từng bản với R0, chưa tính tăng tốc B2/B3.

| Đại lượng | Giới hạn áp dụng |
|---|---|
| Chênh XYZ giữa hai cấu hình R0 | $10^{-10}r_s$ |
| Giá trị tuyệt đối của N ban đầu và $E_0-1$ | $2\times10^{-5}$ mỗi đại lượng |
| Từng biến của hai nghiệm giải tích | $5\times10^{-5}$ |
| Sai số XYZ và sai số góc | $5\times10^{-4}r_s$ và $5\times10^{-4}$ rad |
| Trị tuyệt đối của N, ΔE, ΔLz, ΔL | $5\times10^{-4}$ mỗi đại lượng |
| Sự kiện, dự kiến ở phiên bản sau | Đúng loại, đúng vật thể và $|\Delta\lambda|\le5\times10^{-4}$ |

Bản thử kiểm tra thêm tám biến tại λ = 0 của cả ba tia với giới hạn $5\times10^{-5}$ để phát hiện nhập sai hướng. Ngưỡng này cho tia nghiêng là một lựa chọn bổ sung. Nếu thay đổi giao thức, cập nhật phiên bản rồi áp dụng lại cho cả hai phía của thí nghiệm.
