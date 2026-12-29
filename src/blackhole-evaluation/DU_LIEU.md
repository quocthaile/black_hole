# Data Protocol của blackhole-evaluation

Các mẫu trong `examples/` là hợp đồng của CLI. Chúng không phải định dạng xuất đã có trong các target của commit `f5fef575`. CSV dùng UTF-8, có thể có BOM, phân cách bằng dấu phẩy và số thập phân dùng dấu chấm. Giữ nguyên tên cột, không ghi đơn vị vào ô số. Giá trị thiếu để trống.

## 1. Dữ liệu B0/B1 mới

[Quy trình B1 §9](../../docs/benckmark/B1_performance_validation.md#9-quy-trình-powershell) tự tạo hồ sơ.
Từ gốc repo, `analyze.py` đọc raw `b1-v1` và tạo `src/blackhole-evaluation/inputs/<session>/<analysis>/<scene>/`.
Thư mục có `experiment.json`, `diagnostic.csv`, `original.csv`, thêm `frames.csv` khi có lượt timing.
Validation riêng bỏ khóa `frames` và để `runs=[]`. Mỗi cảnh cùng dùng bằng chứng 19 + 3 ca,
không suy rộng thành đã kiểm ảnh 360 khung. Lệnh đọc lại dùng biến của §9.

```powershell
python src/blackhole-evaluation/blackhole_evaluation.py benchmark --experiment "inputs/$id/$analysis/static/experiment.json"
if ($LASTEXITCODE) { throw 'blackhole-evaluation benchmark' }
```

### Mở rộng tương thích cho collector b1-v1

- Giữ tên cột và thứ tự của ba template CSV, kể cả `gpu_ms` rỗng. CLI kiểm thêm `csv_sha256`.
  `experiment.template.json` minh họa đường đọc cũ. [Mẫu mở rộng](examples/collector.template.json)
  mô tả các trường bổ sung cho lượt chính. Adapter điền giá trị thật từ plan và raw.
- `collector=b1-v1`, `session_id`, `validation_id`, `config_sha256`, `checkout_sha`, `raw_session`
  truy ngược về bằng chứng. `B0.commit` và `B1.commit` dùng SHA snapshot f5fef575 đầy đủ.
  Mỗi bên lưu `binaries.validation`, `binaries.timing`, target đo, mode, hash executable và SHA mã sinh.
  `config` của hai bản lấy tiền tố variant và định danh build tương ứng.
- `changes` là 360 cờ thay đổi khóa đọc từ replay. `runs` giữ đúng thứ tự plan sau khi loại nguyên cặp bị ngắt.
  Mỗi dòng metadata có session, scene, run, pair, round, direction, order (0/1), variant, role, mode,
  instrumentation, trace, exe_sha256, validation_id, config_sha256, floor_ns, grid_valid, frame_valid, reasons.
  Khi không phân giải được đồng hồ, floor_ns là null và không công bố tỷ số tương ứng.
- `vsync_status=VSYNC_UNVERIFIED` đi cùng `vsync=null`, khóa cả hai tỷ số.
  `gl_status=UBO_UNDERSIZED` khóa toàn khung. Hiệu lực cuối là giao của điều kiện phiên, hai lượt
  và sàn từng đồng hồ. Cần ít nhất 5 cặp mỗi phạm vi. `gpu_ms` luôn trống trong timing chính.
- Shader theo thứ tự quad.vert, quad.frag, grid.vert, grid.frag, geodesic.comp.
  Mỗi chuỗi GLSL thực nạp đổi CRLF sang LF, giữ nguyên các byte khác, không NUL cuối.
  Ghép độ dài uint32 little-endian rồi byte chuỗi cho từng stage, sau đó SHA-256 cả dãy.
  Manifest lưu thêm hash từng nguồn, file stage và chuỗi nạp gốc. Hash scene là toàn file B1V1,
  hash ca là record gồm cả frame. `grid_ns` giữ nguyên số nguyên. `frame_ns` chia 1.000.000
  bằng phần nguyên và sáu chữ số thập phân, khôi phục ns trước khi cộng.

### Manifest cũ khi thiếu phần mở rộng

Chỉ thử đường đọc cũ với `benchmark --test-only`. Đánh giá phiên thật yêu cầu `b1-v1`, archive runtime, gate và raw. CLI tái tạo các bảng từ cùng [adapter](../../benchmarks/b1/analyze.py) và kiểm tra từng hàng, kể cả khi hash trong `experiment.json` đã được tính lại.

- `protocol` bằng `R0-sketch-1`. Ghi `scene`, `os`, `cpu`, `gpu`, `driver`, `build`, quy tắc `replay`, `clock` và ranh giới `frame_scope`. Giữ `compute` bằng [200,150] và `vsync` bằng false. Lưu thêm FOV, cửa sổ, camera, Gravity, số vật thể, chế độ nguồn, trình biên dịch và cách đồng bộ trong log hoặc khóa bổ sung.
- `B0` và `B1` mỗi bên có `target` đúng tên executable, `commit` đủ 40 ký tự hex thường và `config` riêng cho đúng bản đo. Gắn mã này với cấu hình và bộ shader thực nạp. `grid_floor_ns` là mức sàn đo dương, xác định từ kiểm tra đồng hồ trên máy, dùng để loại phép chia không đáng tin. Bản thử dùng cùng manifest cho lượt validation và timing.
- `input_sha256` chỉ chuỗi đầu vào của cảnh timing. `shader_sha256` chỉ bộ shader chung. Nên băm nội dung shader theo thứ tự tên cố định, quy đổi CRLF thành LF trước khi tính băm chung, lưu riêng băm byte gốc của từng tệp. Dùng 64 ký tự hex thường. Bộ thu có trách nhiệm xác nhận hai phía nạp đúng tệp.
- `diagnostic`, `original` và `frames` trỏ tới tệp nằm trong cây thư mục chứa JSON. blackhole-evaluation kiểm tra sự nhất quán các mã và băm lại các tệp đã đọc. Các chuỗi khai báo không chứng minh xuất xứ của phép đo.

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

Mỗi chế độ khởi động lại bộ đếm. `b0_vertices` và `b1_vertices` đều bằng 676. `b0_indices` và `b1_indices` đều bằng 2.500. Mọi dòng yêu cầu `same_matrix=1`, `status=MATCH`, các cột đếm sai khác và `max_abs_dy_m` bằng 0. Ảnh không bắt buộc được phép bỏ trống, nếu cung cấp thì cũng phải trùng. Hai cột `vbo`, `ebo` theo tiền tố từng bản đếm số lần ghi trong ca. `viewProj_lookups_total` là số lũy kế. Bộ thu dùng tiền tố `b1_` cho các trường của B1.

B0 ghi VBO và EBO mỗi ca, đồng thời tăng bộ đếm tra uniform mỗi lần. B1 ghi EBO và tra vị trí uniform một lần đầu chế độ. Việc cập nhật giá trị ma trận mỗi khung vẫn diễn ra. Quy tắc đếm này chỉ áp dụng cho chuỗi phát lại quy định. `cpu-archive.csv` là bảng lịch sử riêng từ `UIT-KLTN/data/` tại mốc Mesa `2c2a34b`, không dùng thay CSV mới.

### Thời gian

Theo `frames.template.csv`, ghi trọn từng lượt theo thời gian thực hiện, hai lượt cùng `pair_id` ở cạnh nhau. Mỗi `run_id` duy nhất. Dùng ít nhất 5 cặp, xen kẽ B0→B1 và B1→B0. `variant`, `scene`, `config`, `input_sha256` và `shader_sha256` phải nhất quán với cấu hình. `mode=timing` và `trace=0`.

- Mỗi lượt gồm đúng 360 dòng `frame` từ 0 đến 359. Giữ 300 dòng cuối. `frame_ms` dương, `cpu_grid_ns` là thời gian gọi `generateGrid()` trên CPU. `gpu_ms` dùng cho phép đo GPU riêng và có thể bỏ trống. `grid_rebuilt` là 0 hoặc 1 theo quan sát thực. Ghi mẫu khung đầu để phân tích khởi tạo riêng.
- FPS bằng $1000/\overline{t_\mathrm{frame,ms}}$. P99 lấy phần tử thứ 297 trong 300 giá trị tăng dần. Mỗi cặp cho một tỷ số $\overline{t_{B0}}/\overline{t_{B1}}$ ở từng phạm vi. Báo trung vị và khoảng nhỏ nhất–lớn nhất. Tỷ số dưới 1 nghĩa là B1 chậm hơn.
- Sai cấu trúc, thiếu một phía hoặc sai thứ tự làm lần nhập không hợp lệ. Sai đầu ra hoặc bộ đếm chặn tỷ số. Riêng hồ sơ cũ, nếu một đồng hồ phụ thiếu mẫu hoặc trung bình lưới không vượt mức sàn, để trống tỷ số tương ứng cho toàn cảnh. Thiếu GPU vẫn giữ CPU. Không trừ chi phí đồng hồ vào từng mẫu.
- `runs.csv` ghi từng lượt, `ratios.csv` chỉ có khi có tỷ số hợp lệ, `comparisons.csv` tổng hợp theo chỉ số. Tệp xuất nằm trong thư mục kết quả mới, tách khỏi đầu vào.

## 2. Dữ liệu B2/B3

Dùng `checkpoints.template.csv`. Ghi theo thứ tự radial, circle, inclined, tổng cộng 83 dòng. Quy ước vị trí theo $r_s$, $T=ct/r_s$, $E_0=1$, góc radian và trục cực $+z$. Cột `dT,dr,dtheta,dphi` là đạo hàm theo λ. Dùng lưới λ chung ghi trong `configs/rays.json`. Các mốc này biểu diễn chính xác bằng số nhị phân nên bản thử yêu cầu khớp λ tuyệt đối.

```powershell
.\.venv\Scripts\python.exe blackhole_evaluation.py compare --test-only --variant B2 --csv inputs/b2/checkpoints.csv
.\.venv\Scripts\python.exe blackhole_evaluation.py compare --test-only --variant B3 --csv inputs/b3/checkpoints.csv
```

- `accepted,rejected,rhs` là tổng lũy kế từ 0 cho từng tia, không giảm. B2 có `rejected=0`. Đếm cả lần gọi RHS bị loại, tách riêng đánh giá chỉ phục vụ chẩn đoán. Bản thử kiểm tra tính hợp lệ cơ bản của bộ đếm. Cần trace bước để xác nhận chi phí thực.
- `reason` bằng `running` ở các dòng trước cuối và `end` tại mốc cuối mỗi tia. `object` để trống hoặc −1. Nhãn `budget`, sự kiện hoặc thiếu mốc không đủ điều kiện cho ba đoạn cơ sở. Không tự sửa nhãn.
- `checkpoints.csv` trong kết quả là nghiệm Python. `errors.csv` lưu sai số từng biến tại từng λ, `solvers.csv` ghi cực đại và bộ đếm cuối mỗi tia. Chưa có ngưỡng riêng cho T sau gốc của inclined. Kết quả thử CSV không được nhập vào `batch`.

| Đại lượng | Giới hạn áp dụng |
|---|---|
| Chênh XYZ giữa hai cấu hình DOP853 | $10^{-10}r_s$ |
| Giá trị tuyệt đối của N ban đầu và $E_0-1$ | $2\times10^{-5}$ mỗi đại lượng |
| Từng biến của hai nghiệm giải tích | $5\times10^{-5}$ |
| Sai số XYZ và sai số góc | $5\times10^{-4}r_s$ và $5\times10^{-4}$ rad |
| Trị tuyệt đối của N, ΔE, ΔLz, ΔL | $5\times10^{-4}$ mỗi đại lượng |
| Sự kiện, dự kiến ở phiên bản sau | Đúng loại, đúng vật thể và $|\Delta\lambda|\le5\times10^{-4}$ |

Bản thử kiểm tra thêm tám biến tại λ = 0 của cả ba tia với giới hạn $5\times10^{-5}$ để phát hiện nhập sai hướng. Ngưỡng này cho tia nghiêng là một lựa chọn bổ sung. Nếu thay đổi giao thức, cập nhật phiên bản rồi áp dụng lại cho cả hai phía của thí nghiệm.

<a id="initial"></a>

## 3. blackhole-evaluation.initial.v1 — B0 tại λ = 0

[Đặc tả dùng chung](configs/initial.json) là nguồn thứ tự cột, đơn vị, miền compute và ngưỡng.
[Generator](../../benchmarks/b1/initial_generate.py) sinh header và thứ tự ghi FP32, [adapter](../../benchmarks/b1/initial_capture.py) và CLI dùng [cùng bộ đọc](core/initial_protocol.py).
[Hướng dẫn thu](README.md#initial) tạo dữ liệu đầy đủ. Không nhập thủ công, không thay thế `b1-v1` hay `R0-sketch-1`.

| Tầng | Tệp và kiểm tra |
|---|---|
| `benchmarks/results/<session>/` | `index.json` khóa SHA-256 manifest; `build/` lưu EXE, DLL, mã, diff, shader, cache, project và cấu hình. Không chung lịch với B1 |
| `raw/B0_initial/` trong phiên | `initial.csv`, startup, stdout/stderr, hai nguồn compute đã nạp, hai ảnh RGBA8 200 × 150, `manifest.json`. Các ảnh là 4 byte R,G,B,A/pixel theo y rồi x, không phải trạng thái tia |
| `inputs/<session>/<analysis>/initial/` của công cụ | `initial.csv` sao nguyên byte và `experiment.json` chứa bản ghi raw, đường dẫn và hash manifest, ID phân tích, hash adapter, tên CSV cố định và checksum nội dung JSON chuẩn hóa |
| `results/<session>/<analysis>/initial/` | `manifest.json`, `dashboard.json`, `dashboard.html`, tự kiểm tra `reference.csv` và `checkpoints.csv`, `initial_errors.csv` từng tia, `initial_summary.csv` theo ca. Thư mục `derived/<analysis>/` của phiên giữ argv, mã thoát và hash báo cáo |

`source=gpu` chỉ cho lượt thu thật: manifest ghi UTC, session/run, variant B0, SHA checkout và snapshot,
đường dẫn thay đổi, máy/driver, build ID, hash binary, nguồn sinh, diff, shader ban đầu/thực nạp,
số byte và SHA-256 từng artifact, ảnh và kích thước UBO yêu cầu/cấp. `source=fixture` chỉ dùng cho test.
`origins` phân biệt SSBO, CPU, UBO và hook; kết quả FP64 là **dẫn xuất** và trường `_ref` là **tham chiếu**.
Hash kiểm tra thay đổi so với chứng cứ đã lưu, không phải chữ ký xác thực người tạo.

**CSV UTF-8**, dấu phẩy, dấu chấm thập phân. Ví dụ header [initial.template.csv](examples/initial.template.csv).
Mọi cột bắt buộc đúng thứ tự. Chỉ để trống pixel của tia chỉ định và lý do khi trạng thái OK.
Đầu vào không hữu hạn, thiếu cột, header sai, trùng/thiếu khóa hoặc sai thứ tự bị từ chối.
CSV ghi 9 chữ số có nghĩa cho FP32; đọc lại qua FP32 rồi nâng lên FP64. Giá trị CPU dùng 17 chữ số.

| Cột theo thứ tự | Kiểu và ý nghĩa |
|---|---|
| `case_id,ray_id,input,pixel_x,pixel_y` | Chuỗi ca, ID nguyên không âm trong nhóm, loại và tọa độ nguyên. 30.000 hàng `camera` trước, `ray_id=y*200+x`, x=0…199, y=0…149. Sau đó `directed` ID 0,1,2 ứng với radial, circle, inclined |
| `step,lambda` | Đều bằng 0 tại hook, λ chuẩn hóa; không đọc biến shader khai báo sau đó |
| `x,y,z,dx,dy,dz` | FP32: gốc (m) và hướng thực không thứ nguyên đưa vào hàm |
| `r,theta,phi,dr,dtheta,dphi,E,L` | FP32 của Ray: m, rad, rad, 1, rad/m, rad/m, 1, m. L là giá trị lịch sử |
| `dt_dL,SagA_rs,cpu_rs` | Đạo hàm thời gian trực tiếp và bán kính shader (FP32, 1 và m), bán kính CPU (FP64, m) |
| `status,reason` | `OK` và ô trống, hoặc `INVALID,NONFINITE` để chẩn đoán; không dùng lượt lỗi làm bằng chứng đạt |

Ví dụ khóa: `camera,201,camera,1,1,0,0` và `circle,1,directed,,,0,0`. Camera lưu các trường UBO đã giải mã
`position,right,up,forward,tanHalfFov,aspect`, FOV 60° theo B0, tâm pixel và dấu của trục đứng theo [thiết kế](THIET_KE.md#initial).
ID phiên/phân tích giới hạn ở chữ Latin, số, gạch dưới hoặc gạch ngang, 1–80 ký tự.

### Ngưỡng chẩn đoán v1

Các giá trị thực lấy từ `limits` trong [schema](configs/initial.json), không phải cam kết của đề cương.
Ngưỡng không thứ nguyên hoặc tính bằng radian với góc; so **≤** trừ biên loại miền.

- `fp32`: ngân sách làm tròn bảo thủ cỡ 168 epsilon FP32 cho chuỗi chuẩn hóa, chiếu và căn; so chuẩn Euclid chênh gốc theo $r_s$ và hướng. Với đối chứng lấy max chênh η, ε so dự báo, chênh Ṫ với $\sqrt S$ chia $\sqrt S$, và chênh với $E/f$ chia $\dot T_{null}$. Không phải bảo đảm mọi hàm lượng giác GPU đều chính xác tới mức này.
- `eta`: ngân sách vật lý tương đối một phần vạn của $S$, tách biệt với kiểm tra tái hiện và điều kiện thời gian dương. `state`: ngân sách tuyệt đối một phần vạn mỗi thành phần chuẩn hóa, chặt hơn ngưỡng bất biến dọc quỹ đạo vì chưa có tích lũy bước. Dùng max sai lệch vị trí cầu, tiếp tuyến, E, $L_z$, L sau đổi thang.
- `domain`: loại khi $f$ hoặc $\sin\theta$ không vượt biên; tránh khuếch đại do chia gần 0 (hệ số nghịch đảo cỡ $10^5$). Từ chối cực, $r\le1$, hướng hay tiếp tuyến 0 và năng lượng không dương; ghi lý do, không suy ra PASS. Xem [test biên](tests/test_initial.py).
- `_error` là chênh tuyệt đối trước đổi thang, `_scaled_error` sau chia E. Camera báo trung vị, P95 nội suy tuyến tính, max và pixel đầu tiên đạt max cho từng chỉ số. `null_pass` và `state_pass` là hai kết luận riêng; kiểm chứng vật lý yêu cầu cả hai và ánh xạ đạt.

<a id="euler"></a>

## 4. blackhole-evaluation.euler.v1 — Forward Euler B0

[Đặc tả](configs/euler.json) và [bộ đọc](core/euler_protocol.py) dùng cùng thứ tự cột. [Generator](../../benchmarks/b1/initial_generate.py) giữ nguyên `initRay`, `geodesicRHS` và `rk4Step` từ [shader B0, dòng 44–110](../baseline/geodesic.comp#L44-L110). Phần `main` của bản đo chỉ chạy ba tia [radial, circle, inclined](configs/rays.json), không xử lý giao với đĩa và vật thể. Camera và FOV không tham gia phép đo này.

| Tệp | Hợp đồng |
|---|---|
| `raw/B0_euler/euler.csv` | Mỗi tia gồm bước 0 ngay sau `initRay` rồi một dòng sau mỗi lần gọi `rk4Step(ray, D_LAMBDA)`. Không gộp các bước. |
| `raw/B0_euler/manifest.json` | `source=gpu`, `variant=B0`, `scene=directed`, `events=false`, ID phiên, lượt, lần thu, SHA, cấu hình, máy, driver, binary, shader, tệp gốc và hash. |
| `inputs/<session>/<analysis>/euler/` | `experiment.json` ghép raw manifest đã băm với bản sao nguyên byte `euler.csv`. |
| `results/<session>/<analysis>/euler/` | `euler_errors.csv` có 33 + 33 + 17 dòng, `euler_summary.csv` có ba dòng. `checkpoints.csv` và `reference.csv` thuộc R0. |

Các cột đầu là `case_id,ray_id,step,lambda_raw`. Tiếp theo là 16 trường `fp32` theo đặc tả và cuối cùng là `cpu_rs,reason`. Vị trí `x,y,z` cập nhật theo bước. `dx,dy,dz` là hướng đầu vào. `E,L` là hai trường gốc của `Ray`. `h` và `SagA_rs` lấy trực tiếp từ shader. CPU tính `lambda_raw = step * h` bằng FP64 để tránh tích lũy làm tròn khi cộng λ. Trần 60.000 bước mỗi tia. Dòng đầu tiên phủ mốc cuối phải ghi `end`, trước đó luôn là `running`. Thiếu bước, trùng, đảo thứ tự, lệch λ, sai miền hoặc hết ngân sách trước mốc cuối đều làm phiên không hợp lệ.

[Collector](../../benchmarks/b1/euler/capture.hpp) dùng một work group 16 × 16 với ba invocation hữu ích. Mỗi invocation có 60.001 bản ghi riêng, mỗi bản ghi gồm năm `vec4` trong SSBO `std430`. Tổng dung lượng là 14.400.240 byte. Vector cuối giữ ID + 1, chỉ số bước, cờ kết thúc và một trường dự phòng. [Mã đọc chung](../../benchmarks/b1/initial/probe.hpp) kiểm tra kích thước và binding, gọi `glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT)` trước `glGetBufferSubData`. Xem [Khronos, glMemoryBarrier, mục GL_BUFFER_UPDATE_BARRIER_BIT](https://wikis.khronos.org/opengl/GLAPI/glMemoryBarrier).

### Đổi thang và hai nghiệm đối chiếu

Đặt $R$ là bán kính tính bằng mét, $r_s$ là `SagA_rs` của shader, $E_0$ là `E` đo tại bước 0 của từng tia. [Bộ phân tích](core/euler.py) dùng

$$
\lambda=E_0\lambda_{raw}/r_s,\qquad
r=R/r_s,\quad
\dot r=\mathrm{dr}_{raw}/E_0,\quad
(\dot\theta,\dot\phi)=\frac{r_s}{E_0}(\mathrm{dtheta}_{raw},\mathrm{dphi}_{raw}).
$$

Nội suy tuyến tính sáu biến giữa hai bước bao mốc λ, lưu `step_lo,step_hi,weight`. Giữ φ liên tục khi nội suy và quy chênh lệch góc về $[-\pi,\pi]$ khi so sánh. Dựng lại XYZ từ tọa độ cầu. Với $f=1-1/r$ và $A=\dot\theta^2+\sin^2\theta\,\dot\phi^2$, dựng $\dot T=E/(E_0 f)$ và tính lại $L_z=r^2\sin^2\theta\,\dot\phi$, $L=r^2\sqrt A$. Vì E là tham số cố định nên $f\dot T$ chỉ kiểm nhất quán đại số. B0 không lưu T tích lũy. Báo cáo Euler chỉ so bảy biến khả dụng.

- **Tích phân**. `historical_rhs` dùng trạng thái bước 0 thực của GPU, chuẩn hóa $E/E_0=1$ và giữ $\ddot r=-f\dot T^2/(2r^2)+\dot r^2/(2r^2 f)+rA$. Hai cấu hình `tight` và `control` của [protocol.json](configs/protocol.json) phải khớp XYZ trong `control_xyz`. Dùng [SciPy solve_ivp, mục method DOP853 và t_eval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html). Các trường `integration_*` bao gồm ảnh hưởng của Forward Euler, FP32 và nội suy. Chưa đặt ngưỡng riêng hoặc suy bậc hội tụ từ một h.
- **Toàn mô hình**. `model_*` so cùng λ với [R0 độc lập](core/reference.py), khởi tạo bằng hướng của quan sát viên tĩnh. Sai lệch này bao gồm cả khởi tạo, phương trình và tích phân. `physics_pass` dùng các ngưỡng ở §2 cho XYZ, góc, bất biến và bảy biến khả dụng tại gốc. Chỉ radial và circle có nghiệm giải tích dọc đoạn. Không cộng hoặc trừ hai chuẩn sai số để suy ra riêng sai số phương trình.

## 5. Kiểm nguồn và phạm vi báo cáo

[Quy trình Windows](README.md#batch) khóa danh sách `sessions` của từng `batch_id`. Mỗi phần tử ghi `command,variant,session_id,analysis_id,checkout_sha,index_sha256`. [Bộ kiểm](core/provenance.py) ghép index với manifest, archive, hash từng tệp và CSV thực đọc. Cả hai probe ghi `capture_id` và cấu hình thực vào `startup.txt`. Chỉ nhận Release. Phiên cũ thiếu bằng chứng cần thu mới. SHA checkout khác vai trò với [snapshot_sha](../../benchmarks/b1/protocol.json) và [nguồn gốc B0](../../README.md#versions). Xem `dirty_paths` và các tệp mã đã lưu khi checkout có thay đổi.

Không nhập hai ID phân tích của cùng phiên, cùng `capture_id`, cùng index hoặc một bản sao có cùng lượt, thời điểm và dấu vết raw. Các giá trị đo trùng nhau ở hai lần thu độc lập vẫn có thể hợp lệ. Hash phát hiện sai khác so với hồ sơ đã khóa. Người tổng hợp cần bảo quản bản chọn đợt và raw gốc.

- **CHƯA ĐO** khi thiếu phiên tương ứng hoặc chưa thu timing. Để trống số đo.
- **KHÔNG HỢP LỆ** khi thiếu bằng chứng bắt buộc, sai nguồn, sai cấu hình hoặc tham chiếu không qua kiểm tra. Không xuất bảng tổng hợp đợt.
- **KHÔNG ĐẠT** khi dữ liệu hợp lệ vượt ngưỡng. Giữ số đo và số mẫu.
- **ĐẠT** chỉ áp dụng cho phạm vi phép kiểm. Dấu gạch ngang trên sai lệch tích phân cho biết chưa có ngưỡng riêng.
