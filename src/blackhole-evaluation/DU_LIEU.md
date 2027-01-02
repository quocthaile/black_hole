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

Chỉ thử đường đọc cũ với `benchmark --test-only`. Đánh giá phiên thật yêu cầu `b1-v1`, archive runtime, gate và raw. CLI tái tạo các bảng từ cùng [adapter](../../benchmarks/b0_b1/analyze.py) và kiểm tra từng hàng, kể cả khi hash trong `experiment.json` đã được tính lại.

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

Dùng [hồ sơ B2](#b2) cho snapshot và [hồ sơ A–F](#af) cho EXE phát triển. CSV rời B2 hoặc B3 chỉ thử bộ đọc với `--test-only`. Ghi theo thứ tự radial, circle, inclined, tổng cộng 83 dòng. Quy ước vị trí theo $r_s$, $T=ct/r_s$, $E_0=1$, góc radian và trục cực $+z$. Cột `dT,dr,dtheta,dphi` là đạo hàm theo λ. Dùng lưới λ chung ghi trong `configs/rays.json`. Các mốc này biểu diễn chính xác bằng số nhị phân nên yêu cầu khớp λ tuyệt đối.

```powershell
.\.venv\Scripts\python.exe blackhole_evaluation.py compare --test-only --variant B2 --csv inputs/b2/checkpoints.csv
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
| Sự kiện, chỉ trong hồ sơ trace `b2` hoặc `af` | Đúng loại, đúng vật thể và $\lvert\Delta\lambda\rvert\le5\times10^{-4}$ nếu có giao |

Bản thử kiểm tra thêm tám biến tại λ = 0 của cả ba tia với giới hạn $5\times10^{-5}$ để phát hiện nhập sai hướng. Ngưỡng này cho tia nghiêng là một lựa chọn bổ sung. Nếu thay đổi giao thức, cập nhật phiên bản rồi áp dụng lại cho cả hai phía của thí nghiệm.

<a id="b2"></a>

### blackhole-evaluation.b2.v1 · Cấu hình A

[Hướng dẫn thu](README.md#b2) dùng [b2.json](configs/b2.json), [rays.json](configs/rays.json) và [protocol.json](configs/protocol.json). Cả `adaptiveEnabled`, `earlyTerminationEnabled`, `lodEnabled` đều tắt. Các phép kiểm tương ứng [H-01, H-03 phần phát hiện sự kiện và H-05](../../docs/architecture/AGENT_REQUIREMENTS.md#6-pipeline-black-hole). Chưa so tốc độ, ảnh bật/tắt dừng sớm hay LOD.

```mermaid
flowchart LR
    A["cases.txt · 2 × (3 + 5) tia"] --> B["BlackHole3D_fixed_step_dp5 --trace"]
    B --> C["History · SSBO"]
    C --> D["steps.csv và manifest.json"]
    D --> E["Kiểm nguồn và từng bước"]
    E --> F["83 mốc mỗi mức h"]
    F --> G["compare với R0"]
    E --> H["5 ca giao mỗi mức h"]
    H --> I["Đáp án độc lập"]
    G --> J{"Cả hai mức đạt?"}
    I --> J
    J -->|Có| K["b2_lock.json"]
```

**Lượt thu.** Chỉ dùng `BlackHole3D_fixed_step_dp5`; mã và ba shader trong archive ở `build/source/src/fixed_step_dp5/`. `BlackHole3D` là bản phát triển, không thay thế khi thiếu EXE B2. [Adapter](../../benchmarks/b2/capture.py) sao lưu bản MSVC Release, DLL, nguồn C++, shader và cấu hình trong `benchmarks/results/<session>/build/`. EXE chạy từ bản sao với working directory riêng. `raw/B2/` giữ `cases.txt`, `startup.txt`, `loaded.comp`, log, `steps.csv` và `manifest.json`. Kiểm SHA-256 của C++ nhúng trong EXE, shader đã stage so với nguồn và chuỗi GLSL thực nạp sau chuẩn hóa CRLF sang LF. `index.json` khóa manifest, gồm máy, driver, checkout, trạng thái worktree, cấu hình và hash. [provenance.b2_trace](core/provenance.py) kiểm lại cả bản sao trong `inputs/<session>/<analysis>/b2/`. Các tia chỉ định đã chuẩn hóa, không dùng FOV hay camera tương tác.

**Định danh.** `b2_origin_sha` là mốc trước khi tách, `b2_snapshot_sha256` kiểm manifest bốn tệp, `checkout_sha` là HEAD thực. Trong manifest trace, `frame_id` khớp `build_id` của startup C++ và được [tính lại từ các đầu vào CMake](../../benchmarks/b2/build.py); trường `build_id` của **manifest trace** khóa cả danh mục tệp lưu trữ. Với đo tay, `build_id` của plan và manifest chính là ID nhúng trong EXE. Không so hai loại hash khác nhau để kết luận hai lần thu dùng cùng bản dựng.

**Dòng dữ liệu.** Mỗi dòng `cases.txt` chứa tên ca, h, λ cuối, gốc xyz, hướng xyz, hai bán kính đĩa, M và M bộ (x,y,z,radius). Hai số 0 tắt đĩa. [Engine::trace](../fixed_step_dp5/black_hole.cpp#L932) dispatch một work group mỗi ca. Một invocation ghi bước 0 và từng bước tiếp theo. [read_steps](core/b2.py#L39) kiểm thứ tự ca, λ, tính hữu hạn, trạng thái, bộ đếm và giao đầu.

| Cột `steps.csv` | Nghĩa |
|---|---|
| `case,h,target,lambda` | Ca, bước, λ đích và λ tại điểm cuối bước. h và λ đọc từ GPU |
| `T,r,theta,phi,dT,dr,dtheta,dphi` | Trạng thái FP32 tại λ, kể cả khi đoạn vừa đi qua một giao điểm |
| `accepted,rejected,rhs,sphere_tests` | Lũy kế số bước nhận, bước loại, lần gọi RHS và số lần xét cầu kể cả phép loại nhanh. Bước B2 hoàn chỉnh có 6 RHS, không có bước loại |
| `reason,stage` | Trạng thái hành trình và stage lỗi. Chỉ ghi `end` khi đạt đích. `budget` hay lỗi số không đủ dữ liệu để chấm |
| `event,object,event_lambda,red,green,blue,alpha` | Giao đầu, ID cầu từ 0, λ giao và màu. Chưa giao dùng `running,-1,-1` và màu 0. Các trường này cố định sau giao đầu |

**Chọn h.** Hai bước $1/32$ và $1/64$ biểu diễn chính xác trong FP32 và chia hết khoảng cách mốc của cả ba tia. [evaluate](core/b2.py#L143) lấy trực tiếp các bước tương ứng, xuất `checkpoints_h.csv` và `checkpoints_half.csv`, mỗi tệp 83 dòng. `checkpoints.csv` luôn thuộc R0. `errors.csv` ghi 166 dòng gồm sai số từng biến, `solvers.csv` ghi sáu nhóm, `convergence.csv` đối chiếu sai số và RHS. Chỉ khóa $h=1/32$ khi **cả hai mức** đạt mọi phép kiểm. Mức này dùng nửa số bước trên ba đoạn cùng độ dài. `b2_lock.json` gắn lựa chọn với capture, build và index. Hai mức FP32 không đủ để kết luận bậc hội tụ thực nghiệm bằng 5. Thay đổi h hoặc cấu hình cần một phiên mới.

**Giao đầu.** [initialEvent](../fixed_step_dp5/geodesic.comp#L420) kiểm biên hướng vào/ra và chứa trong cầu ngay tại gốc. [firstEvent](../fixed_step_dp5/geodesic.comp#L396) chọn λ nhỏ nhất trên đoạn đã nhận. Khi bằng nhau, ưu tiên biên bán kính, đĩa rồi thứ tự cầu. Đĩa mỏng chỉ tính giao trên $(0,1]$ theo phần bước, bỏ điểm xuất phát và tia đồng phẳng. Nội suy Hermite bậc ba dùng tọa độ và tiếp tuyến hai đầu bước. `march` giữ giao đầu khi tiếp tục tích phân. Biên an toàn là $r\le1.0625$ hướng vào hoặc $r\ge40$ hướng ra, khác chân trời $r=1$. Renderer có trần 8.192 bước. Lượt chỉ định còn giới hạn theo λ đích.

| Ca | [Đáp án độc lập](core/b2.py#L99) |
|---|---|
| `capture`, `escape` | Nghiệm radial $r=5-\lambda$ hoặc $r=39+\lambda$ cho λ lần lượt bằng 3,9375 và 1 |
| `sphere_hit` | Trên $x=5+\lambda$, nghiệm vào cầu gần nhất là λ = 0,505, ID 1. Cả hai cầu nằm trong cùng một bước ở h = 1/32 |
| `sphere_miss` | Khoảng cách vuông góc 0,004 lớn hơn bán kính 0,003. Kết thúc đoạn không giao, để trống λ giao |
| `disk` | Tìm nghiệm $y(\lambda)=0$ bằng `brentq` trên quỹ đạo Cartesian DOP853 FP64 và kiểm bán kính tại nghiệm. Hai cấu hình R0 phải khớp λ trong 1% ngưỡng `event_lambda`, quy tắc kiểm chuẩn riêng của B2 |

`events.csv` lưu riêng λ giao đầu và λ dừng, số bước, chi phí RHS và số lần xét cầu. Chỉ tính sai số λ khi loại giao và ID đều khớp. Trượt ngưỡng vẫn giữ số đo và không sinh tệp khóa. Kiểm thử bổ sung về giao tại gốc, ID 15, M vượt 16, hai giao trùng nhau và lỗi stage nằm trong [test_b2.py](tests/test_b2.py).

<a id="af"></a>

### blackhole-evaluation.af.v1 · Trace và ảnh của bản phát triển

[Các lệnh thu và phân tích](README.md#af) dùng chung [bảng cấu hình](configs/development.json).
`variant=development`, `target=BlackHole3D`, `executable=BlackHole3D.exe`, `run_id=AF`.
`solver` là `B2` hoặc `B3`, độc lập với tên target. `config` là nhãn A–F;
`flags` là **chuỗi** ba bit theo thứ tự `adaptiveEnabled,earlyTerminationEnabled,lodEnabled`.
A/B/C/D/E/F lần lượt là `000/100/010/110/011/111`. Không có `001` hay `101`.
Mỗi phiên có đúng một chế độ `trace` hoặc `images` và một cấu hình.
Không dùng dữ liệu chẩn đoán này làm thời gian render hay thay cho phiên F8/F9.

**Danh tính và truy vết.** [Adapter](../../benchmarks/development/capture.py) tạo
`benchmarks/results/<session>/` mới, kiểm [bản dựng](../../benchmarks/development/build.py)
MSVC Release x64, đối chiếu project, SHA-256 host, dấu nhúng EXE, shader stage,
header và các tệp cấu hình. `build_id` là ID nhúng của **target phát triển**;
`runtime_hash` và `build_files` ràng buộc byte thực trong `build/runtime/` và
archive, gồm các DLL. Không nhầm với `build_id` của manifest trace B2.

| Đường dẫn trong phiên | Phép kiểm |
|---|---|
| `raw/AF/manifest.json` và `index.json` | Hash manifest, `source=gpu`, `status=OK`, ID phiên và lần thu, SHA checkout, `dirty_paths`, máy, GPU, driver, mode, cấu hình, danh mục và hash tệp. Chỉ mục chẩn đoán này không thay vé và chữ ký của đo tay. |
| `raw/AF/startup.txt` | `capture_id`, EXE Release, build, hash host, GL vendor/renderer/version, cờ, h, giới hạn, tolerance và tham số điều khiển. Camera/Disk/Objects theo std140: 144/16/528 byte; bước History 96 byte. Trace kiểm thêm mã cờ GPU trả về trước khi ghi CSV. |
| `raw/AF/loaded.comp` | Khớp chuỗi GLSL thực nạp sau chuẩn hóa CRLF → LF. Chỉ chế độ ảnh chèn `#define FRAME_IMAGE` ngay sau `#version`. |
| `raw/AF/cases.txt`, `steps.csv`, `attempts.csv` | Chỉ trace. Đối chiếu đầu vào chuẩn, thứ tự ca, trạng thái, bước thử, giao và bộ đếm như bên dưới. |
| `raw/AF/frames.csv`, `<frame>.rgba`, `<frame>.map` | Chỉ ảnh. Dùng kích thước thật của từng khung, không đọc vùng đệm workgroup hoặc phần SSBO dư. |

`af-analyze` khóa bản sao đã kiểm trong `inputs/<session>/<analysis>/af/` cùng
`experiment.json`; [bộ đọc](core/development/evaluate.py) đối chiếu lại raw, index, archive, hash adapter
và mọi tệp bản sao. `--against` lưu cả ID, hash manifest và index phía đối chứng;
kiểm trùng máy, GPU, driver, build, mode và tolerance, không tự chọn phiên gần nhất.
Kết quả ở `results/<session>/<analysis>/af/`: `manifest.json`, `dashboard.json`,
`dashboard.html`, `batch_entry.json` và các tệp theo chế độ. Nhật ký CLI ở
`benchmarks/results/<session>/derived/<analysis>/`. Một lần thu chỉ chọn một ID phân tích
trong batch. Không nhập FIXTURE hoặc tự sửa metadata để đổi target.

#### Trace · cùng mốc λ, khác số lần thử

Như B2, `cases.txt` dùng ba tia và năm ca giao đã định nghĩa ở trên. A/C/E có hai
mức cố định h và h/2. B/D/F có một mức `adaptive` mỗi phiên, bước đầu 1/32.
`dp54-v1` dùng `atol,rtol` vô hướng. Mặc định là `1e-6,1e-5`; `loose` nhân 10,
`tight` nhân 0,1. Không thay DOP853 FP64 khi đổi tolerance GPU.
`h_min=1/65536`, `h_max=0.25`, `safety=0.9`, `minFactor=0.2`,
`maxFactor=4`, tối đa 8.192 bước nhận và 16.384 lần thử.

* `steps.csv` cùng header với B2, nhưng sau hàng 0 có **một hàng mỗi lần thử**.
  `h` là bước vừa thử, `lambda` và tám biến là trạng thái đã nhận. `reason` chỉ
  lý do dừng tích phân; `event,object,event_lambda,red,green,blue,alpha` lưu giao
  đầu không đổi. C/D/E/F dừng tại đầu mút bước phát hiện đĩa hoặc cầu, kể cả
  trường hợp đã giao tại gốc. A/B tiếp tục tới biên hoặc đích.
* `attempts.csv` có header `case,attempt,h,error,accepted,rhs,reason`, không có
  hàng 0. Số thứ tự bắt đầu từ 1 mỗi ca và mức. `accepted` ở **đây** bằng 0/1,
  `rhs` là số lần gọi thật trong lần thử này. `error` trống khi không tính được
  hoặc khi dùng B2. Lần nhận có `reason=running`, kể cả bước cuối.
* [Bộ đọc](core/development/trace.py) kiểm chéo hai CSV. B2 có 6 RHS/bước nhận và không
  loại bước. B3 không tái dùng stage: bước nhận có 7 RHS, sai số RMS ≤ 1;
  `error_too_large` có 7 RHS và sai số > 1. Lỗi stage có thể dùng ít RHS hơn.
  Bước loại tăng `rejected`, cộng RHS thực, không đổi λ, trạng thái, giao,
  màu hay `sphere_tests`. Quy tắc bước kế: chặn `safety × e^(-1/5)` trong
  [0,2; 4], lấy 4 nếu e = 0, lấy 0,2 nếu lỗi stage/hình học, không tăng ngay
  sau khi thử lại; chặn tiếp trong khoảng h. Cho phép sai khác tương đối
  `2e-5` khi đối chiếu công thức FP64 với `pow` của GPU, không nới ngưỡng e hay λ.
* B3 cắt bước tại mốc kế tiếp hoặc đích. Phần dư dương nhỏ hơn `h_min` cũng
  phải qua kiểm sai số, không ép nhận. [Bộ so](core/compare.py) chỉ đọc các
  đầu mút đã nhận, không nội suy checkpoint, không dùng lần loại làm mốc thứ hai.
  `checkpoints_h.csv`, `checkpoints_half.csv` hoặc `checkpoints_adaptive.csv`
  có đúng 83 dòng theo header:

```csv
case,lambda,T,r,theta,phi,dT,dr,dtheta,dphi,accepted,rejected,rhs,reason,object
```

`checkpoints.csv` luôn là R0. Xem `reference.csv` trước `errors.csv`, `solvers.csv`,
`events.csv` và `convergence.csv`. Lưới bắt buộc làm thay đổi bước B3: không suy
workload ảnh từ trace. So trace A/C hay B/D bằng `--against` chỉ yêu cầu cùng giao
đầu, ID, λ giao và RGBA; `steps_delta,rhs_delta` bằng thử trừ đối chứng.

Riêng A có thể ghim `--snapshot-session` vào một phiên B2 vừa kiểm. Bản B2 cục bộ
phải khớp runtime đã lưu. Hồi quy đối chiếu từng trường của mọi bước hai mức,
thêm `development.ppm` và `snapshot.ppm` (RGB8 từ back buffer, gốc trên trái).
`regression.csv` lưu số khác và vị trí đầu tiên; nếu có khác, `differences.csv`
liệt kê từng trường, `difference.ppm` lưu độ lệch tuyệt đối RGB. Không tạo
`b2_lock.json` trong luồng phát triển.

#### Ảnh · dừng sớm và chuyển mức

`frames.csv` dùng `frame,azimuth,elevation,radius,width,height`; hai góc tính bằng
radian, bán kính camera bằng mét. Quỹ đạo lập trình [path_pose](core/development/config.py)
dùng cùng khung 0–359 cho mọi cấu hình: chuyển động ở 90–149 và 210–269, còn lại
đứng yên. Lưu 0, 89, 90, 120, 149, 150, 209, 210, 240, 269, 270, 359. Xác định
chuyển mức theo khung liền trước, không theo ảnh lưu gần nhất. E/F giảm xuống
100 × 75 (7.500 tia) khi di chuyển, phục hồi ngay mức 200 × 150 (30.000 tia).
A–D luôn 200 × 150. FOV 60°, Gravity tắt, hai cầu, lưới hiển thị 800 × 600.

* Thứ tự bộ nhớ OpenGL từ trái qua phải, từ dưới lên. Mỗi pixel có 4 byte
  RGBA8 trong `.rgba` và 4 số nguyên int32 little-endian trong `.map`:
  `event,object,accepted,rhs`. Nhãn 1/2/3/4 là capture/disk/object/escape,
  0 là không có giao; ID cầu 0 hoặc 1, ngoài cầu là −1.
* [Bộ đọc ảnh](core/development/images.py) xuất `images.csv`. Cặp A/C và B/D kiểm bằng
  nhau từng byte RGBA, nhãn và ID ở cùng khung. `rgba_pixels,max_delta,first_x,first_y`
  tính trên lưới compute khi cùng kích thước; `fewer_steps` đếm tia thực hiện ít
  bước hơn, delta bằng thử trừ đối chứng. Không ghép hai lưới khác kích thước theo chỉ số tia.
* C/E và D/F đo `mae_rgb` trên lưới hiển thị, thang [0,255], lấy mẫu tại tâm pixel,
  lọc song tuyến tính và chặn biên như GL_LINEAR/GL_CLAMP_TO_EDGE. Nhãn và ID
  dùng nearest-neighbor; `event_fraction,id_fraction` là tỷ lệ lệch trên 480.000
  pixel, `first_label_x,first_label_y` theo lưới hiển thị. Phân loại `static`,
  `motion_start`, `moving`, `recovery`. Đứng yên và phục hồi phải khớp tuyệt đối.
  Khi giảm mức, để trống `passed` về chất lượng vì chưa có ngưỡng; ảnh không đối
  chứng cũng không được coi là sai số 0. Không suy tốc độ từ số tia.

<a id="initial"></a>

## 3. blackhole-evaluation.initial.v1 — B0 tại λ = 0

[Đặc tả dùng chung](configs/initial.json) là nguồn thứ tự cột, đơn vị, miền compute và ngưỡng.
[Generator](../../benchmarks/b0/generate.py) sinh header và thứ tự ghi FP32, [adapter](../../benchmarks/b0/capture.py) và CLI dùng [cùng bộ đọc](core/initial_protocol.py).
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

[Đặc tả](configs/euler.json) và [bộ đọc](core/euler_protocol.py) dùng cùng thứ tự cột. [Generator](../../benchmarks/b0/generate.py) giữ nguyên `initRay`, `geodesicRHS` và `rk4Step` từ [shader B0, dòng 44–110](../baseline/geodesic.comp#L44-L110). Phần `main` của bản đo chỉ chạy ba tia [radial, circle, inclined](configs/rays.json), không xử lý giao với đĩa và vật thể. Camera và FOV không tham gia phép đo này.

| Tệp | Hợp đồng |
|---|---|
| `raw/B0_euler/euler.csv` | Mỗi tia gồm bước 0 ngay sau `initRay` rồi một dòng sau mỗi lần gọi `rk4Step(ray, D_LAMBDA)`. Không gộp các bước. |
| `raw/B0_euler/manifest.json` | `source=gpu`, `variant=B0`, `scene=directed`, `events=false`, ID phiên, lượt, lần thu, SHA, cấu hình, máy, driver, binary, shader, tệp gốc và hash. |
| `inputs/<session>/<analysis>/euler/` | `experiment.json` ghép raw manifest đã băm với bản sao nguyên byte `euler.csv`. |
| `results/<session>/<analysis>/euler/` | `euler_errors.csv` có 33 + 33 + 17 dòng, `euler_summary.csv` có ba dòng. `checkpoints.csv` và `reference.csv` thuộc R0. |

Các cột đầu là `case_id,ray_id,step,lambda_raw`. Tiếp theo là 16 trường `fp32` theo đặc tả và cuối cùng là `cpu_rs,reason`. Vị trí `x,y,z` cập nhật theo bước. `dx,dy,dz` là hướng đầu vào. `E,L` là hai trường gốc của `Ray`. `h` và `SagA_rs` lấy trực tiếp từ shader. CPU tính `lambda_raw = step * h` bằng FP64 để tránh tích lũy làm tròn khi cộng λ. Trần 60.000 bước mỗi tia. Dòng đầu tiên phủ mốc cuối phải ghi `end`, trước đó luôn là `running`. Thiếu bước, trùng, đảo thứ tự, lệch λ, sai miền hoặc hết ngân sách trước mốc cuối đều làm phiên không hợp lệ.

[Collector](../../benchmarks/b0/euler/capture.hpp) dùng một work group 16 × 16 với ba invocation hữu ích. Mỗi invocation có 60.001 bản ghi riêng, mỗi bản ghi gồm năm `vec4` trong SSBO `std430`. Tổng dung lượng là 14.400.240 byte. Vector cuối giữ ID + 1, chỉ số bước, cờ kết thúc và một trường dự phòng. [Mã đọc chung](../../benchmarks/b0/initial/probe.hpp) kiểm tra kích thước và binding, gọi `glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT)` trước `glGetBufferSubData`. Xem [Khronos, glMemoryBarrier, mục GL_BUFFER_UPDATE_BARRIER_BIT](https://wikis.khronos.org/opengl/GLAPI/glMemoryBarrier).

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

[Quy trình Windows](README.md#batch) khóa danh sách `sessions` của từng `batch_id`. Mỗi phần tử ghi `command,variant,session_id,analysis_id,checkout_sha,index_sha256`. [Bộ kiểm](core/provenance.py) ghép index với manifest, archive, hash từng tệp và CSV thực đọc. Cả hai probe ghi `capture_id` và cấu hình thực vào `startup.txt`. Chỉ nhận Release. Phiên cũ thiếu bằng chứng cần thu mới. SHA checkout khác vai trò với [snapshot_sha](../../benchmarks/b0_b1/protocol.json) và [nguồn gốc B0](../../README.md#versions). Xem `dirty_paths` và các tệp mã đã lưu khi checkout có thay đổi.

Không nhập hai ID phân tích của cùng phiên, cùng `capture_id`, cùng index hoặc một bản sao có cùng lượt, thời điểm và dấu vết raw. Các giá trị đo trùng nhau ở hai lần thu độc lập vẫn có thể hợp lệ. Hash phát hiện sai khác so với hồ sơ đã khóa. Người tổng hợp cần bảo quản bản chọn đợt và raw gốc.

- **CHƯA ĐO** khi thiếu phiên tương ứng hoặc chưa thu timing. Để trống số đo.
- **KHÔNG HỢP LỆ** khi thiếu bằng chứng bắt buộc, sai nguồn, sai cấu hình hoặc tham chiếu không qua kiểm tra. Không xuất bảng tổng hợp đợt.
- **KHÔNG ĐẠT** khi dữ liệu hợp lệ vượt ngưỡng. Giữ số đo và số mẫu.
- **ĐẠT** chỉ áp dụng cho phạm vi phép kiểm. Dấu gạch ngang trên sai lệch tích phân cho biết chưa có ngưỡng riêng.


<a id="frame"></a>

## 6. manual-frame-v2 · B2/A, một chế độ mỗi phiên

[Hướng dẫn Windows](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) · [adapter](../../benchmarks/common/frame/capture.py) · [kiểm chữ ký](../../benchmarks/common/frame/seal.py) · [bộ đọc](core/frame.py).

| Đường dẫn trong `benchmarks/results/<session>/` | Điều kiện cần xác minh |
|---|---|
| `plan.json`, `build/` | `variant=B2`, `target=BlackHole3D_fixed_step_dp5`, máy, driver, SHA, `runtime`, `runtime_hash`, cấu hình A, ID lần thu, build và hash các tệp. Kiểm dự án `BlackHole3D_fixed_step_dp5.vcxproj`, host `source/src/fixed_step_dp5/black_hole.cpp`, ba shader cùng thư mục và EXE Release x64. |
| `ready.key`, `../.frame-locks/<session>` | Khóa riêng chỉ dùng một lần; giữ nguyên ticket trong thư mục khóa ngay cả khi thu xong. Không tạo lại, sao chép hay đưa khóa vào Git. |
| `raw/frame/manifest.json`, `index.json`, `index.sig` | Bằng chứng `source=renderer`, `capture_mode=manual`. Chữ ký của chỉ mục gắn SHA-256 plan với SHA-256 manifest. Đối chiếu danh mục tệp, hash và trạng thái OK trước khi đọc số. |
| `raw/frame/startup.txt`, `loaded/`, `opened.txt` | Kiểm `image=manual-frame-v2/<target>/Release/<build_id>`, target, scope, hash host, GL, UBO, cờ solver và shader thật nạp. Workload thêm `FRAME_WORKLOAD` vào compute; hai shader quad lấy từ host. Dấu mở không thay thế chỉ mục đã ký. |
| `raw/frame/events.csv`, `clock.csv` | Sự kiện theo UTC mili giây: READY, F8, READY_TO_SAVE, F9, END. Hiệu chuẩn trước và sau để xác định sàn đồng hồ CPU; không trừ sàn khỏi mẫu. |
| `raw/frame/frames.csv` | Đúng thứ tự 0–359, warmup 0–59; không thiếu, không trùng. Kiểm kích thước, Gravity, camera và sự kiện cửa sổ. Chỉ chấm 60–359. |
| `raw/frame/queries.csv` | Chỉ profile. Ba dòng theo thứ tự grid, compute, quad cho mỗi khung phát, kể cả khi thiếu kết quả. |

**Hợp đồng GPU chung với profile B0/B1.** `gpu_scope=gl_command_v1` trong bằng chứng khởi động, metadata và báo cáo; manual ngoài profile dùng `none`. Kiểm theo [bộ đọc](../../benchmarks/common/evidence.py), không đoán từ tên thư mục. Header:
`frame,stage,start_ns,stop_ns,elapsed_ns,available,read_frame,reason`.

- Khóa là `(frame, stage)` lúc phát, không phải thời điểm GPU hoàn thành. Với kết quả đã đọc: `read_frame` từ `frame + 8` đến 359, hoặc 360 cho đuôi. Cả hai đầu phải sẵn sàng trước khi lấy kết quả 64-bit.
- `available=1`: `reason` rỗng, `elapsed_ns = stop_ns − start_ns`, hai đầu không đảo, không vượt dung lượng bộ đếm. `available=0`: để trống elapsed, không thay bằng 0. Nếu đảo (`GPU_REVERSED`) hoặc tràn (`GPU_OVERFLOW`), giữ hai đầu và khung đọc để đối chiếu.
- Nếu không đọc được, để trống cả hai đầu và khung đọc, nêu lý do: `GPU_PENDING`, `GPU_MISSING`, `GPU_UNSUPPORTED`, `GPU_ALLOCATION_FAILED` hoặc `GPU_OFF` khi tắt truy vấn trong replay. Không cộng CPU với GPU. Báo số mẫu thực từng stage, tối đa 300 trong 1.080 dòng của lượt đủ khung.

**Dẫn xuất.** Dưới thư mục công cụ, `inputs/<session>/<analysis>/frame/` giữ bản sao đã kiểm và `experiment.json`. Trong `results/<session>/<analysis>/frame/`, đọc dashboard, `summary.csv` (target, phạm vi, trạng thái, lý do, `eligible`), `metrics.csv` (đơn vị và số mẫu), `frames.csv` (kể cả warmup). Timing dùng `frame_ns`, profile dùng các khoảng CPU/GPU và `rebuilt`, workload lưu `P,M,accepted,rejected,rhs,sphere_tests,errors,budget` và tính số bước, RHS mỗi tia. Chọn thủ công từng `batch_entry.json`; không tính hai lần một phiên chỉ vì thay ID phân tích.

**Tương thích.** Tại [21fb040](https://github.com/quocthaile/black_hole/tree/21fb040a204ef1fa14001efab0985b4d469171ee), `manual-frame-v1` dùng `BlackHole3D.exe` và timestamp ngoài hàm. Đọc lại hồ sơ cũ bằng đúng checkout và công cụ khi thu, với raw, khóa và chỉ mục gốc; dùng ID phân tích mới. Không sửa nguồn gốc, tự gán scope mới hoặc trộn khác phạm vi. Các phiên replay B0/B1 có profile thiếu scope cũng cần công cụ gốc trên nhánh tương ứng.

<a id="af-frame"></a>

## 7. manual-frame-v3 · BlackHole3D phát triển

[Đo tay](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) ·
[Chuẩn bị và xác minh](../../benchmarks/common/frame/capture.py) · [Đọc dữ liệu](core/frame.py).
Giữ nguyên cách ký, khóa một lần, nhật ký F8/F9, thời gian, kiểm cửa sổ, swap và
`gl_command_v1` của §6. **Không** đổi nhãn phiên v2. Mỗi phiên có đúng một cấu hình.
Chỉ mục ký băm plan và manifest; cả bản sao phân tích và raw được đọc lại trước khi chấm.

| Thành phần | Khác biệt bắt buộc ở v3 |
|---|---|
| Plan, ticket và manifest | `variant=development`, `target=BlackHole3D`, EXE Release x64. Ticket khóa thêm mã, chuỗi ba bit và `camera_path`; đối chiếu bản dựng với [build.py](../../benchmarks/development/build.py). Các giá trị thuộc `settings` của plan phải trùng [development.json](configs/development.json); [b2.json](configs/b2.json) chỉ cung cấp ca sự kiện và thông số đối chứng B2. |
| Startup và nguồn thực nạp | `af_configuration`, `flags`, `camera_path`, UBO Camera 144 byte; `shader_camera` đọc cờ từ UBO, `shader_controller` ghi trần lần thử, atol, rtol, h_min, h_max, safety, minFactor, maxFactor, khoảng mốc bằng 0. Tham số lưu cả khi solver cố định không dùng chúng. Kiểm năm shader; chỉ workload thêm `FRAME_WORKLOAD`. |
| Từng khung | `static` giữ nguyên camera; `camera` là kéo tay, chỉ mô tả; `path` dùng `path-v1` theo chỉ số, không có sự kiện kéo giả. Đọc 360 hàng theo thứ tự. Từ vị trí thật, tính lại chuyển động và lưới; chỉ E/F được giảm xuống 100×75. Bản phân tích bổ sung mức LOD và số nhóm dispatch. |
| Workload | Thêm `stop_*` theo mã kết thúc, tổng bằng P từng khung. `distribution.csv` chứa `counter,value,rays` cho accepted và rhs trên 300 khung chính; kiểm tổng tia và tổng có trọng số. Không suy số RHS từ bước nhận nếu có lỗi hoặc lần thử bị loại. |
| Báo cáo | `session_id`, `capture_id`, `analysis_id`, cờ và build gắn với từng lượt. Kiểm cả hai đầu swap, bằng chứng driver, nguồn điện, sàn đồng hồ và đường camera trước khi tính `eligible`. Giữ query thiếu và lý do, không thay bằng 0. |

### Danh sách đợt và khối so sánh

Mỗi mục `sessions` dùng đúng sáu trường trong `batch_entry.json`: command, variant, session_id,
analysis_id, checkout_sha, index_sha256. Có thể chọn báo cáo `af` để đối chiếu sai số cùng
bản dựng. Không được tính trùng lần thu, kể cả qua hai ID phân tích. CSV rời và FIXTURE
không có tư cách tham gia. Không nhập dashboard thay cho đầu vào gốc.

Trường **tùy chọn** `blocks` là **mảng các mảng**, mỗi mảng con chứa sáu `session_id`
timing đã khai báo trong `sessions`. Mỗi ID chỉ ở một khối. Thứ tự theo F8/F9, mỗi khối là
một phép xoay trái của ABCDEF, khối sau xoay thêm một vị trí theo máy, build và cảnh.
Thiếu `blocks` thì chỉ báo từng phiên và nhóm, không tự ghép. Xem [lệnh tạo batch và
đọc báo cáo](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#batch).
`pairs.csv` ghi khối, thứ tự, cặp, ID hai bên, thời gian, tỷ số hoặc lý do loại;
`speedups.csv` nhóm theo cặp và điều kiện. Chỉ nhóm đủ năm cặp hợp lệ mới có thống kê
tốc độ. Mã thoát 1 cho dữ liệu hợp lệ không đạt tiêu chí, 2 cho hồ sơ sai, 0 không tự
xác nhận chất lượng ảnh giảm, đủ cặp hoặc đủ điều kiện timing.

Nếu có phiên `af`, `accuracy.csv` tổng hợp **riêng từng mức của từng phiên trace**:
cực đại sai số trên ba tia, số ca giao đạt và chi phí cộng trên tám ca. `image_summary.csv`
tách từng cặp ảnh theo pha; lấy trung bình MAE và tỷ lệ sai, cộng số tia giảm bước và
chênh lệch công việc. Không gộp qua phiên hoặc qua máy. Cột `diagnostics` trong
`summary.csv` liên kết tới các phiên được chọn có cùng EXE, build, shader đã stage,
máy, GPU, driver và cấu hình (kể cả tolerance); không xem một trace khác tham số
là chứng cứ cho timing. Tên phiên và ID phân tích cho phép tìm lại báo cáo con.

## Đối chứng CPU và Complexity

Lệnh `b15` ghi ba bảng dưới thư mục kết quả mới: `b15_checkpoints.csv`
(498 mốc), `b15_summary.csv` (18 quỹ đạo) và `b15_comparison.csv`
(12 so sánh). XYZ tính theo bán kính Schwarzschild, góc theo radian;
bộ đếm RHS là số lần tính đạo hàm, không phải thời gian GPU.

Replay xuất `complexity_cpu.csv`. Batch development có khối timing
xuất `complexity_gpu.csv` theo mức và cấu hình, kèm các capture và
SHA-256 nguồn. Giữ cả thư mục batch khi đổi mức. P3 đo A–F; bốn mức
phụ chỉ A/B. Xem [quy trình Windows](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#scalability).