# B1 hiện hành và nguyên mẫu DP5 lịch sử

**Phạm vi.** Theo [bảng B0–B3](../../README.md#versions), B1 hiện hành là **CPU Hot Path Optimization** và giữ Forward Euler. Nhánh thử nghiệm từng dùng tên B1 cho DP5; nay hướng phát triển đó thuộc B2 · Corrected Fixed-step DP5. Các công thức DP5 dưới đây không mô tả renderer B1 hiện tại. Xem [B-02, H-01, H-03, H-05](../architecture/AGENT_REQUIREMENTS.md).

## 1. Điểm xuất phát

| Phiên bản | Mã đã có | Cách sử dụng |
|---|---|---|
| B0 | `BlackHole3D_baseline` với source trong `src/baseline/` | Giữ nguyên để so sánh lịch sử. |
| B1 | `BlackHole3D_cpu_hotpath` với source trong `src/cpu_hotpath/` | Giữ nguyên để tách ảnh hưởng tối ưu CPU. |

Target phát triển `BlackHole3D` không phải mốc đối chứng. Ở [d1965d0][base] mã của nó trùng B1 sau chuẩn hóa CRLF/LF.

**Nguồn gốc nghiệm tham chiếu.** [Nguyên mẫu DP5 tại d0861d4][old] dùng [`b1_reference.py`, dòng 14–63][reference] để giải Cartesian FP64 bằng DOP853. [blackhole-evaluation](../../src/blackhole-evaluation/README.md) cung cấp nghiệm hiện hành, không phải phiên bản mô phỏng.

B1 gọi [`rk4Step()`][euler] với một lần `geodesicRHS()` mỗi bước, tức Forward Euler. [`initGrid()`, `gridChanged()` và `generateGrid()`][grid] giữ lại dữ liệu grid giữa các frame. [Bản DP5 cũ][oldgrid] tạo lại cả vertex lẫn index trong `generateGrid()` mỗi frame. Vì vậy, giữ vòng lặp và phần grid của B1 khi chuyển phần tính tia. Chép đè toàn bộ `src/black_hole.cpp` từ bản thử nghiệm sẽ làm mất tối ưu này.

Bộ M0 trong [bản lưu trước khi dọn][m0] đo `MsBetweenPresents` bằng PresentMon. `verify_baseline.py` kiểm tra cả 7 tệp B0 và 3 shader development, nên việc sửa shader để làm B2 cũng làm thay đổi kết quả kiểm tra. Dùng [lệnh kiểm tra các snapshot](../../README.md#checking-b0-and-b1) sau khi gỡ M0.

## 2. Từ pixel đến trạng thái ban đầu

Luồng dưới đây mô tả **bản DP5 thử nghiệm**.

```mermaid
flowchart TD
    A["Camera và scene trong hệ SI"] --> B["Đóng gói UBO theo r_s"]
    B --> C["pixelDirection()"]
    C --> D["initRay()"]
    R["Trace với hướng cho trước"] --> D
    D --> E{"initialEvent() hoặc lỗi"}
    E -->|"Tiếp tục"| F["dp5Step()"]
    F -->|"Bước hợp lệ"| G{"firstEvent()"}
    G -->|"Chưa gặp và còn bước"| F
    G -->|"Gặp hoặc hết bước"| H["Trạng thái cuối"]
    F -->|"Lỗi"| H
    E -->|"Dừng ngay"| H
    H --> I["Render qua shade()"]
    H --> J["Trace qua History và writeTrace()"]
```

**Đơn vị.** [`BlackHole`][mass] tính $r_s=2GM/c^2$ theo mét. [`uploadCameraUBO()`, `uploadDiskUBO()` và `uploadObjectsUBO()`][upload] giữ grid theo mét, đưa gốc tọa độ về `SagA.position` rồi chia các độ dài vật lý cho `SagA.r_s` đúng một lần. Hai bán kính đĩa `2.2` và `5.2`, dữ liệu `ray` trong tệp test và các tham số sau đã được chuẩn hóa.

| [`gpu_geodesic::Settings`][blocks] | Mặc định thử nghiệm | Ý nghĩa |
|---|---:|---|
| `h` | $1/512$ | Bước affine cố định |
| `captureRadius` | $1.0625$ | Ngưỡng dừng khi đi vào |
| `escapeRadius` | $40$ | Ngưỡng dừng khi đi ra |
| `maxSteps` | $65536$ | Giới hạn bước cho mỗi tia |

Trong shader, $T=ct/r_s$, $r=R/r_s$, $\lambda=\lambda_{\rm phys}/r_s$ với quy ước affine của bản thử nghiệm. Dấu chấm là đạo hàm theo $\lambda$. `Ray.q` chứa $(T,r,\theta,\phi)$, `Ray.dq` chứa $(\dot T,\dot r,\dot\theta,\dot\phi)$. $\lambda$ xác định vị trí lấy mẫu, nằm ngoài 8 thành phần trạng thái. Trục cực là $+z$, $\phi$ đo từ $+x$ về $+y$, đĩa nằm trên $y=0$.

[`pixelDirection()`][pixel] lấy tâm pixel $(i,j)$ của ảnh compute $W\times H$, gốc dưới trái. Với $a=W/H$ và $b=\tan(\mathrm{FOV}_y/2)$,

$$
u=\left(\frac{2(i+1/2)}{W}-1\right)ab,\qquad
v=\left(\frac{2(j+1/2)}{H}-1\right)b.
$$

Hướng trước khi chuẩn hóa là `camForward + u * camRight + v * camUp`. B1 định nghĩa $v$ ngược dấu rồi trừ `v * camUp`, nên hai cách cho cùng chiều dọc. [`initRay()`][init] chuẩn hóa hướng, tính $\rho=\sqrt{x^2+y^2}$, $\theta=\operatorname{atan2}(\rho,z)$ và $\phi=\operatorname{atan2}(y,x)$, có xử lý riêng khi mẫu bằng 0. Với $\mathbf x$ là vị trí tương đối,

$$
\mathbf e_r=\mathbf x/r,\qquad
\mathbf e_\phi=(-y,x,0)/\rho,\qquad
\mathbf e_\theta=\mathbf e_\phi\times\mathbf e_r.
$$

Đặt $n_i=\mathbf{dir}\cdot\mathbf e_i$ cho hướng đơn vị trong hệ trực chuẩn của quan sát viên tĩnh. Với $f=(r-1)/r$, chọn nhánh thời gian dương và thang affine $E_0=1$,

$$
y_0=\left(0,r,\theta,\phi,\frac1f,n_r,\frac{n_\theta}{r\sqrt f},
\frac{n_\phi}{r\sin\theta\sqrt f}\right).
$$

Đặt $A=\dot\theta^2+\sin^2\theta\,\dot\phi^2$ và $Q=\dot r^2/f+r^2 A$. Tại điểm đầu $Q_0=(n_r^2+n_\theta^2+n_\phi^2)/f=1/f$. Điều kiện null cho $\dot T_0=\sqrt{Q_0/f}=1/f$. B1 đang dùng $\sqrt{Q_0}$ trong [`dt_dL`][b1init] với cách chiếu hướng khác. Khi chuyển sang B2 phải sửa đồng bộ cả khởi tạo đạo hàm góc, thời gian và đơn vị.

## 3. Phương trình và bước DP5

[`geodesicRHS()`][rhs] tính $F(y)=(\dot T,\dot r,\dot\theta,\dot\phi,F_T,F_r,F_\theta,F_\phi)$ tại **trạng thái của từng stage**. Bốn gia tốc là

$$
\begin{aligned}
F_T &= -\frac{\dot T\dot r}{r^2 f},\\
F_r &= -\frac{f\dot T^2}{2r^2}+\frac{\dot r^2}{2r^2 f}+(r-1)A,\\
F_\theta &= -\frac{2\dot r\dot\theta}{r}+\sin\theta\cos\theta\,\dot\phi^2,\\
F_\phi &= -\frac{2\dot r\dot\phi}{r}-2\cot\theta\,\dot\theta\dot\phi.
\end{aligned}
$$

Hệ số góc trong $F_r$ là $rf=r-1$. Tại quỹ đạo tròn $r=1.5$, nếu chỉ thay hệ số này bằng $r$ thì $F_r$ sẽ khác 0. Bản thử nghiệm tích phân độc lập cả tám thành phần, giữ $\phi$ liên tục và tính lại $E,L_z,L$ từ trạng thái để kiểm tra sai số.

[`addSlope()`, `offsetState()` và `dp5Step()`][dp] dùng $k_i=F(y_n+h\sum_{j<i}a_{ij}k_j)$, $y_{n+1}=y_n+h\sum_i b_i k_i$. Mỗi hàng bắt đầu từ cùng $y_n$. Các $k_i$ là đạo hàm, chỉ nhân $h$ một lần khi tạo trạng thái.

| Hàng | $k_1$ | $k_2$ | $k_3$ | $k_4$ | $k_5$ | $k_6$ |
|---|---:|---:|---:|---:|---:|---:|
| $k_1$ | 0 | 0 | 0 | 0 | 0 | 0 |
| $k_2$ | 1/5 | 0 | 0 | 0 | 0 | 0 |
| $k_3$ | 3/40 | 9/40 | 0 | 0 | 0 | 0 |
| $k_4$ | 44/45 | −56/15 | 32/9 | 0 | 0 | 0 |
| $k_5$ | 19372/6561 | −25360/2187 | 64448/6561 | −212/729 | 0 | 0 |
| $k_6$ | 9017/3168 | −355/33 | 46732/5247 | 49/176 | −5103/18656 | 0 |
| $b_i$ bậc 5 | 35/384 | 0 | 500/1113 | 125/192 | −2187/6784 | 11/84 |

Một bước DP5 hoàn chỉnh dùng **6 lần gọi RHS**. `stage = 7` kiểm tra tổ hợp cuối. Bản này chỉ dùng công thức bậc 5 của cặp Dormand–Prince 5(4). Ước lượng sai số nhúng, điều chỉnh $h$ và chấp nhận hoặc từ chối bước theo tolerance thuộc B3 dự kiến.

**Ví dụ `tangent5`.** Với $\mathbf x=(5,0,0)$, $\mathbf{dir}=(0,1,0)$ và $h=1/32$, ta có $f=4/5$, $\dot T_0=5/4$, $\dot r_0=\dot\theta_0=0$, $\dot\phi_0=1/\sqrt{20}$. Suy ra $F_r=-0.025+4/20=0.175$. Ở stage 2, $\dot r=(h/5)F_r=0.00109375$. Đây là giá trị lý thuyết để kiểm tra dấu và hệ số trước khi so sánh toàn quỹ đạo.

## 4. Event, giao diện GPU và trace

[`initialEvent()` và `firstEvent()`][event] kiểm tra điểm đầu rồi chọn giao cắt có phần bước $s$ nhỏ nhất. [`march()`][march] chỉ chấp nhận trạng thái hợp lệ.

- `CAPTURE` khi $r\leq r_{\rm capture}$ và $\dot r<0$. `ESCAPE` khi $r\geq r_{\rm escape}$ và $\dot r>0$. Đây là hai ngưỡng tính toán. Chân trời Schwarzschild ở $r=1$.
- `checkDisk()` tìm $\phi=m\pi$ trên $(0,1]$ rồi kiểm tra $\sqrt{x^2+z^2}$ tại giao điểm. `sphereEntry()` tìm cực tiểu khoảng cách trên bốn khoảng con và tìm điểm vào hình cầu. Khi cùng $s$, ưu tiên biên bán kính, đĩa, rồi thứ tự vật thể. Đây là thuật toán tìm giao cắt của bản thử nghiệm. Cần kiểm tra riêng tiếp xúc tiếp tuyến và trường hợp nhiều giao cắt trong một bước.
- Nội suy Hermite bậc ba dùng hai đầu bước. Nội suy vận tốc tại event cần thêm một RHS tại điểm cuối. Không dùng trạng thái nội suy để bắt đầu bước tiếp theo.
- `BUDGET` là hết số bước. `BAD_DIRECTION`, `HORIZON`, `POLE`, `NONFINITE` và `ANGULAR_STEP` là các trạng thái lỗi riêng. Nếu lỗi trong bước, giữ trạng thái hợp lệ trước bước và ghi stage lỗi. Ngưỡng chặn cực là `POLE_MARGIN = 1e-4`, ngưỡng bước góc là $|\Delta\phi|\ge\pi$.

**Cần chuyển C++ và GLSL cùng nhau.** Đối chiếu [các block phía CPU][blocks] với [khai báo GLSL][layout]. `createBlock()` kiểm tra kích thước và binding sau khi link.

| Dữ liệu thử nghiệm | Binding | Kích thước | Lưu ý khi đưa sang B2 |
|---|---:|---:|---|
| `CameraBlock` / `Camera` | 1 | 96 byte | `std140`, bốn `vec4`, FOV, aspect, thông số bước, ngưỡng và `traceMode` |
| `DiskBlock` / `Disk` | 2 | 16 byte | Hai bán kính theo $r_s$ và padding |
| `ObjectsBlock` / `Objects` | 3 | 528 byte | Tối đa 16 hình cầu. Tách `isBlackHole` khỏi kiểm tra hình cầu, vẫn giữ lỗ đen trong grid |
| `TraceRecord` / `History` | 4 | 96 byte mỗi mẫu | `std430`, cấp `maxSteps + 1` bản ghi cho một tia khi trace |

[`dispatchCompute()`][dispatch] dùng workgroup $16\times16$ ở bản thử nghiệm. Với ảnh $200\times150$, dispatch $13\times10$ nhóm và chặn pixel ngoài `imageSize(outImage)`. Render dùng `imageStore` rồi `glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT)` trước khi quad đọc texture. Trace chỉ dispatch một nhóm, một invocation ghi lịch sử. [`writeTrace()`][write] gọi `glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT)` trước `glGetBufferSubData`. Tách phần đọc ngược và ghi CSV khỏi phép đo hiệu năng.

[`trace()`][trace] xuất `case,steps,fraction,lambda`, tám thành phần trạng thái, `x,y,z`, số RHS, `reason,object,stage` và bốn gia tốc ban đầu. Với bước cố định,

$$
\lambda=(\mathrm{steps}+\mathrm{fraction})\,h.
$$

`steps` đếm các bước trọn vẹn trước phần bước cuối. `rhs_steps` tính các lần đánh giá của ứng viên hợp lệ, kể cả bước chứa event. `rhs_failed`, `rhs_event`, `rhs_diag` lần lượt đếm chi phí bước lỗi, nội suy tại event và chẩn đoán. Đây là các bộ đếm tích lũy. Dùng dòng cuối của mỗi tia để tính tổng.

## 5. Kiểm định khi tích hợp lại

Dùng cùng điều kiện đầu, cùng chuẩn hóa và cùng $\lambda$ khi đối chiếu. [Các ca gốc][cases] gồm cả tia chỉ định trực tiếp và pixel camera. Ba cách sau kiểm tra các loại sai số khác nhau.

| Phương pháp | Dữ liệu đối chiếu | Đại lượng kiểm tra |
|---|---|---|
| Analytical solution | [`radial` và `circle`][analytic] trên $0\le\lambda\le1$ | `radial` có $r=5-\lambda$, $T=\lambda+\ln(4/(4-\lambda))$. `circle` có $r=1.5$, $T=3\lambda$, $\phi=2\lambda/\sqrt3$. Cả hai có $F_r(0)=0$. |
| Numerical reference | [`reference()`][reference] tích phân Cartesian bằng DOP853 FP64, dùng dense output tại $\lambda$ của trace | So sánh xyz, 8 thành phần và góc lệch. So sánh $\phi$ theo modulo $2\pi$. Đối chiếu hai cấu hình tham chiếu trước khi dùng. |
| Physical invariants | [`invariants()`][inv] tính lại từ từng dòng trace hợp lệ | Báo $\lvert N\rvert$, $\lvert N-N_0\rvert$, $\lvert E-E_0\rvert$, $\lvert L_z-L_{z0}\rvert$, $\lvert L-L_0\rvert$. Kiểm tra riêng trạng thái ban đầu vì drift nhỏ vẫn có thể đi kèm sai số khởi tạo. |

$$
N=-f\dot T^2+\dot r^2/f+r^2 A,\quad E=f\dot T,\quad
L_z=r^2\sin^2\theta\,\dot\phi,\quad L=r^2\sqrt A.
$$

Nghiệm chuẩn lấy $\mathbf v_0=\mathbf n_{\rm radial}+(\mathbf n-\mathbf n_{\rm radial})/\sqrt{f_0}$ với $\mathbf n$ là hướng đơn vị, $\mathbf n_{\rm radial}=(\mathbf n\cdot\mathbf e_r)\mathbf e_r$. Đặt $L^2=\lVert\mathbf x_0\times\mathbf v_0\rVert^2$. Hệ Cartesian chuẩn hóa của nghiệm chuẩn dùng $\mathbf x''=-3L^2\mathbf x/(2r^5)$ và $T'=r/(r-1)$. Hai cấu hình `(rtol, atol, max_step)` là `(3e-14, 3e-15, 1/32)` và `(1e-12, 1e-13, 1/8)`. [`fixed_dp5()`][control] là phép kiểm tra DP5 riêng trên CPU FP64.

[`convergence()`][conv] dùng tia `inclined` từ $(5,0,0)$ theo $(-0.8,0.48,0.36)$ trên $[0,8]$, giảm $h$ từ $1/2$ đến $1/512$. Lấy $e_h$ là sai số Euclid vị trí lớn nhất trên lưới chung $\lambda=0,0.5,\ldots,8$. Tính $p=\log_2(e_h/e_{h/2})$ khi cả hai sai số còn trên mức nhiễu. Báo riêng FP64 và FP32. Đối với event, kiểm tra loại, object index, vị trí và $\lambda$ dừng.

**Giới hạn dữ liệu cũ.** [`report.json`][report] ghi 54 ca, trong đó `near_horizon` có $|N_0|\approx5.01436\times10^{-5}$ vượt ngưỡng $2\times10^{-5}$. [Script cũ][xfail] có thể trả exit code 0 khi `unmet_fp32_limits` còn giá trị. Báo cáo ghi `src/b1.hpp` trong khi mã tại `d0861d4` dùng `src/gpu_geodesic.hpp`. SHA-256 của `src/black_hole.cpp` trong báo cáo cũng khác SHA-256 của tệp tại commit này. Cần chạy lại trên đúng commit triển khai B2 trước khi kết luận đạt.

## 6. Thứ tự tích hợp đề xuất trong bản thiết kế

**Cập nhật B2.** [Giao thức hiện hành](../../src/blackhole-evaluation/DU_LIEU.md#b2) và [lệnh chạy](../../src/blackhole-evaluation/README.md#b2) áp dụng cho `BlackHole3D_fixed_step_dp5` trên nhánh B2. Các tham số, layout và cú pháp trace của nguyên mẫu trong các mục trên chỉ áp dụng cho `d0861d4`.

1. Giữ `src/baseline/` và `src/cpu_hotpath/` làm hai mốc. B2 hiện ở `src/fixed_step_dp5/`; `BlackHole3D` dành cho phát triển B3. Giữ cơ chế cache grid, `gridViewProjLocation` và vòng lặp CPU hiện tại.
2. Đồng bộ đơn vị, `CameraBlock`, `DiskBlock`, `ObjectsBlock` và shader. Xem riêng thay đổi kiểu tham số khối lượng `float` sang `double` trong `BlackHole`, giới hạn zoom và việc giữ tâm cố định khi bật `Gravity`. Ghi riêng các thay đổi có thể ảnh hưởng phép so sánh.
3. Chuyển `initRay()`, `geodesicRHS()` và `dp5Step()`. Kiểm tra `tangent5`, `radial`, `circle`, rồi `inclined`. Sau đó kiểm tra event, điều kiện dừng và lỗi stage bằng trace.
4. Chạy lại kiểm định, ghi commit, tham số, driver, sai số và số RHS. Giữ render thường tách khỏi trace. Chỉ đánh giá B3 sau khi xác định miền hoạt động và sai số của B2.

Để đọc lại nguyên bản mà không ghi đè B1, chạy từ thư mục gốc của bản clone có chứa commit thử nghiệm. Chọn thư mục đích chưa tồn tại.

```powershell
git fetch origin research/blackhole-b1-dp5
git worktree add --detach ../black_hole_dp5_reference d0861d43fe4860751b3b2a60f9731867df829f1f
```

Tùy chọn `--trace` và [quy trình kiểm định cũ][run] chỉ áp dụng cho bản DP5 thử nghiệm. B1 hiện tại chưa có các chế độ này.

## Tài liệu đối chiếu

- David Tong, University of Cambridge, [General Relativity, chương 1, phần null geodesics và photon sphere](https://www.damtp.cam.ac.uk/user/tong/gr/grhtml/S1.html).
- J. R. Dormand và P. J. Prince, [A family of embedded Runge-Kutta formulae](https://www.sciencedirect.com/science/article/pii/0771050X80900133), *Journal of Computational and Applied Mathematics* 6(1), 1980, tr. 19–26.
- SciPy, [RK45](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.RK45.html) và [DOP853](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.DOP853.html), phần mô tả thuật toán.
- Khronos OpenGL Wiki, [glMemoryBarrier](https://wikis.khronos.org/opengl/GLAPI/glMemoryBarrier), mục `GL_TEXTURE_FETCH_BARRIER_BIT` và `GL_BUFFER_UPDATE_BARRIER_BIT`.

[base]: https://github.com/quocthaile/black_hole/tree/d1965d089ac594fa4c3d28a0450354c33515624c
[old]: https://github.com/quocthaile/black_hole/tree/d0861d43fe4860751b3b2a60f9731867df829f1f
[m0]: https://github.com/quocthaile/black_hole/tree/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks
[grid]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/src/cpu_hotpath/black_hole.cpp#L274-L407
[b1init]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/src/cpu_hotpath/geodesic.comp#L44-L61
[euler]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/src/cpu_hotpath/geodesic.comp#L83-L110
[oldgrid]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/black_hole.cpp#L262-L347
[mass]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/black_hole.cpp#L141-L176
[upload]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/black_hole.cpp#L563-L625
[blocks]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/gpu_geodesic.hpp#L18-L102
[pixel]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L510-L533
[init]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L51-L113
[rhs]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L115-L148
[dp]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L150-L233
[event]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L235-L402
[march]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L428-L484
[layout]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/shaders/geodesic.comp#L1-L49
[dispatch]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/black_hole.cpp#L536-L561
[write]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/gpu_geodesic.hpp#L175-L211
[trace]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/src/black_hole.cpp#L627-L654
[cases]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/b1/cases.txt
[analytic]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/validate_b1.py#L240-L265
[reference]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/b1_reference.py#L14-L63
[inv]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/b1_reference.py#L120-L143
[control]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/b1_reference.py#L66-L99
[conv]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/validate_b1.py#L293-L362
[report]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/b1/report.json#L1-L24
[xfail]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/validate_b1.py#L390-L426
[run]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/b1/README.md#L11-L49
