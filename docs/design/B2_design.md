# B2 · Corrected Fixed-step DP5 — Thiết kế và kết quả kiểm định

**Mốc hiện hành:** dùng riêng `BlackHole3D_fixed_step_dp5` để kiểm định lại và đo tay. Hiệu năng toàn khung: **CHƯA ĐO – chờ người dùng thực hiện trên Windows**.

**Kết quả số học lịch sử, không phải nghiệm thu EXE mới.** Phiên GPU `b2-a-d0bbeef` đạt các tiêu chí của cấu hình A (`000`) ở cả hai mức bước. Mỗi mức có đủ **83 mốc λ trên ba tia** và **5/5 ca sự kiện** đúng loại và ID. Bộ đánh giá ghi **$h=1/32$** vào `b2_lock.json`. Ở mức này, sai số vị trí lớn nhất là $9.105\times10^{-6}\,r_s$ trên tia `inclined` tại $\lambda=8$, dưới ngưỡng $5\times10^{-4}\,r_s$.

[Thiết kế](#design) · [Giao thức](#protocol) · [Kết quả quỹ đạo](#trajectory) · [Kết quả sự kiện](#events) · [Truy vết và tái lập](#reproduce)

<a id="design"></a>

## 1. Phạm vi và thay đổi từ B1

Sau [21fb040](https://github.com/quocthaile/black_hole/tree/21fb040a204ef1fa14001efab0985b4d469171ee), [host B2](../../src/fixed_step_dp5/black_hole.cpp) và ba shader ngoài cùng thư mục được chốt thành snapshot riêng. Hai shader quad vẫn nhúng trong C++. [Manifest nguồn](../../benchmarks/b2/b2_snapshot.json) khóa bốn tệp bằng SHA-256 sau chuẩn hóa CRLF → LF, khác `b2_lock.json` xác nhận h trên một bộ ca. Thay đổi của host khi chốt chỉ phục vụ tách target, include, nhận diện bản dựng và đo đạc; không thay phương trình, camera, ánh xạ pixel, màu, giao đầu hay chính sách dừng. `BlackHole3D` và `shaders/` dành cho phát triển; không ghi nhận là B3.

Tại [commit `d0bbeef`][revision], `BlackHole3D` chạy B2. Hai target `BlackHole3D_baseline` và `BlackHole3D_cpu_hotpath` vẫn là các snapshot B0 và B1. B2 giữ [cache lưới và `gridViewProjLocation`][grid] của B1. Các thay đổi chính nằm ở điều kiện đầu, phương trình geodesic, tích phân và cách xác định giao đầu.

| Thành phần | B1 · CPU Hot Path Optimization | B2 · Corrected Fixed-step DP5 |
|---|---|---|
| Trạng thái tia | [Shader lịch sử][euler] lưu vị trí, đạo hàm không gian và `E` | [`Ray.q` và `Ray.dq`][init] lưu tám biến, kể cả $T$ và $\dot T$ |
| Khởi tạo | Dùng $\sqrt S$ cho đạo hàm thời gian | Chiếu hướng của quan sát viên tĩnh, dùng $\sqrt{S/f}$ và chuẩn hóa $E_0=1$ |
| Số hạng góc trong $\ddot r$ | $rA$ trong hệ đơn vị lịch sử | $rfA=(r-1)A$ khi $r_s=1$ |
| Bước tích phân | `rk4Step()` thực hiện Forward Euler, một lần gọi RHS | `dp5Step()` thực hiện sáu lần gọi RHS mỗi bước hoàn chỉnh |
| Giao và dừng | Kiểm tra tại các điểm rời rạc và dừng khi phát hiện giao | Ước lượng λ giao trong đoạn, lưu giao đầu riêng với lý do dừng |

B2 phục vụ [H-01, phần phát hiện sự kiện của H-03 và H-05][requirements]. Cả `adaptiveEnabled`, `earlyTerminationEnabled` và `lodEnabled` đều bằng 0. Vì B1 và B2 thay đổi đồng thời mô hình và bộ tích phân, chênh lệch giữa hai phiên bản không thể quy riêng cho DP5.

## 2. Trạng thái và thuật toán

### 2.1. Điều kiện đầu

Theo [David Tong, *General Relativity*, §6.1, phương trình (6.256)][metric], đặt $r_s=2GM/c^2$, $r=R/r_s$, $T=ct/r_s$ và $f=(r-1)/r$. Dấu chấm chỉ đạo hàm theo tham số affine $\lambda$ đã chuẩn hóa. Với trục cực $+z$ và góc $\phi$ đo từ $+x$ về $+y$, [`initRay()`][init] dựng

$$
q=(T,r,\theta,\phi),\qquad \dot q=(\dot T,\dot r,\dot\theta,\dot\phi),\qquad
A=\dot\theta^2+\sin^2\theta\,\dot\phi^2,\qquad S=\dot r^2/f+r^2A.
$$

Gọi $(n_r,n_\theta,n_\phi)$ là ba thành phần của hướng đơn vị trong cơ sở trực chuẩn của quan sát viên tĩnh. Tại gốc tia,

$$
\dot r_0=n_r,\qquad
\dot\theta_0=\frac{n_\theta}{r_0\sqrt{f_0}},\qquad
\dot\phi_0=\frac{n_\phi}{r_0\sin\theta_0\sqrt{f_0}}.
$$

Do đó $S_0=1/f_0$. Điều kiện null $-f\dot T^2+S=0$ trên nhánh thời gian dương cho $\dot T_0=\sqrt{S_0/f_0}=1/f_0$. Đây là lý do shader gán `dT = 1.0 / f` khi khởi tạo. Sau bước 0, shader tích phân $\dot T$ độc lập để có thể kiểm tra độ trôi của $E=f\dot T$.

### 2.2. Phương trình và bước cố định

[`geodesicRHS()`][rhs] đánh giá đạo hàm tại trạng thái của từng stage.

$$
\begin{aligned}
\ddot T &= -\frac{\dot T\dot r}{r^2f},\\
\ddot r &= -\frac{f\dot T^2}{2r^2}+\frac{\dot r^2}{2r^2f}+rfA,\\
\ddot\theta &= -\frac{2\dot r\dot\theta}{r}+\sin\theta\cos\theta\,\dot\phi^2,\\
\ddot\phi &= -\frac{2\dot r\dot\phi}{r}-2\cot\theta\,\dot\theta\dot\phi.
\end{aligned}
$$

Ca `circle` kiểm tra trực tiếp hệ số $rf$. Tại $r=1.5$, $\theta=\pi/2$, $\dot T=3$, $\dot r=\dot\theta=0$ và $\dot\phi=2/\sqrt3$, hai số hạng khác 0 trong $\ddot r$ lần lượt là $-2/3$ và $+2/3$. Chúng triệt tiêu để giữ bán kính quỹ đạo tròn.

[`dp5Step()`][dp5] dùng công thức bậc 5 của cặp Dormand–Prince 5(4) theo [Dormand và Prince (1980), tr. 19–26][paper]. Với $y=(q,\dot q)$, mỗi stage bắt đầu từ cùng $y_n$.

$$
k_i=F\!\left(y_n+h\sum_{j<i}a_{ij}k_j\right),\qquad
y_{n+1}=y_n+h\left(\frac{35}{384}k_1+\frac{500}{1113}k_3+
\frac{125}{192}k_4-\frac{2187}{6784}k_5+\frac{11}{84}k_6\right).
$$

Hệ số của $k_2$ trong tổng cuối bằng 0, nhưng các stage sau vẫn cần $k_2$. `stage = 7` kiểm tra tổ hợp cuối. B2 không tính ước lượng sai số nhúng, nên `rejected = 0`. Nếu một stage lỗi, [`march()`][march] giữ trạng thái và λ cuối hợp lệ, ghi stage lỗi và cộng số RHS thực đã gọi. Một trace thiếu mốc vì lỗi hoặc `budget` không đủ điều kiện chấm.

## 3. Luồng dữ liệu và giao diện GPU

```mermaid
flowchart TD
    A["Camera và scene trong SI"] --> B["Upload UBO theo r_s"]
    B --> C["pixelDirection() và cameraChart()"]
    D["rays.json và b2.json"] --> E["cases.txt và Engine::trace()"]
    E --> F["Gốc và hướng chỉ định"]
    C --> G["initRay() và initialEvent()"]
    F --> G
    G --> H["Trạng thái tại bước 0"]
    H --> J{"march() còn tiếp tục?"}
    J -->|Có| I["dp5Step() và firstEvent() trên đoạn hợp lệ"]
    I --> J
    J -->|Dừng khi render| K["Render · imageStore và quad"]
    H --> L["Trace · recordState()"]
    I --> L
    L --> M["History → writeTrace() → steps.csv"]
    M --> N["Kiểm tra manifest và từng bước"]
    N --> O["83 mốc so với R0"]
    N --> P["5 ca so với đáp án độc lập"]
```

**Render.** [`Engine::dispatchCompute()` và các hàm upload][dispatch] giữ lưới trong SI. Vị trí camera và tâm cầu được tính tương đối với `SagA.position` rồi chia cho `SagA.r_s`. Bán kính cầu dùng cùng thang. Đĩa nằm trên $y=0$, có bán kính trong và ngoài bằng $2.2$ và $5.2$ theo đơn vị $r_s$. Vật thể có `isBlackHole` vẫn đóng góp vào lưới và được loại khỏi danh sách cầu kiểm giao.

Ảnh compute $200\times150$ dùng $13\times10$ work group, mỗi nhóm $16\times16$ invocation. [`main()` của shader][march] chặn chỉ số vượt `imageSize(outImage)`. Với tia camera gần trục cực, [`cameraChart()`][chart] quay hệ trục một lần để đưa quỹ đạo về xích đạo cục bộ, tránh phép chia cho $\sin\theta$ gần 0. Shader đổi tọa độ về hệ thế giới khi xét cầu và tô màu.

**Trace.** [`Engine::trace()`][trace] dùng cùng compute program, lần lượt dispatch một work group cho mỗi tia chỉ định. Chỉ một invocation ghi `History`. Các tia này dùng trục cực $+z$ và bỏ qua `pixelDirection()` cùng `cameraChart()`. Vì vậy, kết quả quỹ đạo ở §5 không xác nhận độ chính xác của toàn bộ ảnh camera.

| Block GLSL | Binding | Layout | Kích thước kiểm tra khi chạy |
|---|---:|---|---:|
| `Camera` | 1 | `std140`, cờ `int` 32 bit | 112 byte |
| `Disk` | 2 | `std140` | 16 byte |
| `Objects` | 3 | `std140`, stride của mảng `vec4` là 16 byte | 528 byte |
| `History` | 4 | `std430` | 96 byte mỗi `TraceRecord` |

[`checkLayout()` và `createBlock()`][layout] đối chiếu kiểu dữ liệu, offset, stride, binding và kích thước UBO sau khi link. Trước khi quad lấy mẫu texture, C++ gọi `glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT)`. Trước `glGetBufferSubData`, [`writeTrace()`][readback] dùng `GL_BUFFER_UPDATE_BARRIER_BIT`. Xem [OpenGL 4.3 Core, §7.3.1, §7.6.2.2, §7.8 và §7.12.2][gl].

**Chi phí theo thiết kế.** Với $P$ tia, tối đa $S_{\max}$ bước và $M$ cầu, phần tích phân có chi phí $O(P S_{\max})$ và phần xét cầu có cận trên $O(P(S_{\max}+1)M)$ kể cả gốc. Mỗi lần trace cần tối đa $96(S_{\max}+1)$ byte trong SSBO. Trần [`stepLimit = 8192` và `maxObjects = 16`][layout] là lựa chọn của chương trình. Renderer không lưu toàn bộ lịch sử cho từng pixel.

### Ranh giới đo toàn khung

[Quy trình F8/F9](../benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) dùng phiên độc lập với trace. A = 000: h = 1/32, 8.192 bước, biên bắt 1,0625 và thoát 40 theo rₛ; cửa sổ và framebuffer 800 × 600, compute 200 × 150, FOV 60°, Gravity tắt. Chỉ dùng 1/64 cho kiểm chứng số học.

- Timing dùng đồng hồ CPU, gồm swap, từ trước clear đến sau poll. Workload riêng đếm tia và công việc qua GLSL/SSBO.
- Profile dùng [ba cặp query](../../benchmarks/common/gpu.hpp) `gl_command_v1`, cùng ranh giới như mã sinh B0/B1. Sau setup, đặt mốc sát `glDrawElements`, `glDispatchCompute` toàn ảnh trước barrier, `glDrawArrays` trong ba hàm tương ứng. CPU đo cả hàm nên có thể gồm thao tác phát query. Không suy tốc độ từ các khoảng này hoặc cộng chúng với thời gian CPU.
- Bản phát triển kế thừa cách đo. Để cô lập điều khiển bước sau này, thu lại A và B trên cùng build phát triển có hỗ trợ hai cấu hình. Không tái dùng lượt A cũ; ghi target, build và cờ của từng lượt. DP5(4) thích nghi, dừng sớm và LOD vẫn chưa triển khai.

<a id="protocol"></a>

## 4. Giao thức kiểm định

[`configs/b2.json`][config] quy định bước chính, giới hạn và năm ca giao. [`configs/rays.json`][rays] quy định ba đoạn không có giao. Mỗi mức bước chạy ba tia theo thứ tự dưới đây, sau đó chạy các ca sự kiện riêng.

| Tia | Gốc theo $r_s$ | Hướng cục bộ | Đoạn λ | Số mốc | Nghiệm kiểm tra |
|---|---|---|---|---:|---|
| `radial` | (5, 0, 0) | (−1, 0, 0) | [0, 1] | 33 | $r=5-\lambda$, $T=\lambda+\ln(4/(4-\lambda))$ |
| `circle` | (1.5, 0, 0) | (0, 1, 0) | [0, 1] | 33 | $r=1.5$, $T=3\lambda$, $\phi=2\lambda/\sqrt{3}$ |
| `inclined` | (5, 0, 0) | (−0.8, 0.48, 0.36) | [0, 8] | 17 | DOP853 FP64, tự kiểm tra tại 4.097 điểm |

**Nghiệm tham chiếu R0.** [`integrate()`][reference] dùng [`scipy.integrate.solve_ivp`, mục `method` và `t_eval`][scipy] để giải hệ Cartesian FP64 độc lập với RHS tọa độ cầu trên GPU. Với $L^2=\lVert\mathbf x_0\times\mathbf u_0\rVert^2$ và $r=\lVert\mathbf x\rVert$,

$$
\dot{\mathbf x}=\mathbf u,\qquad
\dot{\mathbf u}=-\frac{3L^2}{2r^5}\mathbf x,\qquad
\dot T=\frac{r}{r-1}.
$$

Hai cấu hình `(rtol, atol, max_step)` của [`R0-sketch-1`][protocol] là `tight = (3e-14, 3e-15, 1/32)` và `control = (1e-12, 1e-13, 1/8)`. Trong `reference.csv`, chênh XYZ lớn nhất giữa hai nghiệm là `1.142e-12` $r_s$ trên `circle`, dưới giới hạn `1e-10` $r_s$. Đây là phép kiểm độ nhạy của nghiệm tham chiếu.

**Cùng mốc λ.** Cả $1/32$ và $1/64$ biểu diễn chính xác trong FP32 và chia hết khoảng cách giữa các mốc. [`read_steps()` và `checkpoints()`][checkpoints] kiểm toàn bộ trace rồi lấy trực tiếp các bước GPU. Với `inclined`, hai mốc liên tiếp cách nhau $0.5$, tương ứng 16 hoặc 32 bước. Mỗi tia bắt đầu tại $\lambda=0$, mang `reason=running` trước mốc cuối và `reason=end` tại đích. Không nội suy trạng thái GPU để chấm 83 mốc.

<a id="trajectory"></a>

## 5. Kết quả quỹ đạo và lựa chọn h

### 5.1. Sai số theo tia

[`compare()`][compare] tính `max_xyz` bằng cực đại của $\lVert\mathbf x_{\mathrm{GPU}}-\mathbf x_{\mathrm{R0}}\rVert_2$ trên các mốc chung. `max_angle` là chênh lệch tuyệt đối lớn nhất giữa hai góc đổi hướng, mỗi góc tính từ tiếp tuyến ban đầu đến tiếp tuyến tại λ. Đây là góc trên đoạn hữu hạn. Hai ngưỡng tương ứng là $5\times10^{-4}\,r_s$ và $5\times10^{-4}$ rad.

Nguồn số liệu là `solvers.csv`, `convergence.csv` và `errors.csv` của phiên ở §7. Các bảng làm tròn sai số đến bốn chữ số có nghĩa. Bộ đánh giá dùng giá trị trước khi làm tròn.

| Tia | Bước | Mốc | `accepted` | `rhs` | `max_xyz` ($r_s$) | `max_angle` (rad) | `max_exact` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `radial` | 1/32 | 33 | 32 | 192 | 2.186e-07 | 0 | 1.589e-07 |
| `circle` | 1/32 | 33 | 32 | 192 | 5.096e-07 | 3.025e-07 | 3.369e-07 |
| `inclined` | 1/32 | 17 | 256 | 1536 | 9.105e-06 | 2.838e-06 | — |
| `radial` | 1/64 | 33 | 64 | 384 | 2.186e-07 | 0 | 4.078e-07 |
| `circle` | 1/64 | 33 | 64 | 384 | 6.873e-07 | 4.217e-07 | 4.561e-07 |
| `inclined` | 1/64 | 17 | 512 | 3072 | 4.856e-06 | 9.939e-07 | — |

**Cả sáu nhóm đều đạt.** Sai số vị trí lớn nhất nằm trên `inclined` tại $\lambda=8$ với $h=1/32$ và tại $\lambda=6.5$ với $h=1/64$. Trên `radial`, `max_angle` bằng 0 dù `max_xyz` khác 0. Góc đổi hướng và độ chính xác vị trí kiểm tra hai tính chất riêng.

### 5.2. Điều kiện đầu và đại lượng bảo toàn

[`spatial_invariants()` và `stability()`][invariants] tính lại từ trạng thái GPU

$$
N=-f\dot T^2+\dot r^2/f+r^2A,\quad E=f\dot T,\quad
L_z=r^2\sin^2\theta\,\dot\phi,\quad L=r^2\sqrt A.
$$

`max_N` là cực đại của $\lvert N\rvert$. Với $X\in\{E,L_z,L\}$, độ trôi là $\max_\lambda\lvert X(\lambda)-X(0)\rvert$. Bảng lấy giá trị lớn nhất theo cột trong `solvers.csv` tại mỗi mức bước, với ngưỡng từ [`protocol.json`][protocol].

| Chỉ số | $1/32$ | $1/64$ | Giới hạn |
|---|---:|---:|---:|
| `abs_N0` | 3.691e-07 | 3.691e-07 | 2e-5 |
| `abs_E0_minus_1` | 7.947e-08 | 7.947e-08 | 2e-5 |
| `initial_state` | 2.384e-07 | 2.384e-07 | 5e-5 |
| `max_exact` | 3.369e-07 | 4.561e-07 | 5e-5 |
| `max_N` | 2.922e-06 | 3.339e-06 | 5e-4 |
| `max_dE` | 3.621e-07 | 9.049e-07 | 5e-4 |
| `max_dLz` | 4.277e-06 | 2.300e-06 | 5e-4 |
| `max_dL` | 5.339e-06 | 1.837e-06 | 5e-4 |

`initial_state` kiểm cả tám biến ở gốc của ba tia. `max_exact` chỉ áp dụng cho `radial` và `circle` có nghiệm giải tích trên cả đoạn. Dấu gạch ngang ở `inclined` biểu thị chỉ số không áp dụng. `errors.csv` vẫn lưu sai số từng biến ở mọi mốc, kể cả $T$ của `inclined` sau gốc. Giao thức chưa đặt ngưỡng riêng cho đại lượng này.

### 5.3. Quyết định khóa bước

[`evaluate()`][evaluate] chỉ tạo `b2_lock.json` khi cả hai mức bước đạt mọi tiêu chí quỹ đạo và sự kiện. Ở phiên này, giảm bước một nửa làm giảm sai số XYZ lớn nhất của `inclined`, giữ nguyên giá trị của `radial` và tăng nhẹ giá trị của `circle`. Hai mức FP32 chưa đủ để xác nhận bậc hội tụ thực nghiệm bằng 5.

**Chọn $h=1/32$.** Trên ba đoạn chuẩn, mức này cần 320 bước và 1.920 lần gọi RHS, so với 640 bước và 3.840 lần gọi RHS ở $1/64$. Cả hai có `rejected = 0`. Tỷ lệ số lần gọi RHS không xác định tỷ lệ thời gian chạy. `b2_lock.json` lưu quyết định cùng định danh phép đo. Giá trị mặc định của renderer nằm trong [`gpu_geodesic::Settings`][layout].

<a id="events"></a>

## 6. Phát hiện giao đầu và kết quả sự kiện

[`initialEvent()` và `firstEvent()`][event] kiểm biên hướng vào hoặc ra và việc gốc tia nằm trong cầu, sau đó tìm giao sớm nhất trên từng đoạn đã nhận. `captureRadius = 1.0625` và `escapeRadius = 40` là hai biên tính toán. Chân trời Schwarzschild ở $r=1$.

- [`checkDisk()`][disk] tìm vị trí $\phi=k\pi$ trên phần bước $(0,1]$ bằng nội suy Hermite bậc ba và chia đôi khoảng. Giao phải nằm trong vành đĩa. Điểm phát tia và tia đồng phẳng được loại khỏi phép kiểm này.
- [`travelBound()` và `sphereEntry()`][sphere] loại nhanh cầu ở xa, rồi tìm cực tiểu khoảng cách và điểm vào. Một tia có thể đi xuyên cầu dù cả hai đầu bước đều ở ngoài.
- Khi các giao có cùng phần bước, thứ tự ưu tiên là biên bán kính, đĩa, rồi ID cầu tăng dần. Với cấu hình A, shader giữ nguyên loại giao, ID, màu và `event_lambda` của giao đầu. Tia tiếp tục đến biên an toàn, đích trace, giới hạn bước hoặc lỗi số.

[`event_reference()`][eventref] dùng nghiệm radial cho hai biên, nghiệm giao đường thẳng với cầu cho hai ca vật thể và [`scipy.optimize.brentq`][brent] để tìm $y(\lambda)=0$ trên nghiệm Cartesian DOP853 của ca đĩa. Bộ đánh giá chỉ so λ khi loại giao và ID khớp. Giới hạn là $\lvert\Delta\lambda\rvert\le5\times10^{-4}$.

| Ca | `event` | `object` | λ tham chiếu | Sai số λ ở $1/32$ | Sai số λ ở $1/64$ | `stop` / `stop_lambda` |
|---|---|---:|---:|---:|---:|---|
| `capture` | `capture` | -1 | 3.9375 | 7.153e-07 | 0 | `capture` / 3.9375 |
| `escape` | `escape` | -1 | 1.0 | 1.907e-06 | 1.907e-06 | `escape` / 1.0 |
| `sphere_hit` | `object` | 1 | 0.505 | 1.240e-07 | 6.437e-08 | `end` / 1.0 |
| `sphere_miss` | `miss` | -1 | — | — | — | `end` / 1.0 |
| `disk` | `disk` | -1 | 0.102548163498 | 3.839e-09 | 3.839e-09 | `end` / 1.0 |

**Cả 10 dòng của `events.csv` đều đạt.** Hai mức cho cùng nhãn, ID và điểm dừng. Sai số λ lớn nhất là `1.907e-06` ở `escape`. Với `sphere_miss`, không có giao để tính sai số λ. Giá trị `-1` trong cột `object` nghĩa là không có ID cầu.

**Ví dụ `sphere_hit` ở $h=1/32$.** Tia đi theo $x=5+\lambda$. Hai cầu bán kính $0.003$ có tâm tại $x=5.522$ (ID 0) và $x=5.508$ (ID 1). Tia đi vào cầu 1 tại $\lambda=0.505$, sau đó vào cầu 0 tại $\lambda=0.519$. Cả hai lần vào nằm trong đoạn $[0.5,0.53125]$. Trong `steps.csv`, GPU ghi giao ID 1 tại `event_lambda = 0.504999876` ở dòng có `lambda = 0.53125` và giữ giao đó đến `stop_lambda = 1`. Ví dụ này cho thấy vì sao cần so thời điểm giao riêng với thời điểm dừng.

<a id="reproduce"></a>

## 7. Truy vết và tái lập

### 7.1. Phiên đã đo

| Trường | Giá trị từ `manifest.json`, `startup.txt` và `b2_lock.json` |
|---|---|
| `checkout_sha` | [`d0bbeef6a4056d5a28b78407c6a4d7947efa6703`][revision], `dirty_paths=[]` |
| `session_id` / `analysis_id` | `b2-a-d0bbeef` / `verified` |
| Thời điểm thu | 29/12/2026, 09:07:37 UTC |
| Máy và build | Windows x64 `10.0.26300`, Intel Core i7-12700, `MSVC-Release` |
| GPU và driver | Intel UHD Graphics 770, OpenGL 4.3.0, `32.0.101.7092` |
| Phân tích | Python 3.12.13, NumPy 2.3.5, SciPy 1.17.0 |
| Nguồn và giao thức | `source=gpu`, `blackhole-evaluation.b2.v1`, `R0-sketch-1` |
| `capture_id` | `faec6c3bdd7d4db1b934465d42235890` |
| `index_sha256` | `508a74c64db30a7960494902c707e5e7aeb0744f6469463e696f35ac0830f7f4` |

[Adapter thu và xác minh][capture] lưu EXE, DLL, cấu hình và shader đã nạp. [`b2_trace()`][provenance] đối chiếu bản sao đầu vào với manifest gốc. Phiên này có **1.738 dòng dữ liệu** trong `steps.csv`, gồm 16 trạng thái ban đầu và 1.722 bước nhận trên cả ba tia lẫn năm ca sự kiện ở hai mức bước. Chỉ 166 dòng trạng thái đi vào bảng so quỹ đạo.

| Đường dẫn tính từ gốc repo | Bằng chứng |
|---|---|
| `benchmarks/results/b2-a-d0bbeef/raw/B2/` | `cases.txt`, `startup.txt`, `loaded.comp`, `steps.csv` và manifest lượt GPU |
| `src/blackhole-evaluation/inputs/b2-a-d0bbeef/verified/b2/` | `experiment.json` và bản sao `steps.csv` |
| `src/blackhole-evaluation/results/b2-a-d0bbeef/verified/b2/` | `dashboard.html`, `manifest.json`, `reference.csv`, `checkpoints.csv` của R0, `checkpoints_h.csv` và `checkpoints_half.csv` của GPU, các bảng sai số và `b2_lock.json` |
| `src/blackhole-evaluation/results/b2-verified-d0bbeef/` | Báo cáo `batch` và bản tính lại của phiên đã chọn |

Các thư mục dữ liệu được [`.gitignore`][ignore] loại khỏi Git. Khi lập tài liệu, việc phân tích lại từ raw đã tái tạo đúng SHA-256 của **8 tệp CSV và `b2_lock.json`** trong `manifest.json`. Đây là kiểm tra khả năng tái lập phép phân tích trên cùng lần thu.

### 7.2. Chạy lại

Chỉ trong checkout riêng tại [SHA gốc của phiên][revision], với đủ archive và hồ sơ nguyên vẹn, dùng môi trường Python theo [`requirements.txt`][deps] và chạy từ thư mục gốc. Lệnh này tạo báo cáo mới từ raw đã lưu.

```powershell
python src/blackhole-evaluation/blackhole_evaluation.py b2 --variant B2 --experiment "inputs/b2-a-d0bbeef/verified/b2/experiment.json"
```

Để thu phiên GPU **mới**, dùng checkout đã tách target B2 (không dùng checkout lịch sử ở trên), Visual Studio 2026 x64, CMake 4.2+, `VCPKG_ROOT` và driver hỗ trợ OpenGL 4.3. Mỗi lần thu cần một ID mới.

```powershell
$build = 'build/b2-release'
$id = 'b2-' + [guid]::NewGuid().ToString('N')
$session = "benchmarks/results/$id"
cmake --preset msvc-vs2026 -B $build
if ($LASTEXITCODE) { throw 'Configure' }
cmake --build $build --config Release --target BlackHole3D_fixed_step_dp5
if ($LASTEXITCODE) { throw 'Build BlackHole3D_fixed_step_dp5' }
python benchmarks/b0_b1/generate.py --check
if ($LASTEXITCODE) { throw 'Snapshot B0/B1' }
python benchmarks/b2/check_snapshot.py --check
if ($LASTEXITCODE) { throw 'Snapshot B2' }
python benchmarks/run.py b2 --session $session --build $build
if ($LASTEXITCODE) { throw "Xem $session/raw/B2" }
python benchmarks/run.py b2-analyze --session $session --analysis-id first
if ($LASTEXITCODE -notin 0,1) { throw "Xem $session/derived/first" }
$report = "src/blackhole-evaluation/results/$id/first/b2"
Import-Csv -LiteralPath "$report/convergence.csv"
Import-Csv -LiteralPath "$report/events.csv"
```

`b2-analyze` trả mã 0 khi đạt, 1 khi có số đo hợp lệ nhưng vượt ngưỡng và 2 khi hồ sơ không hợp lệ. Xem thêm [quy trình Windows][run], [Data Protocol B2][data] và [các kiểm thử B2][tests].

**Phạm vi kết luận.** Phiên này xác nhận các tiêu chí số và phân loại giao trên bộ ca đã nêu. Thời gian CPU/GPU, FPS, P99, sai số toàn ảnh, tác động riêng của Early Termination, Adaptive Geodesic Marching và LOD đều **chưa đo** trong phiên này.

[revision]: https://github.com/quocthaile/black_hole/commit/d0bbeef6a4056d5a28b78407c6a4d7947efa6703
[requirements]: ../architecture/AGENT_REQUIREMENTS.md#L205-L246
[grid]: ../../src/fixed_step_dp5/black_hole.cpp#L493-L656
[euler]: ../../src/cpu_hotpath/geodesic.comp#L44-L150
[init]: ../../src/fixed_step_dp5/geodesic.comp#L55-L118
[rhs]: ../../src/fixed_step_dp5/geodesic.comp#L123-L154
[dp5]: ../../src/fixed_step_dp5/geodesic.comp#L157-L239
[chart]: ../../src/fixed_step_dp5/geodesic.comp#L241-L268
[disk]: ../../src/fixed_step_dp5/geodesic.comp#L273-L320
[sphere]: ../../src/fixed_step_dp5/geodesic.comp#L325-L392
[event]: ../../src/fixed_step_dp5/geodesic.comp#L396-L430
[march]: ../../src/fixed_step_dp5/geodesic.comp#L467-L569
[layout]: ../../src/fixed_step_dp5/black_hole.cpp#L186-L328
[readback]: ../../src/fixed_step_dp5/black_hole.cpp#L374-L402
[dispatch]: ../../src/fixed_step_dp5/black_hole.cpp#L838-L930
[trace]: ../../src/fixed_step_dp5/black_hole.cpp#L932-L982
[config]: ../../src/blackhole-evaluation/configs/b2.json
[rays]: ../../src/blackhole-evaluation/configs/rays.json
[protocol]: ../../src/blackhole-evaluation/configs/protocol.json
[reference]: ../../src/blackhole-evaluation/core/reference.py#L11-L41
[invariants]: ../../src/blackhole-evaluation/core/reference.py#L81-L119
[compare]: ../../src/blackhole-evaluation/core/compare.py#L9-L55
[checkpoints]: ../../src/blackhole-evaluation/core/b2.py#L39-L96
[eventref]: ../../src/blackhole-evaluation/core/b2.py#L99-L140
[evaluate]: ../../src/blackhole-evaluation/core/b2.py#L143-L186
[capture]: ../../benchmarks/b2/capture.py
[provenance]: ../../src/blackhole-evaluation/core/provenance.py
[ignore]: ../../.gitignore
[deps]: ../../src/blackhole-evaluation/requirements.txt
[run]: ../../src/blackhole-evaluation/README.md#b2
[data]: ../../src/blackhole-evaluation/DU_LIEU.md#b2
[tests]: ../../src/blackhole-evaluation/tests/test_b2.py#L20-L177
[metric]: https://www.damtp.cam.ac.uk/user/tong/gr/grhtml/S6.html
[paper]: https://doi.org/10.1016/0771-050X%2880%2990013-3
[gl]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf
[scipy]: https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.integrate.solve_ivp.html
[brent]: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.brentq.html
