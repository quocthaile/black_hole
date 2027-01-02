# blackhole-evaluation trong kiến trúc Black Hole

**blackhole-evaluation nằm tại `black_hole/src/blackhole-evaluation/`.** Python đọc tệp đã đóng sau lượt chạy, hoặc tự sinh nghiệm tham chiếu trên CPU. Renderer không cần gọi trình thông dịch Python trong vòng lặp khung hình. CMake tạo bốn target mô phỏng. Các bản đo B0/B1 cần bật `BLACK_HOLE_B1_BENCHMARK`; B2 dùng trực tiếp EXE riêng của snapshot, không dùng EXE phát triển.

## 1. Mã nguồn đang có

Đã đối chiếu bản mã nguồn của nhánh `research/bottleneck-corrected` tại [f5fef575128729595c6e8fa7d01d06db9240570c](https://github.com/quocthaile/black_hole/tree/f5fef575128729595c6e8fa7d01d06db9240570c), gồm cấu hình CMake, hai bản mốc, shader thực sự được CMake sao chép và tài liệu yêu cầu. Xem [phân loại B0–B3](../../README.md#versions). Ghi chú DP5 cũ dùng B1 cho một hướng phát triển mà khung hiện tại gọi là B2.

| Mốc | Bằng chứng trong repo | Hệ quả đối với blackhole-evaluation |
|---|---|---|
| B0 · `BlackHole3D_baseline` | [generateGrid và drawGrid, dòng 229–311](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/baseline/black_hole.cpp#L229-L311) dựng đỉnh, chỉ số, ghi hai buffer và tra `viewProj` mỗi khung | Dùng làm đối chứng phần mềm cho tối ưu CPU |
| B1 · `BlackHole3D_cpu_hotpath` | [Dòng 244–407](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/cpu_hotpath/black_hole.cpp#L244-L407) lưu vị trí uniform, tạo lưới một lần và so số lượng cùng dãy `(x,z,mass)` theo thứ tự | Phải bắt lỗi bỏ sót thay đổi, kiểm tra việc tái sử dụng và đo cả lần trả về sớm |

- **Target phát triển · `BlackHole3D`**: [CMake dòng 46–56](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/CMakeLists.txt#L46-L56) chọn `src/black_hole.cpp` và `shaders/`. Không dùng thay mốc B1 khi target này tiếp tục thay đổi.
- **Cả ba target tại f5fef575** dùng [shader dòng 83–149](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/shaders/geodesic.comp#L83-L149) gọi RHS một lần trong `rk4Step()`, cập nhật Euler, miền 200 × 150, trần 60.000 bước mỗi tia. 30.000 tia hữu ích khi phủ đủ miền. Không dùng số điểm ảnh cửa sổ 800 × 600 làm số tia.
- **B2 · Corrected Fixed-step DP5 và B3 · Adaptive Geodesic Marching**: [Thiết kế gốc](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/docs/B1_from_B1a.md#L134-L158) và [tham chiếu của nguyên mẫu d0861d4](https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/b1_reference.py#L14-L63). Snapshot B2 dùng giao thức riêng. [B3](../../docs/design/B3_design.md) và B2 phát triển dùng chung EXE, nhưng không trộn với snapshot.

Tại `f5fef575`, ba tệp `geodesic.comp` trên bản tải về có cùng SHA-256 `9924ebbcaa42a667a429eee73fd9d438843ace32718af5d0118ba5893e23d4fe`. Hai cặp `grid.vert` và `grid.frag` của B0/B1 khác xuống dòng CRLF/LF, trùng nội dung sau chuẩn hóa xuống dòng. Khi chạy thật, lưu lại cả băm từng tệp thực nạp và chính sách chuẩn hóa. Tệp nhị phân và các tệp shader đã cài trên máy đích cần được xác nhận riêng. SHA byte CRLF có thể khác SHA nguồn đã nạp qua chế độ văn bản.

**Tại sao không lấy B0 làm nghiệm chuẩn?** Theo quy ước thời gian chuẩn hóa, đặt $S=(dr/d\lambda)^2/f+r^2 A$ với $A=(d\theta/d\lambda)^2+\sin^2\theta(d\phi/d\lambda)^2$. Điều kiện null cho đạo hàm thời gian dương là $\sqrt{S/f}$. Shader lịch sử [dòng 56–59 và 90–92](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/shaders/geodesic.comp#L56-L92) dùng $\sqrt S$ và số hạng góc $rA$ trong gia tốc xuyên tâm. Phương trình Schwarzschild theo quy ước B2 dùng $rfA$. Hai bản B0/B1 có thể cho ảnh trùng nhau trong khi cùng mang các sai lệch này. Giữ nguyên hai mốc giúp cô lập tác động của thay đổi CPU.

### B2 hiện hành trong BlackHole3D_fixed_step_dp5

[Snapshot B2](../fixed_step_dp5/) là bản sao độc lập của host và ba shader, không liên kết với nguồn phát triển. [Bộ kiểm](../../benchmarks/b2/check_snapshot.py) chỉ đọc [manifest nguồn](../../benchmarks/b2/b2_snapshot.json); mỗi bản dựng còn có hash theo target, đường dẫn đầu vào, CMake, header, giao thức và nội dung thực trên đĩa. Đó là hai kiểm tra khác nhau: cùng thuật toán không biến EXE này thành EXE kia.

Từ [metric Schwarzschild, David Tong, §6.1, phương trình (6.256)](https://www.damtp.cam.ac.uk/user/tong/gr/grhtml/S6.html), lấy $f=(r-1)/r$, $r_s=1$. [initRay](../fixed_step_dp5/geodesic.comp#L83) chiếu hướng đơn vị của quan sát viên tĩnh lên cơ sở cầu và chia phần ngang cho $\sqrt f$. Khi đó $S_0=1/f$, nên $\dot T_0=\sqrt{S_0/f}=1/f$ và $E_0=1$. [geodesicRHS](../fixed_step_dp5/geodesic.comp#L123) tính lại bốn gia tốc tại từng stage, bao gồm $(r-1)A=rfA$ trong $\ddot r$. [dp5Step](../fixed_step_dp5/geodesic.comp#L171) tích phân cả tám biến theo [bảng hệ số §3](../../docs/design/B1_design.md#3-phương-trình-và-bước-dp5) với trọng số bậc 5 của [Dormand và Prince (1980), tr. 19–26](https://doi.org/10.1016/0771-050X%2880%2990013-3). Không tính ước lượng nhúng. Cấu hình A và cách khóa h được ghi trong [Data Protocol B2](DU_LIEU.md#b2).

**Camera và hình học.** [Phần upload](../fixed_step_dp5/black_hole.cpp#L866) giữ lưới B1 trong SI, chuyển camera, tâm và bán kính cầu sang đơn vị $r_s$ đúng một lần. Đĩa dùng trực tiếp hai tỷ số 2,2 và 5,2. `isBlackHole` loại lỗ đen khỏi M hình cầu. Giới hạn zoom gần theo `captureRadius`. Vị trí xích đạo đặt y đúng bằng 0 để tránh giao giả lúc phát tia. Quad dùng hai tam giác với `GL_CLAMP_TO_EDGE`.

Ba tia chuẩn và các ca giao dùng trục cực $+z$. Với tia camera có pháp tuyến quỹ đạo $\mathbf n=\mathbf x\times\mathbf d$ thỏa $|n_z|<0.25\|\mathbf n\|$, [cameraChart](../fixed_step_dp5/geodesic.comp#L246) dùng đối xứng cầu để quay hệ trục một lần trước khi tích phân. Trục z cục bộ song song pháp tuyến, trục x theo giao tuyến với đĩa. Nhờ đó quỹ đạo ở xích đạo cục bộ, tránh mẫu $\sin\theta$ gần 0 và vẫn tìm giao đĩa ở $\phi=k\pi$. Tia đồng phẳng với đĩa không có giao cô lập. Trước khi xét cầu và tô màu, shader đổi lại tọa độ thế giới. Hệ số 0,25 là lựa chọn cho camera. Bộ 83 mốc không kiểm chứng toàn bộ ảnh hoặc mọi hướng camera.

**Bộ nhớ và đồng bộ.** [checkLayout](../fixed_step_dp5/black_hole.cpp#L274) kiểm kiểu, offset và stride sau khi link, kết hợp với `static_assert` và kiểm binding. Ba UBO `std140` tại 1–3 lần lượt là `Camera` 112 byte, `Disk` 16 byte, `Objects` 528 byte. Cờ dùng `int` 32 bit, mỗi phần tử mảng `vec4` cách nhau 16 byte. `History` tại 4 dùng `std430` với stride 96 byte. Trace lần lượt từng tia, tối đa $96(8192+1)$ byte cho SSBO. Renderer giữ một texture RGBA8 200 × 150, không lưu lịch sử từng pixel. Với P tia, tối đa S bước và M cầu, cận trên phép xét giao là $O(P S M)$ cho M dương. DP5 dùng $O(P S)$ lần đánh giá RHS.

[dispatchCompute](../fixed_step_dp5/black_hole.cpp#L838) dùng 13 × 10 work group kích thước 16 × 16 và chặn chỉ số ngoài ảnh. Sau `imageStore`, dùng `GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT` trước khi lấy mẫu. Trace dùng `GL_BUFFER_UPDATE_BARRIER_BIT` trước `glGetBufferSubData`. Xem [OpenGL 4.3 Core, §7.3.1, §7.6.2.2, §7.8 và §7.12.2](https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf).

## 2. Luồng dữ liệu

```mermaid
flowchart TD
  A["B0 và B1"] --> B["Bộ thu C++ theo khung"]
  B --> C["Sai khác lưới và ảnh"]
  B --> D["Mẫu thời gian riêng"]
  C --> E{"Kết quả khớp?"}
  E -->|Có| F["Ghép cặp B0/B1"]
  D --> F
  E -->|Không| G["Ghi lỗi, khóa tỷ số"]
  H["Điều kiện đầu"] --> I["Nghiệm DOP853 trên CPU"]
  H --> J["B2 · steps.csv và manifest"]
  I --> K{"Nghiệm đủ ổn định?"}
  K -->|Có| L["So trên cùng lưới λ"]
  K -->|Không| G
  J --> L
  G --> M["Báo cáo ngoại tuyến"]
  F --> M
  L --> M
  N["B0_initial · phiên riêng"] --> O["Kiểm tra null từ SSBO"]
  O --> M
  O --> Q["Cùng tia tại λ = 0"]
  K -->|Đạt| Q
  Q --> M
  U["B2 · F8/F9, một lượt riêng"] --> V["Timing, profile hoặc workload"]
  V --> W["Kiểm plan, chữ ký, build và raw"]
  W --> M
```

Bộ thu trong `benchmarks/` sinh mã vào cây build bằng các điểm neo của từng hàm.
`run.py` khóa nguồn, trạng thái máy, plan, input và từng binary. Sau khi mỗi process đóng,
`evidence.py` lập manifest cho raw `b1-v1`. `validation.py` kiểm tra artifact và đối chứng âm.
`analyze.py` kiểm lại hash, ghép đúng lượt của một phiên và gọi CLI cho từng cảnh.
Đường dẫn của `core/files.py::local()` vẫn giới hạn trong `src/blackhole-evaluation/`.
`core/timing.py` tính thống kê chính thức cho các cặp hợp lệ từng phạm vi.
`benchmark` và bộ thu chỉ cần thư viện chuẩn Python. `reference` vẫn dùng NumPy và SciPy.

### Phạm vi đo chung và riêng

Một lần thu thủ công có một chế độ, không có phát lại hay tự thu bù. Khi chờ F8 có thể đã cấp phát query nhưng chưa có mẫu; sau khung 359 chỉ chờ xác nhận F9. [Máy trạng thái](../../benchmarks/common/frame/state.hpp) không khởi động lại khi giữ phím. [Collector](../../benchmarks/common/frame/capture.hpp) giữ dữ liệu trong RAM và ghi sau khi kết thúc, kể cả lý do khi hủy. [Bộ đọc](core/frame.py) kiểm lại cả warmup trước khi chấm.

- **Timing**: thời gian CPU của vòng render từ trước `glClearColor` tới ngay sau `glfwPollEvents`, gồm cả swap; không phải độ trễ tới màn hình. Dùng lại `frame_stats` và `clock_floor`. Không trừ sàn và không loại khung chậm hợp lệ. Chỉ timing xác minh được mới vào nhóm cùng điều kiện; tổng hợp trung vị và min–max giữa các lượt, không gộp khung.
- **Profile**: `grid_ns` đo `generateGrid` riêng. CPU đo trọn `drawGrid`, `dispatchCompute` và `drawFullScreenQuad`, kể cả chi phí phát query. [Cặp GL_TIMESTAMP](../../benchmarks/common/gpu.hpp) chỉ bao một lệnh tương ứng: `glDrawElements`, `glDispatchCompute` toàn ảnh sau UBO/bind và trước barrier, `glDrawArrays`. Không đo dispatch trace. Phạm vi `gl_command_v1` giống mã sinh B0/B1, không gồm thiết lập GL. Mỗi khoảng đo trên dòng lệnh GPU vẫn có thể chịu ảnh hưởng của phụ thuộc và lịch thực thi. Không cộng CPU với GPU. [Chi tiết đọc trễ và trường thiếu](DU_LIEU.md#frame).
- **Workload**: [SSBO](../../benchmarks/common/frame/workload.hpp) chỉ phục vụ đếm công việc GLSL. Không dùng thời gian lượt này để tính FPS. Đối chiếu P, M, số bước và RHS thực thay vì suy từ số invocation.

Replay B0/B1 theo cặp và B2/A đo tay khác cách cấp đầu vào và khác công việc. UBO thiếu, mất focus, VSync hoặc cảnh khác có thể làm mất khả năng so sánh. Phải đọc điều kiện của từng chỉ số. Giao thức `manual-frame-v1` bọc toàn hàm trên GPU không tương đương v2; giữ công cụ gốc để phân tích riêng. Xem [sơ đồ](../../README.md#evaluation) và [hướng dẫn Windows](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame).

### Phân công cụ thể cho B1

| Điểm trong mã | Công việc của bộ thu | Công việc của blackhole-evaluation |
|---|---|---|
| [B0 dòng 690–703](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/baseline/black_hole.cpp#L690-L703) và [B1 dòng 837–851](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/cpu_hotpath/black_hole.cpp#L837-L851) | Phát cùng dữ liệu theo chỉ số khung. Trong lượt timing, đặt `steady_clock` ngay trước và sau `engine.generateGrid(objects)`, lưu ns. Đo toàn khung riêng từ đầu khung đến ngay sau poll với cùng quy tắc | Loại khung làm nóng, so tỷ số theo cặp, tách chi phí lưới và toàn khung |
| Sau `generateGrid()`, khi đã có `viewProj` | Lượt validation đọc 676 đỉnh, 2.500 chỉ số, ma trận thực dùng và so từng cặp B0/B1. Lưu bản gốc | Kiểm số phần tử, số sai khác, độ lệch y và ma trận |
| Sau `drawGrid()`, trước quad | Chụp ảnh lưới riêng ở chế độ diagnostic | Bắt trường hợp lưới sai bị ảnh toàn màn hình che |
| Sau quad, trước swap | Đọc ảnh cuối rồi dùng texture update barrier để đọc texture RGBA8. Không chen lệnh đọc giữa dispatch và quad. Lưu ảnh và log đồng bộ | Kiểm số pixel sai, dữ liệu thiếu và thứ tự ca |
| Lượt profiling riêng | Đếm ghi VBO, EBO, byte truyền, số lần tra uniform. Đo GPU bằng timestamp đọc trễ | Đối chiếu bộ đếm, số mẫu hợp lệ, phạm vi và lý do thiếu theo stage; không dùng thay timing |

`dispatchCompute()` của B1 cấp lại texture bằng `glTexImage2D` và gửi lệnh cho GPU. Thời gian CPU bao quanh hàm này có thể gồm chi phí gửi lệnh và chờ. Khi cần thời gian thực thi GPU, phải dùng đồng hồ GPU. [Mã ở dòng 577–610](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/cpu_hotpath/black_hole.cpp#L577-L610) cũng ghi chú cần kiểm tra lại đồng bộ trước khi lấy mẫu texture. Không chụp ảnh, đọc buffer, ghi log từng khung hoặc thêm `glFinish()` vào lượt đo.

**Giới hạn của phương án Python độc lập.** Một chương trình bên ngoài chỉ nhìn thấy thời gian khởi chạy và kết thúc tiến trình nếu không được cung cấp dữ liệu nội bộ. blackhole-evaluation không thể tự suy ra thời gian `generateGrid()`, giá trị uniform hoặc quỹ đạo từng tia từ một file EXE. Nếu giữ nguyên tuyệt đối hai cây mã mốc, có thể tạo bản đo trong thư mục build bằng cách sinh bản sao tạm có điểm đo từ đúng SHA, kiểm tra mã băm và lưu bản vá thu thập. Xem generator trong `benchmarks/b0_b1/generate.py` và bảng điểm đo ở §6.1 tài liệu B1.

## 3. Nghiệm chuẩn và bộ đọc checkpoint B2/B3

Quy ước $r_s=1,\ E_0=1,\ T=ct/r_s$, góc radian, trục cực $+z$. Đĩa lịch sử nằm trên mặt phẳng $y=0$. Tách hướng đơn vị địa phương $\mathbf n$ theo $\mathbf e_r=\mathbf x_0/r_0$.

$$
\mathbf n_r=(\mathbf n\cdot\mathbf e_r)\mathbf e_r,\qquad
\mathbf u_0=\mathbf n_r+\frac{\mathbf n-\mathbf n_r}{\sqrt{1-1/r_0}},\qquad
L^2=\|\mathbf x_0\times\mathbf u_0\|^2 .
$$

blackhole-evaluation tích phân bảy biến $(x,y,z,u_x,u_y,u_z,T)$ bằng DOP853 FP64 trong miền $r>1$.

$$
\frac{d\mathbf x}{d\lambda}=\mathbf u,\qquad
\frac{d\mathbf u}{d\lambda}=-\frac{3L^2}{2r^5}\mathbf x,\qquad
\frac{dT}{d\lambda}=\frac{r}{r-1}.
$$

Cách dùng tọa độ Cartesian tạo một phép kiểm chứng độc lập với RHS tọa độ cầu của shader. Sau khi giải, chuyển sang tám giá trị $(T,r,\theta,\phi,dT/d\lambda,dr/d\lambda,d\theta/d\lambda,d\phi/d\lambda)$. Các mốc xuất lấy bằng nội suy của [SciPy solve_ivp](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html) tại λ được yêu cầu. Ở đúng cực, tọa độ cầu không xác định đầy đủ nên bản thử từ chối chấm.

| Tia | Vị trí và hướng | Tự kiểm tra | Mốc xuất |
|---|---|---|---|
| `radial` | (5,0,0), (−1,0,0) | $r=5-\lambda$, $T=\lambda+\ln(4/(4-\lambda))$ | 33 trên [0,1] |
| `circle` | (1.5,0,0), (0,1,0) | $r=1.5$, $T=3\lambda$, $\phi=2\lambda/\sqrt3$ | 33 trên [0,1] |
| `inclined` | (5,0,0), (−0.8,0.48,0.36) | Hai lần giải trên 4.097 mốc của [0,8] | 17 mốc cách 0,5 |

**Ví dụ tại λ = 1.** Tia `radial` phải có $r=4$, $T=1+\ln(4/3)\approx1.28768207$, $dT/d\lambda=4/3$ và $dr/d\lambda=-1$. Bộ tích phân cố định có thể đi 32 bước, còn bộ thích nghi có thể đi số bước khác. blackhole-evaluation so hai trạng thái ở λ = 1. So dòng thứ 32 của hai tệp trace có thể ghép hai vị trí khác nhau.

Với từng dòng thật của solver, tính lại $N=-f(dT/d\lambda)^2+(dr/d\lambda)^2/f+r^2 A$, $E=f\,dT/d\lambda$, $L_z=r^2\sin^2\theta\,d\phi/d\lambda$, $L=r^2\sqrt A$. Tách giá trị lúc đầu khỏi độ trôi so với lúc đầu. Góc đổi hướng là góc không dấu giữa hai tiếp tuyến Cartesian ban đầu và hiện tại trên đoạn hữu hạn. Dùng hiệu góc φ theo modulo $2\pi$.

## 4. Các phép thử được phép kết luận

| Phép thử | Kết luận trong phạm vi dữ liệu | Giới hạn |
|---|---|---|
| Đọc lại `cpu-archive.csv` | Đối chiếu lại các cột của 22 ca lịch sử | Không xác minh lại buffer gốc, driver hoặc tốc độ Windows |
| Giải tích và hai dung sai | Kiểm tra tám biến của radial, circle và độ nhạy XYZ của ba tia | Chênh hai nghiệm số không phải cận sai số tuyệt đối |
| DP5 CPU FP64 | So h từ 1/2 đến 1/512 trên 17 mốc chung của inclined, 6 RHS/bước | Chỉ là phép đối chứng CPU. Bậc $p=\log_2(e_h/e_{h/2})$ để trống nếu một sai số không lớn hơn $10^{-10}r_s$ theo quy tắc bảo thủ của bản thử |
| B2 cấu hình A | Kiểm vị trí, góc, điều kiện đầu, bất biến và bộ đếm trên ba đoạn tại hai mức bước. Kiểm giao đầu trên năm ca riêng | Không suy rộng ra toàn ảnh. CSV rời B2/B3 chỉ dùng thử bộ đọc |
| A–F phát triển | Kiểm riêng trace, lần thử, hồi quy, ảnh và đường camera | LOD chỉ có khi dừng sớm bật; chưa có ngưỡng MAE ảnh giảm. Tốc độ chỉ từ các cặp timing đủ điều kiện |
| CSV B0/B1 mới | Đánh giá cặp chạy của cùng một cảnh sau kiểm tra đầu ra | Cần log xác minh nguồn đầu vào, shader, đồng hồ và phần cứng |

## 5. Phạm vi hiện hành và hướng thử tiếp theo

1. **B1 đã triển khai.** Xem [DU_LIEU.md](DU_LIEU.md). Bộ thu C++ riêng chạy 19 + 3 ca, đối chứng âm bỏ kiểm tra x trên bản thử. Đảm bảo `x_only` và `repeat_x` đều bị phát hiện. Test Python chỉ xác nhận khả năng phát hiện các trường bị sửa trong CSV.
2. **Đo B0/B1.** Mỗi cảnh tĩnh, đổi camera, đổi lưới có ít nhất 5 cặp đảo chiều AB/BA. Thử thêm tỷ lệ thay đổi 0%, 10%, 50%, 100%. Ghi tỷ lệ thực. Không suy FPS từ số lần gọi API.
3. **B2.** Đã xuất tám biến và bộ đếm tại các mốc λ chạm trực tiếp. Có thể mở rộng bộ kiểm định bằng ca tiếp tuyến, gần cực, sát chân trời và tia tới hạn.
4. **Sự kiện và B3.** [Bộ chấm](core/development/trace.py) so từng loại giao, ID và λ với đáp án độc lập của B2. Giao đầu quyết định màu, không đồng nghĩa với điểm ngừng tích phân. Lưu riêng bộ đếm mỗi lần thử để phát hiện bước loại làm thay đổi nghiệm.
5. **Thí nghiệm tách tác động.** Chỉ ghép timing trên **cùng build** của `BlackHole3D`. Không dùng A của snapshot B2 thay A mới. Xem [§7](#af-design) và [cách chọn khối](../../docs/benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#batch).

Nguồn yêu cầu gồm [AGENT_REQUIREMENTS.md, B-02, B-03 và H-01 đến H-06](https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/docs/AGENT_REQUIREMENTS.md), `PROTOCOL.md`, Chương 5, mục 6.3 và Phụ lục C trong gói khung KLTN ngày 25/12/2026. Các ngưỡng và số lần lặp là lựa chọn của giao thức thí nghiệm. Cấu trúc thư mục, CLI và cột bổ sung của bản thử thuộc công cụ độc lập. Đã có đường thu A–F; timing thủ công, profile, workload toàn lượt và tài nguyên: **CHƯA ĐO**.

<a id="initial"></a>

## 6. Hai phép kiểm tra độc lập ngay sau initRay

Phạm vi B-01–03, P-02 và H-01/H-05 ([yêu cầu](../../docs/architecture/AGENT_REQUIREMENTS.md), đề cương trang 1–2, 4–6).
Theo [Perlick & Tsupko, mục III, (10)–(14), (30)–(31)](https://arxiv.org/pdf/2105.07101#page=9),
dùng quan sát viên tĩnh bên ngoài chân trời. Mục này chỉ chẩn đoán điều kiện đầu, không sửa B0.

### Nguồn và đồng bộ

B0 bình thường cấp UBO từ CPU, gọi compute, ghi RGBA8 và hiển thị quad. Ảnh không chứa các biến cục bộ.
[Generator](../../benchmarks/b0/generate.py) kiểm snapshot, chèn đúng một lần tại từng điểm neo và lưu bản vá C++/GLSL ở cây build. Target `B0_initial` có runtime riêng, không đi qua nhánh timing.
Giữ nguyên phép tính của `initRay`; sao chép `dt_dL` cục bộ sau phép gán `ray.E`. Ghi `Ray` ngay sau khi hàm trả về, trước `rk4Step` (thực chất Euler). Bước 0 là định nghĩa của hook, không đọc biến `lambda` khai báo sau đó.

[Collector](../../benchmarks/b0/initial/capture.hpp) cấp SSBO riêng cho mỗi dispatch, kiểm binding, dung lượng, nhóm 16 × 16, chỉ số và sentinel. Đệm `std430` gồm năm `vec4` liên tiếp/tia, stride 80 byte; bốn vector đầu theo `fp32` trong schema, vector cuối chứa ID + 1 để phát hiện thiếu ghi. Đệm nội bộ không phải file raw.
[Gọi memory barrier](https://registry.khronos.org/OpenGL-Refpages/gl4/html/glMemoryBarrier.xhtml) với `GL_BUFFER_UPDATE_BARRIER_BIT` trước `glGetBufferSubData` đồng bộ, giải phóng SSBO sau đọc, dùng `GL_TEXTURE_UPDATE_BARRIER_BIT` trước đọc texture. Không thêm thao tác nào vào chín target cũ.

Camera dùng công thức gốc và loại invocation ngoài 200 × 150. Python dựng độc lập hướng đơn vị từ UBO, với
$u=(2(x+0.5)/W-1)\,aspect\,tanHalfFov$, $v=(1-2(y+0.5)/H)\,tanHalfFov$ và $\mathbf n=\operatorname{normalize}(u\,right-v\,up+forward)$.
So riêng sai lệch gốc và hướng với đầu vào thu, không lấy `dir` đo làm chuẩn. Dispatch còn lại lấy ba gốc trong [rays.json](configs/rays.json) nhân `SagA_rs` trước khi gọi cùng hàm; chúng không phải pixel.
Ảnh đối chiếu dùng compute gốc trên cùng UBO. Nếu `Objects` thiếu phần đệm `mass` không đọc, giữ nguyên cảnh báo và coi so ảnh là chẩn đoán, không mở gate timing.

### A. Có thỏa điều kiện null không?

Dùng $r=R/r_s$, $T=ct/r_s$, $\lambda=\lambda_{raw}/r_s$ với $r_s$ **đo từ shader**,
không thay bằng `SagA.r_s` trên CPU. `dr` giữ nguyên, `dtheta,dphi` nhân $r_s$.
Diễn giải `dt_dL` là $\dot T=d(ct)/d\lambda_{raw}$; không có $T$ đo. Giữ phần không gian thực, chưa chia cho năng lượng.

$$
f=1-1/r,\quad A=\dot\theta^2+\sin^2\theta\,\dot\phi^2,\quad
S=\dot r^2/f+r^2 A,\quad \dot T_{null}=\sqrt{S/f}.
$$

$$
N_0=S-f\dot T_{B0}^2,\quad \eta_0=|N_0|/S,\quad
\varepsilon_{\dot T}=|\dot T_{B0}-\dot T_{null}|/\dot T_{null}.
$$

Với $S>0$, công thức lịch sử $\sqrt S$ dự báo $\eta_0=1/r$ và $\varepsilon_{\dot T}=1-\sqrt f$.
[Phân tích FP64](core/initial.py) tính từ giá trị thu trước, rồi mới kiểm dự báo. So trực tiếp với $E/f$ chỉ kiểm nhất quán, không chứng minh bảo toàn.
Kiểm nhánh thời gian dương và ngưỡng của η, không dùng ngưỡng của $|N_0|$.

### B. Có phải cùng tia vật lý không?

Tái sử dụng [trạng thái Cartesian](core/reference.py) trong §3 với $E_0=1$.
Ở λ = 0 lấy ngay điều kiện đầu, không tích phân khoảng rỗng hoặc giải 30.000 quỹ đạo.
Với các hình chiếu của hướng đơn vị trên cơ sở cầu, trục cực +z:

$$
\dot T_{ref}=1/f,\quad \dot r_{ref}=n_r,\quad
\dot\theta_{ref}=\frac{n_\theta}{r\sqrt f},\qquad
\dot\phi_{ref}=\frac{n_\phi}{r\sin\theta\sqrt f}.
$$

Tính lại $L_z=r^2\sin^2\theta\,\dot\phi$ và $L=r^2\sqrt A$, lưu `ray.L` lịch sử riêng.
So từng thành phần bằng trị tuyệt đối (kể cả chuẩn 0); lấy hiệu φ ngắn nhất modulo $2\pi$.
Giữ cả bảng gốc và bảng chia **toàn bộ** tiếp tuyến cùng các đại lượng tuyến tính theo nó cho $E_{B0}>0$.
Không đổi vị trí hoặc ép riêng thời gian. Nếu tự kiểm tra tham chiếu thất bại, vẫn tính A nhưng không kết luận B.

**Đối chứng lý thuyết FP64, không phải số đo:** với `radial`, `circle`, `inclined` lần lượt $S=1.25,1,1.16$.
Riêng `circle` cho $\dot T_{B0}=1$, $\dot T_{null}=\sqrt3$, $\dot T_{ref}=3$.
Ba số khác nhau vì A giữ tiếp tuyến không gian B0, còn B dựng lại từ hướng vật lý. Không suy độ trôi bất biến, sai số quỹ đạo hay ảnh từ một mẫu.

<a id="af-design"></a>

## 7. Kiểm chứng và tách tác động A–F

[Thiết kế B3](../../docs/design/B3_design.md) mô tả hệ số, đơn vị và các điều kiện biên.
[Bảng cấu hình](configs/development.json) là nguồn chung cho CMake và Python. Solver B2/B3 là một
lựa chọn thuật toán trong `BlackHole3D`, không phải hai bản dựng khác nhau.

1. **Nghiệm ở cùng λ.** [Bộ đọc trace](core/development/trace.py) ghép hai luồng trạng thái và lần
   thử theo thứ tự ca, mức và số thứ tự. Kiểm lại quyết định, số RHS và bước đề nghị, so
   trạng thái trước/sau bước loại; chỉ lấy đầu mút đã nhận ở đúng lưới λ. Không nội suy tám
   biến, không dùng R0 thay thế dữ liệu thiếu. Ba đoạn luôn có 83 mốc và được chấm với
   cùng ngưỡng của [protocol.json](configs/protocol.json). Hai mức bước cố định, ba mức
   tolerance thích nghi và nghiệm FP64 là ba phép khảo sát khác nhau. `b2_lock.json` chỉ
   sinh ở đường snapshot. Khi so A với snapshot, đối chiếu **mọi** cột từng bước, rồi
   so ảnh RGB cuối khung; không coi đó là so sánh tốc độ.
2. **Ảnh trên cùng đầu vào.** [Bộ đọc ảnh](core/development/images.py) so A/C và B/D trên lưới gốc:
   RGBA8, first event và ID phải trùng. Với C/E, D/F, nội suy tuyến tính tại tâm pixel
   trên 800×600, kẹp biên, lấy trung bình trị tuyệt đối chênh lệch của 3 kênh RGB thang
   0–255. Nhãn và ID dùng điểm gần nhất; tỷ lệ sai tính riêng trên 480.000 pixel.
   Phân biệt bắt đầu chuyển động, chuyển động, phục hồi và đứng yên. Phục hồi phải khớp
   chính xác; ảnh mức thấp chỉ báo sai số. Dữ liệu đếm trong lượt ảnh không thay workload.
3. **Công việc.** [Collector](../../benchmarks/common/frame/workload.hpp) đếm P bằng số slot
   GPU đã ghi, không lấy số invocation kể cả padding. [Bộ đọc](core/frame.py) kiểm chéo
   với lưới và tổng histogram. Mỗi bước nhận tốn 6 RHS ở B2, 7 ở B3; bước loại hoặc lỗi
   có thể dừng ở một stage trung gian. Dùng ΣRHS/ΣP và Σaccepted/ΣP trên khung 60–359.
4. **Thời gian.** [Bộ ghép](core/development/batch.py) chỉ dùng sáu ID timing đã chọn ở từng khối,
   kiểm thứ tự F8/F9, mã cấu hình và điều kiện. Khóa so cặp bỏ nhãn, solver và ba công tắc,
   nhưng giữ máy, driver, nguồn điện, SHA, build, shader, scene, camera từng khung, tham số
   và swap. Khóa nhóm riêng thêm lại cấu hình. Với XY, tính $s_i=t_{X,i}/t_{Y,i}$ rồi mới
   lấy trung vị và min–max của các $s_i$. Không gộp các khung để tính lại P99. Thiếu 5 cặp
   thì giữ từng tỷ số và lý do loại nhưng để trống kết luận tổng hợp. Không tạo kết luận
   chất lượng từ timing hoặc khi chưa có bằng chứng số học/ảnh tương ứng.

## Đối chứng B1.5 và thiết kế theo P

Ba nhánh CPU FP64 dùng cùng tia và lưới affine chuẩn hóa, không xử lý
sự kiện. B1 lịch sử giữ E và tái dựng dT, không tích lũy T. Cặp
B1 → B1.5 đổi khởi tạo, hệ phương trình và biểu diễn nhưng giữ Euler.
Cặp B1.5 → B2 chỉ đổi Euler sang fixed DP5. Sai lệch tại λ=0 và gia tốc
xuyên tâm tại cùng trạng thái được báo riêng; không trừ hai cực đại để
phân bổ sai số. R0 Cartesian DOP853 độc lập phải đạt trước khi chấm.

P3 giữ tám đối chiếu; P1/P2/P4/P5 chỉ đo AB với năm khối xen kẽ.
Khối lượng thực lấy từ tổng bộ đếm chia tổng tia, không dùng số mốc
hay thời gian chẩn đoán làm đại diện cho tốc độ. Chỉ so thời gian từ
các cặp timing đủ điều kiện; hồ sơ thiếu không tạo ra số đo.