# B3 · Tích phân geodesic thích nghi, dừng sớm và LOD theo camera

**Phạm vi:** [H-01 đến H-06, E-01 và E-02](../architecture/AGENT_REQUIREMENTS.md), từ commit [36f4703](https://github.com/quocthaile/black_hole/commit/36f4703dfc7a236496a0fc7409a58ff375661a9e).
Bản phát triển dùng **một** EXE `BlackHole3D`. B0/B1/B2 là đối chứng đã đóng băng; `BlackHole3D_fixed_step_dp5` không phải cấu hình A dùng để đo tốc độ.

[Chạy trên Windows](../benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) · [Hợp đồng dữ liệu](../../src/blackhole-evaluation/DU_LIEU.md) · [Thiết kế B2](B2_design.md) · [Các phép chấm](../../src/blackhole-evaluation/THIET_KE.md)

## 1. Thay đổi nào được phép so sánh?

Khi khởi động, [host C++](../../src/black_hole.cpp) chọn một cấu hình cho cả phiên. CMake sinh [bảng C++](../../src/development_settings.hpp.in) từ [development.json](../../src/blackhole-evaluation/configs/development.json); [bộ đọc Python](../../src/blackhole-evaluation/core/development/config.py) dùng cùng nguồn. Ba bit lần lượt là `adaptiveEnabled`, `earlyTerminationEnabled`, `lodEnabled`. Giữ chuỗi ba ký tự, kể cả số 0 đầu.

| Mã | Cờ | Solver | Dừng sớm | LOD | Đối chứng chỉ thay một yếu tố |
|---|---|---|---|---|---|
| A (mặc định) | `000` | B2 | Tắt | Tắt | Kiểm hồi quy riêng với snapshot B2 |
| B | `100` | B3 | Tắt | Tắt | A → B: thích nghi |
| C | `010` | B2 | Bật | Tắt | A → C: dừng sớm |
| D | `110` | B3 | Bật | Tắt | B → D: dừng sớm; C → D: thích nghi |
| E | `011` | B2 | Bật | Bật | C → E: LOD |
| F | `111` | B3 | Bật | Bật | D → F: LOD; E → F: thích nghi |

A → F chỉ cho hiệu quả tổng hợp. Không có `001` hay `101` trong ma trận, nên không kết luận tác động của LOD khi tắt dừng sớm. Giữ FOV 60°, cửa sổ và framebuffer 800 × 600, Gravity tắt, hai cầu ngoài lỗ đen. Bước cố định mặc định là $1/32$; kiểm thêm $1/64$ trên tia chỉ định. Không thay `b2_lock.json` hay dùng kết quả của một EXE để xác nhận EXE khác.

## 2. Bước thử Dormand–Prince 5(4)

### 2.1. Trạng thái và hệ số

[Shader phát triển](../../shaders/geodesic.comp) giữ cách khởi tạo `initRay`, hệ phương trình `geodesicRHS` và quy ước [tọa độ B2](B2_design.md). Vị trí lấy lỗ đen làm gốc, trục cực $+z$, $r$ tính theo $r_s$, $T=ct/r_s$, góc tính bằng radian. Dấu chấm là đạo hàm theo tham số affine chuẩn hóa $\lambda$. Trạng thái có **tám** thành phần:

$$
y=(T,r,\theta,\phi,\dot T,\dot r,\dot\theta,\dot\phi).
$$

Mỗi tia giữ riêng $\lambda$, bước đề xuất và các bộ đếm. Không đưa $\lambda$ vào chuẩn sai số. Cùng một hàm `dp5Step` tính sáu đạo hàm $k_1,\ldots,k_6$ rồi ghép nghiệm bậc 5 theo [Dormand và Prince (1980)][paper]:

$$
y_5=y_n+h\left(\frac{35}{384}k_1+\frac{500}{1113}k_3+
\frac{125}{192}k_4-\frac{2187}{6784}k_5+\frac{11}{84}k_6\right).
$$

B2 trả về ngay sau khi kiểm tra $y_5$. Riêng B3 tính thêm $k_7=F(y_5)$ và ước lượng $y_5-y_4$. Các trọng số sau bằng **đối dấu** của mảng `RK45.E` trong [SciPy 1.17.0][tableau] (SciPy dùng $y_4-y_5$). Xem thêm [mô tả RK45][rk45].

$$
d=b_5-b_4=\left(\frac{71}{57600},0,-\frac{71}{16695},\frac{71}{1920},
-\frac{17253}{339200},\frac{22}{525},-\frac1{40}\right).
$$

Trong FP32, cộng hai gia số gần nhau vào cùng một $y_n$ lớn rồi trừ hai nghiệm có thể cho 0 dù sai số cục bộ khác 0. Vì $\sum_i d_i=0$, `addDifference` tính trực tiếp

$$
y_5-y_4=h\sum_{i=1}^6 d_i(k_i-k_7).
$$

Đạo hàm không đổi cho hiệu bằng 0. Cách này tránh mất chữ số do trừ hai **trạng thái** gần nhau, không loại bỏ mọi sai số làm tròn của các stage. [Kiểm thử độc lập](../../src/blackhole-evaluation/tests/test_dp54.py) đọc phân số thật từ GLSL, đối chiếu với `RK45.B` và `-RK45.E`, rồi thử bộ đạo hàm có hai nghiệm FP32 làm tròn trùng nhau.

### 2.2. Quyết định nhận và thử lại

`scaledError` dùng `atol`, `rtol` vô hướng chung, nhưng tính thang riêng cho từng thành phần:

$$
s_i=\mathrm{atol}+\mathrm{rtol}\max(|y_{n,i}|,|y_{5,i}|),\qquad
e=\sqrt{\frac{1}{8}\sum_{i=1}^8\left(\frac{y_{5,i}-y_{4,i}}{s_i}\right)^2}.
$$

Tất cả $s_i$ phải hữu hạn, dương. Không nhận trạng thái ngoài miền, NaN/Inf, bước góc không an toàn hay $e>1$. Kiểm tra hình học không thay thế ước lượng sai số nhúng. Ngưỡng $e\le1$ áp dụng **cục bộ**, không phải bảo đảm độ chính xác toàn quỹ đạo.

| Tham số `dp54-v1` | Giá trị | Vai trò |
|---|---:|---|
| `atol`, `rtol` | $10^{-6},10^{-5}$ | Bộ mặc định dùng chung cho B, D, F |
| $h_0$ | $1/32$ | Bước đầu theo $\lambda$ |
| $h_{\min},h_{\max}$ | $1/65536,1/4$ | Giới hạn bước đề xuất |
| `safety`, `minFactor`, `maxFactor` | 0,9; 0,2; 4 | Hệ số an toàn, giảm và tăng |
| `maxSteps`, `maxAttempts` | 8.192; 16.384 | Trần bước nhận và trần tổng lần thử trên một tia |

`proposeStep` dùng số mũ $-1/5$ vì hiệu nhúng có số hạng đầu bậc $h^5$. Với $e>0$ hữu hạn, đặt $f=\operatorname{clamp}(0.9e^{-1/5},0.2,4)$. Nếu $e=0$, đặt $f=4$. Khi lỗi stage hoặc bị loại do hình học, đặt $f=0.2$. Ngay sau một lần loại, chặn $f\le1$ để không lập tức tăng lại. Bước đề xuất mới bằng $\operatorname{clamp}(hf,h_{\min},h_{\max})$, **khác** với bước $h$ vừa dùng.

- **Nhận:** chỉ bây giờ mới xét giao trên đoạn, lưu $y_5$, tăng $\lambda$ và `accepted`.
- **Loại:** tăng `rejected` và cộng số lần gọi RHS đã thực hiện. Giữ nguyên $y_n$, $\lambda$, số phép kiểm cầu, giao đầu, ID, màu. Nếu có thể giảm bước, thử lại từ chính $y_n$.
- **Dừng lỗi:** không thể sửa lỗi tại $k_1$ chỉ bằng đổi $h$. Bước bị loại ở $h_{\min}$ hoặc không thể thu nhỏ cho `step_underflow`. Nếu FP32 không biểu diễn được $\lambda+h>\lambda$, trả `no_progress` trước khi gọi RHS. Tham số sai cho `invalid_parameters`. Không ép nhận bước cuối để tránh lỗi.
- **Ngân sách:** sau một giao hoặc đích hợp lệ không ghi đè bằng mã hết ngân sách. Nếu chưa xong, `budget` là cạn số bước nhận, `attempt_budget` là cạn số lần thử. Cả hai đều khác `end`.

Không tái sử dụng đạo hàm cuối bước (FSAL). Mỗi bước B2 hoàn chỉnh có 6 RHS, mỗi bước B3 nhận có 7 RHS. Một lần loại B3 có từ 0 đến 7 RHS; một lần lỗi B2 có thể dừng giữa stage mà không tăng `rejected`. `geodesicRHS` chỉ tăng đếm sau kiểm tra miền của đầu vào. Vì vậy phải cộng số lần gọi thật, không lấy 7 nhân số bước nhận để thay số đo.

### 2.3. Mốc chung và khảo sát tolerance

Ba tia [rays.json](../../src/blackhole-evaluation/configs/rays.json) lấy đúng 33 + 33 + 17 mốc. B3 cắt bước đến mốc kế tiếp cách nhau $1/32$ trên `radial`, `circle` và $1/2$ trên `inclined`, kể cả mốc cuối. Các ca sự kiện chỉ cắt theo đích. Phần dư dương dưới $h_{\min}$ được **thử**, không được miễn kiểm tra. Không dùng nội suy để chấm tám biến; sai số nội suy Hermite chỉ liên quan đến tìm giao. Không ép lưới mốc khi render.

[Trình chấm](../../src/blackhole-evaluation/core/development/trace.py) đối chiếu cả bước thử và bộ đếm rồi mới trích mốc, so với [DOP853 FP64 độc lập](../../src/blackhole-evaluation/core/reference.py) ở hai mức `tight`, `control` và nghiệm giải tích khi có. Giữ nguyên [ngưỡng R0](../../src/blackhole-evaluation/configs/protocol.json). Thử riêng `--tolerance loose`, `default`, `tight` trên trace B3: nhân cả hai tolerance GPU với 10, 1 và 0,1. Đây **không** phải tham số DOP853. Đối chiếu `convergence.csv`, `solvers.csv` và `events.csv` giữa các phiên cùng build: sai số lớn nhất, bất biến, loại giao, số loại và RHS. Nếu có nhiều mức đạt, không suy ra nghiệm tốt nhất chỉ từ số bước, hay khẳng định bậc hội tụ từ vài mức FP32. Kiểm riêng ảnh camera, nhất là E/F.

## 3. Giao đầu và lý do dừng

`initialEvent` xét ngay $\lambda=0$. Trên mỗi đoạn **đã nhận**, `firstEvent` so tất cả ứng viên, chọn phần bước $s$ nhỏ nhất. Hòa thì giữ thứ tự biên bán kính, đĩa, rồi chỉ số cầu tăng dần. Hướng vào với $r\le1.0625$ cho `capture`; hướng ra với $r\ge40$ cho `escape`. Đây là biên an toàn, không phải tọa độ kỳ dị $r=1$.

- Nội suy Hermite bậc ba dùng hai trạng thái đầu mút và vận tốc nhân **bước vừa nhận**. Tìm giao đĩa ở $\phi=k\pi$ trong $(0,1]$, bỏ tia đồng phẳng. Giữ giới hạn $|\Delta\phi|<\pi$; B3 còn chặn cả độ biến thiên và $h$ nhân vận tốc góc ở hai đầu cho từng góc ở mức 0,5 radian.
- Chỉ kiểm dấu ở hai đầu có thể bỏ sót hai giao trong một bước, như cảnh báo của [solve_ivp, mục events][events]. `travelBound` dùng bao lồi Bézier để loại nhanh cầu ở xa. Với cầu còn lại, `sphereEntry` tìm cực tiểu khoảng cách qua dấu đạo hàm và chia đôi để tìm giao vào, kể cả tiếp tuyến trong dung sai vị trí FP32. B2 giữ 4 đoạn con; B3 dùng $\operatorname{clamp}(\lceil128h\rceil,4,32)$ đoạn. Đây là tìm kiếm có giới hạn, không phải chứng minh bắt mọi giao suy biến.
- Lưu đúng một lần `event`, `object`, `event_lambda` $=\lambda_n+sh$ và RGBA. Khi tắt dừng sớm, tiếp tục tới biên, đích, lỗi hoặc ngân sách. Khi bật, dừng cả với `disk` hoặc `object`, kể cả ở gốc. Nếu cầu đứng trước biên trong cùng bước, hai chế độ có thể có **lý do dừng khác nhau** dù ID, thời điểm giao và màu giống hệt. $\lambda$ dừng là đầu mút, không phải $\lambda$ giao.

Kiểm `capture`, `escape`, `sphere_hit`, `sphere_miss`, `disk` theo [đáp án độc lập](../../src/blackhole-evaluation/core/b2.py). Với ca trượt, sai số giao để trống. So A/C và B/D từng pixel RGBA8, nhãn, ID và đối chiếu giao đầu trên trace; báo số tia giảm bước, thay đổi tổng bước và RHS. Không suy độ đúng toàn ảnh từ 83 mốc.

## 4. LOD thật trên GPU

`motion-v1` so bộ (azimuth, elevation, radius) với khung trước. Khung đầu hoặc tư thế không đổi dùng lưới đầy đủ. Giữ nút chuột nhưng không đổi góc hay bán kính không kích hoạt LOD. E/F giảm lưới khi xoay hoặc zoom; phục hồi ngay ở khung đầu tiên đứng yên, không có độ trễ hay ngưỡng làm mượt. Điều này tránh đổi mức chỉ vì trạng thái nút; nếu camera thật sự xen kẽ động/tĩnh từng khung, mức vẫn có thể đổi liên tục.

| Mức | Kích thước compute | Nhóm 16 × 16 | Tia hợp lệ | Invocation đệm |
|---|---|---|---:|---:|
| Đầy đủ | 200 × 150 | 13 × 10 × 1 | 30.000 | 3.280 |
| Chuyển động E/F | 100 × 75 | 7 × 5 × 1 | 7.500 | 1.460 |

Trên cảnh `path` (`path-v1`), azimuth bằng $[\operatorname{clamp}(i-89,0,60)-\operatorname{clamp}(i-209,0,60)]/128$ radian theo chỉ số khung $i$. Động ở 90–149 và 210–269, phục hồi tại 150 và 270. Đường này độc lập thời gian thực; cảnh `camera` dùng chuột không thay thế nó. Khi chỉ lưu một số khung kiểm ảnh, so với khung **$i-1$**, không phải khung lưu trước đó.

Host cấp phát trước hai texture RGBA8, chọn trước khi ghi kích thước khung. Cùng một texture được bind cho `imageStore` và lấy mẫu trên quad. Phép chia làm tròn lên dùng local size đọc từ chương trình đã link. Shader kiểm `imageSize` trước mọi ghi. Tâm pixel, hướng nhìn, FOV, aspect 4:3 và quy ước hàng tăng hướng lên không đổi. Sau dispatch, `GL_TEXTURE_FETCH_BARRIER_BIT` và `GL_SHADER_IMAGE_ACCESS_BARRIER_BIT` tách ghi ảnh với truy cập kế tiếp. Đường đọc CPU dùng thêm `GL_TEXTURE_UPDATE_BARRIER_BIT` cho texture và `GL_BUFFER_UPDATE_BARRIER_BIT` cho SSBO; xem [OpenGL 4.3 Core, mục 7.12 và Dispatching Compute Shaders][gl]. Xóa SSBO chẩn đoán trước dispatch, chỉ đọc $P=W H$ phần tử đầu; không xem phần thừa hay invocation đệm là tia.

[Kiểm ảnh](../../src/blackhole-evaluation/core/development/images.py) đọc màu texture trước khi trộn với lưới và bản đồ số nguyên ghi cùng invocation. So C/E và D/F theo khung. MAE RGB lấy trung bình trị tuyệt đối sai khác trên ba kênh, thang 0–255, tại 800 × 600 tâm pixel, nội suy song tuyến tính và kẹp biên như `GL_LINEAR` + `GL_CLAMP_TO_EDGE`. Nhãn và ID dùng láng giềng gần nhất, báo hai tỷ lệ khác nhau. So chính xác khi trở về lưới đầy đủ. Khung giảm lưới **chưa có ngưỡng chất lượng**: báo giá trị, không tự gắn đạt. Khác với so này, kiểm hồi quy ảnh A/snapshot dùng ảnh RGB cuối framebuffer 800 × 600, hàng trên trước.

## 5. Chi phí và phạm vi bằng chứng

**Ước tính lý thuyết (`theoretical`), không phải số đo RAM/VRAM.** Hai texture RGBA8 chiếm $(30.000+7.500)\times4=150.000$ byte dữ liệu ảnh. UBO camera, đĩa và vật thể lần lượt 144, 16 và 528 byte. Bảng dưới chỉ tính phần tử hữu ích hoặc dung lượng cấp phát tối đa, chưa gồm alignment của driver, bộ đệm hiển thị hay bản sao CPU.

| Chế độ | Vùng ghi chẩn đoán | Dung lượng tối đa |
|---|---|---:|
| Trace B3, một tia mỗi dispatch | `History` binding 4 và `Trials` binding 6, gồm hàng 0 | $(16.384+1)(96+16)=1.835.120$ byte |
| Ảnh | `ImageEvidence` binding 7: event, ID, bước nhận, RHS | $30.000\times16=480.000$ byte |
| Workload | `Workload` binding 5: hai vector bốn số nguyên | $30.000\times32=960.000$ byte |

Không cộng ba chế độ như thể chúng chạy cùng lúc. Timing và profile không ghi lịch sử từng tia, không đọc ảnh hay workload. Profile giữ phạm vi truy vấn GPU `gl_command_v1`; không cộng thời gian CPU với GPU. Với $S_i$ bước nhận, $R_i$ lần loại và $M$ cầu, khởi tạo tia tốn $O(P)$ ngoài kiểm chứa gốc $O(PM)$, tích phân $O(\sum_i(S_i+R_i))$, kiểm biên và đĩa $O(\sum_i S_i)$, kiểm cầu tối đa $O(M\sum_i S_i)$ với số đoạn con và số vòng chia đôi bị chặn. `sphere_tests` tính cả phép loại nhanh. Phân nhánh trên GPU, truy cập bộ nhớ, độ dài các tia khác nhau, swap và CPU có thể làm thời gian khác xa tỷ lệ giảm $P$ hay RHS.

Khi $P$ thay đổi, tính số bước/tia và RHS/tia bằng tổng từng chỉ số chia **tổng số tia** trên các khung được chấm. Tách khảo sát thay $P$ hoặc $M$ khỏi so sánh A–F cùng cảnh. Dùng [quy trình đo tay](../benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#frame) cho timing, profile và workload; đây không phải kết quả benchmark. **Tốc độ, FPS, P99, utilization, RAM, VRAM: CHƯA ĐO** nếu chưa có phiên đo tương ứng. Chỉ dùng tỷ số thời gian các cặp đủ điều kiện, không dùng tỷ số số tia thay speedup.

[paper]: https://doi.org/10.1016/0771-050X%2880%2990013-3
[tableau]: https://github.com/scipy/scipy/blob/v1.17.0/scipy/integrate/_ivp/rk.py#L377-L393
[rk45]: https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.integrate.RK45.html
[events]: https://docs.scipy.org/doc/scipy-1.17.0/reference/generated/scipy.integrate.solve_ivp.html
[gl]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf
