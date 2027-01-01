# Black Hole · Tổng hợp kết quả đo từ baseline B0 đến B2

**Chốt theo workspace ngày 29/12/2026 · revision `50275c4`.** Đây là tổng hợp các lần đo đã lưu, không phải một lượt benchmark mới. [Quy ước phiên bản](../../README.md#versions): B0 là mốc đối chứng lịch sử, **không phải nghiệm đúng**. R0 là nghiệm tham chiếu độc lập, không phải một phiên bản renderer.

| Mốc | Kết quả có bằng chứng | Phạm vi kết luận |
|---|---|---|
| [B0 · Forward Euler](#b0) | **30.003/30.003 mẫu không thỏa điều kiện null ngay khi khởi tạo.** Cả 3 tia vượt ngưỡng sai số vị trí so với R0. | Sai lệch có trước bước Euler đầu tiên. Không thể quy toàn bộ lỗi cho bộ tích phân. |
| [B1 · Tối ưu lưới CPU](#b1) | **22/22 ca khớp B0** ở các đầu ra đã thu. Trong 19 ca chẩn đoán, số lần ghi bộ đệm đỉnh giảm từ 19 xuống 9, ghi chỉ số và tra vị trí uniform đều từ 19 xuống 1. | Đã giảm số thao tác, chưa chứng minh giảm thời gian. Khớp B0 không xác nhận đúng vật lý. |
| [B2 · DP5 bước cố định](#b2) | **Đạt 3/3 tia và 5/5 ca sự kiện ở mỗi mức bước**. Chọn `h = 1/32`; sai số vị trí lớn nhất là 9,105e−6 rₛ, dưới ngưỡng 5e−4 rₛ. | Chỉ kiểm định cấu hình A trên các tia chỉ định. Chưa kiểm định toàn ảnh hoặc tốc độ. |
| B3 · Bước thích nghi | Chưa tích hợp theo [bảng phiên bản](../../README.md#versions); không tìm thấy kết quả đo renderer B3. | Kết quả thử bộ đọc CSV không phải kết quả B3. |

**Chưa có số liệu đủ điều kiện để xếp hạng B0, B1 và B2 theo thời gian CPU/GPU, FPS, P99 hay hệ số tăng tốc.** [Đối chiếu sai số](#xyz) và [danh mục nguồn](#nguon) bên dưới tách các phép kiểm có mục đích khác nhau.

<a id="b0"></a>

## 1. B0 — sai lệch bắt đầu từ đâu?

### 1.1. Ngay sau khởi tạo, trước khi tích phân

**Dữ liệu cục bộ, 27/12.** [Phiên initial-release-20261227](../../benchmarks/results/initial-release-20261227/raw/B0_initial/manifest.json) chạy MSVC Release, Core i5-13420H, Intel UHD Graphics, driver 32.0.101.7085. [Bảng kết quả](../../src/blackhole-evaluation/results/initial-release-20261227/verified/initial/initial_summary.csv) có đủ 200 × 150 pixel và 3 tia chuẩn, không có mẫu hỏng. Cả 30.003 mẫu đều tái hiện được công thức B0 và ánh xạ đúng đầu vào, nhưng **không mẫu nào đạt kiểm tra null hoặc trạng thái vật lý**.

| Nhóm | Mẫu hợp lệ | Sai lệch null η₀ | Sai lệch tương đối của Ṫ | Sai lệch trạng thái lớn nhất |
|---|---:|---:|---:|---:|
| Camera (hai cột tương đối lấy trung vị) | 30.000 | 0,2000965 | 0,1056268 | 0,1993921 |
| `radial` · hướng tâm | 1 | 0,2000000 | 0,1055728 | 0,1180339 |
| `circle` · quỹ đạo tròn | 1 | 0,6666666 | 0,4226497 | 1,9019240 |
| `inclined` · tia nghiêng | 1 | 0,2000001 | 0,1055729 | 0,1284524 |

Điều kiện null là ràng buộc vật lý của tia sáng. [Chỉ số η₀](../../src/blackhole-evaluation/THIET_KE.md#L155) là độ lớn phần dư null chia cho phần không gian S. B0 dùng Ṫ = √S thay vì √(S/f), với f = 1 − 1/r khi r tính theo đơn vị rₛ. [Ngưỡng](../../src/blackhole-evaluation/configs/initial.json) cho η₀ và sai lệch trạng thái đều là 1e−4. Trên camera, P95 và cực đại của η₀ lần lượt là 0,2000966 và 0,2000967.

[Báo cáo chi tiết](../../src/blackhole-evaluation/results/initial-release-20261227/verified/initial/dashboard.json) ghi rₛ của shader là 12.689.999.872 m, của CPU khoảng 12.683.881.494 m. Phép đối chiếu ảnh khi thu cho **0 pixel khác biệt**, nhưng chỉ dùng chẩn đoán vì bộ đệm Objects thiếu dung lượng. Ảnh khớp không bác bỏ sai lệch vật lý ở bảng trên.

**Đợt 29/12, theo [báo cáo B0](B0_evaluation_trace_Euler.md#L41).** Phiên `initial-b0-check-02/verified` của đợt `b0-verified` cũng ghi nhận 30.003 mẫu hợp lệ nhưng đều trượt null. Bảng trên lấy từ ngày 27/12, không gán ngược số chi tiết cho đợt 29/12.

<a id="xyz"></a>

### 1.2. Quỹ đạo B0 và B2 trên cùng các mốc tham số λ

Đơn vị trong bốn cột sai số là **rₛ** (bán kính Schwarzschild). Mỗi ô là khoảng cách XYZ Euclid lớn nhất trên các mốc của **một tia**. Ngưỡng **5e−4 rₛ chỉ dùng cho các cột so với R0**. Hai tia đầu được chấm trên λ từ 0 đến 1, tia nghiêng từ 0 đến 8.

| Tia | Số mốc | Bước GPU B0 | B0 so với hệ lịch sử | B0 so với R0 | B2 so với R0, h = 1/32 | B2 so với R0, h = 1/64 |
|---|---:|---:|---:|---:|---:|---:|
| `radial` | 33 | 1.419 | 7,56115e−5 | **0,114351** | 2,186e−7 | 2,186e−7 |
| `circle` | 33 | 3.807 | 5,77581e−4 | **2,007802** | 5,096e−7 | 6,873e−7 |
| `inclined` | 17 | 11.783 | 1,88177e−3 | **2,907657** | 9,105e−6 | 4,856e−6 |

Nguồn: [B0, §2](B0_evaluation_trace_Euler.md#L49) và [B2, §4–5](../design/B2_design.md#trajectory). Các giá trị được làm tròn như trong hai báo cáo.

- **So với hệ lịch sử:** DOP853 FP64 giải cùng phương trình và lấy đúng trạng thái GPU B0 ở bước 0. Chênh lệch gồm Euler, làm tròn FP32 và nội suy. Chưa có ngưỡng đạt riêng cho cột này.
- **So với R0:** DOP853 FP64 giải hệ Schwarzschild độc lập. Sai lệch B0 gồm cả khởi tạo, phương trình và tích phân. Ví dụ ở λ = 0 của `radial`, sai lệch đạo hàm bán kính bằng 0 so với hệ lịch sử nhưng khoảng 0,118034 so với R0. Không trừ hai cực đại vì chúng có thể xảy ra ở hai mốc khác nhau.
- **Cách lấy mẫu khác nhau:** [trace B0](B0_evaluation_trace_Euler.md#L47) dùng bước 10⁷ m, 17.009 bước và 3 trạng thái đầu, không xét giao đĩa/vật thể; nội suy để chấm 83 mốc. B2 đi trực tiếp tới các mốc. B2 sửa đồng thời khởi tạo, phương trình và bộ tích phân, nên không thể diễn giải chênh lệch là tác động riêng của DP5.

<a id="b1"></a>

## 2. B1 — giảm thao tác lưới, giữ đầu ra B0

[Nhật ký Windows ngày 26/12](B1_verification.md#L18) ghi phiên `intel-b1-03` chạy Release trên Core i5-13420H, Intel UHD Graphics, OpenGL 4.3, driver 32.0.101.7085. Cửa sổ 800 × 600, compute 200 × 150. B1 giữ shader Euler và tái sử dụng dữ liệu lưới cùng vị trí uniform. Hai phiên bản được so tại cùng trạng thái đầu vào.

| Bộ ca | Khớp | Sai đỉnh / chỉ số / ma trận gửi / đọc lại | Pixel lưới sai | Pixel compute / ảnh cuối sai | B0: VBO / EBO / tra vị trí | B1: VBO / EBO / tra vị trí |
|---|---:|---|---|---|---|---|
| `diagnostic` | 19/19 | 0 / 0 / 0 / 0 | 0 trên 19 ảnh | 0 / 0 trên 3 ca | 19 / 19 / 19 | 9 / 1 / 1 |
| `original` | 3/3 | 0 / 0 / 0 / 0 | Không thu | 0 / 0 trên 3 ca | 3 / 3 / 3 | 2 / 1 / 1 |

Mỗi ca kiểm 676 đỉnh và 2.500 chỉ số. Độ lệch y lớn nhất bằng 0 m. [Phạm vi thu ảnh](BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#b1-validation) cho compute và ảnh cuối là `initial`, `orbit`, `mass_only` ở bộ chẩn đoán và `initial`, `orbit`, `x_only` ở bộ gốc. Không có 22 cặp ảnh cuối.

**Ý nghĩa của bộ đếm.** Trong 19 ca chẩn đoán, tính từ số đếm trên, B1 giảm **52,6%** số lần ghi đỉnh (VBO) và **94,7%** số lần ghi chỉ số (EBO) cũng như số lần tra vị trí uniform. Giá trị ma trận vẫn cập nhật mỗi lần vẽ. Đây là tỷ lệ giảm số thao tác trong chuỗi này, không phải phần trăm giảm thời gian CPU.

**Đối chứng âm.** Khi cố ý bỏ kiểm tra thay đổi tọa độ x, bộ kiểm phát hiện lần lượt 674, 674 và 0 đỉnh sai ở `x_only`, `repeat_x`, `z_only`. Các phép thử thiếu dữ liệu và đảo thứ tự cũng bị phát hiện. Đây là lỗi được chủ động tạo ra, không phải sai khác của B1 chính thức. [Nhật ký](B1_verification.md#L38) còn ghi nhận phát hiện thay đổi ảnh và tệp thực thi qua mã băm.

### Vì sao không báo FPS hoặc hệ số tăng tốc?

| Phép đo | Quan sát | Cách sử dụng |
|---|---|---|
| Timing chính B0/B1 | 5 phiên cục bộ đều có `equivalent=true`, `timing_allowed=false`, `frame_valid=false`. Chưa xác minh chính sách VSync của driver. | [Nhật ký](B1_verification.md#L46) ghi 60 lượt timing và 40 lượt đối chứng chi phí **chưa chạy**; không có tỷ số CPU lưới. |
| Toàn khung | Cả hai snapshot yêu cầu 784 byte cho UBO Objects nhưng chỉ cấp 592 byte. WGL trả 0 không xác nhận thiết lập driver. | Ngay cả khi xác minh VSync, tình trạng bộ đệm này vẫn không cho phép kết luận về toàn khung. |
| Profile GPU riêng, cảnh tĩnh | [Phiên intel-b1-02](../../benchmarks/results/intel-b1-02/derived/review/issues.json) phát 360 khung mỗi bản, đủ 300 mẫu mỗi công đoạn grid, compute và quad sau làm nóng. Cửa sổ mất focus từ khung 227 của B0 và 203 của B1. | Loại cả hai lượt. Không dùng thời gian trong tệp truy vấn để xác định nút thắt. |

[Giao thức](BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#b1-timing) yêu cầu tối thiểu 5 **cặp timing hợp lệ cho từng cảnh và từng phạm vi**. Năm phiên kiểm tra đầu ra không phải năm cặp timing. Cũng chưa có trace quỹ đạo B1 độc lập để thay cho phép đo B0.

<a id="b2"></a>

## 3. B2 — kiểm định DP5 bước cố định, cấu hình A

[Báo cáo dự án, §7](../design/B2_design.md#reproduce) ghi phiên `b2-a-d0bbeef/verified` ngày 29/12, commit `d0bbeef` không có thay đổi cục bộ, Windows x64, Core i7-12700, Intel UHD Graphics 770, driver 32.0.101.7092, MSVC Release. Cấu hình `000` tắt bước thích nghi, dừng sớm và LOD. B2 giữ lưới B1, sửa điều kiện đầu và số hạng góc trong gia tốc xuyên tâm, thay Euler bằng DP5.

### 3.1. Sai số, đại lượng bảo toàn và chi phí tính toán

Các giá trị sai số dưới đây là cực đại theo cột trên ba tia, trừ chỉ số so nghiệm giải tích chỉ áp dụng cho `radial` và `circle`. Xem [số vị trí từng tia](#xyz) và [bảng gốc](../design/B2_design.md#trajectory).

| Chỉ số | h = 1/32 | h = 1/64 | Giới hạn |
|---|---:|---:|---:|
| Vị trí XYZ (rₛ) | 9,105e−6 | 4,856e−6 | 5e−4 |
| Góc đổi hướng (rad) | 2,838e−6 | 9,939e−7 | 5e−4 |
| Phần dư null tuyệt đối lúc đầu | 3,691e−7 | 3,691e−7 | 2e−5 |
| Độ lệch năng lượng đầu so với 1 | 7,947e−8 | 7,947e−8 | 2e−5 |
| Trạng thái đầu, 8 thành phần | 2,384e−7 | 2,384e−7 | 5e−5 |
| Sai số so nghiệm giải tích | 3,369e−7 | 4,561e−7 | 5e−5 |
| Phần dư null tuyệt đối dọc quỹ đạo | 2,922e−6 | 3,339e−6 | 5e−4 |
| Độ trôi năng lượng E | 3,621e−7 | 9,049e−7 | 5e−4 |
| Độ trôi mômen động lượng Lz | 4,277e−6 | 2,300e−6 | 5e−4 |
| Độ trôi độ lớn mômen động lượng L | 5,339e−6 | 1,837e−6 | 5e−4 |
| Bước nhận / bước loại, 3 tia | 320 / 0 | 640 / 0 | Bước cố định |
| Số lần tính vế phải phương trình (RHS), 3 tia | 1.920 | 3.840 | 6 lần/bước |

**Vì sao chọn 1/32?** Cả hai mức đạt mọi tiêu chí đã chấm. Mức 1/32 dùng một nửa số lần tính RHS trên ba đoạn chuẩn. Giảm bước còn 1/64 làm sai số vị trí tia nghiêng giảm, tia hướng tâm không đổi và tia tròn tăng nhẹ. Không suy ra thời gian nhanh gấp đôi hay bậc hội tụ thực nghiệm bằng 5 từ hai mức FP32 này.

### 3.2. Năm ca giao đầu

| Ca | Kết quả đúng ở cả hai mức | Sai số λ tại 1/32 | Sai số λ tại 1/64 |
|---|---|---:|---:|
| `capture` | Đi vào biên bắt | 7,153e−7 | 0 |
| `escape` | Thoát qua biên ngoài | 1,907e−6 | 1,907e−6 |
| `sphere_hit` | Trúng cầu ID 1 trước | 1,240e−7 | 6,437e−8 |
| `sphere_miss` | Không trúng cầu | Không có giao | Không có giao |
| `disk` | Cắt đĩa | 3,839e−9 | 3,839e−9 |

[Cả 10 kết quả đều đạt](../design/B2_design.md#events). Sai số λ lớn nhất 1,907e−6 nhỏ hơn ngưỡng 5e−4. Thời điểm giao khác thời điểm dừng: ở `sphere_hit`, h = 1/32, GPU ghi giao tại λ = 0,504999876, gần giá trị chuẩn 0,505, rồi tiếp tục tới λ = 1.

Toàn bộ trace gồm 1.738 dòng (16 trạng thái đầu và 1.722 bước nhận, **kể cả ca giao**). Chỉ 166 trạng thái dùng để so quỹ đạo: 83 mốc × 2 mức bước. [Trace chỉ định](../design/B2_design.md#L96) không đi qua toàn bộ đường tạo tia camera. Không dùng kết quả này để khẳng định cả 30.000 pixel của B2 đều đúng. Giao thức cũng chưa đặt ngưỡng riêng cho biến thời gian T của tia nghiêng sau lúc khởi tạo.

## 4. Nghiệm tham chiếu và dữ liệu lịch sử

| Nguồn | Số liệu | Cách diễn giải |
|---|---|---|
| [R0 trên CPU, Windows, 27/12](../../src/blackhole-evaluation/results/final-reference/reference.csv) | Cả 3 tia đạt. Chênh XYZ lớn nhất giữa hai cấu hình DOP853 FP64 là 0; 1,14239e−12; 3,62273e−14 rₛ lần lượt cho `radial`, `circle`, `inclined`. Tia nghiêng tự kiểm ở 4.097 điểm, chấm GPU ở 17 mốc. | Dưới giới hạn 1e−10 rₛ. Đây là độ nhạy của nghiệm tham chiếu, không phải cận sai số tuyệt đối hay sai số GPU. |
| [Quét DP5 CPU FP64](../../src/blackhole-evaluation/results/final-reference/convergence.csv) | Trên tia nghiêng, từ h = 1/2 đến 1/512. Sai số lớn nhất tại 1/2, 1/16 và 1/32 lần lượt là 2,08239e−5; 1,25549e−10; 3,43026e−12 rₛ. Ba ước lượng bậc là 5,918; 5,797; 5,625. | [Quy tắc báo bậc](../../src/blackhole-evaluation/THIET_KE.md#L119) để trống nếu một trong hai sai số ≤ 1e−10. Không thay cho phép đo B2 FP32. |
| [Hồ sơ Mesa lịch sử](../../src/blackhole-evaluation/examples/cpu-archive.csv) · [nguồn gốc](../../src/blackhole-evaluation/DU_LIEU.md#L69) | 22 ca PASS; [bộ đếm chẩn đoán](../../src/blackhole-evaluation/examples/report/grid_totals.csv) cũng là 19/19/19 và 9/1/1. | Đọc lại CSV của mốc Mesa `2c2a34b`, không thu lại buffer hay đo thời gian Windows. [Bản demo](../../src/blackhole-evaluation/examples/report/manifest.json) dùng dữ liệu lịch sử và nghiệm CPU, không chạy renderer. |
| [Nguyên mẫu DP5 từng mang tên B1](../design/B1_design.md#L154) | Báo cáo cũ có 54 ca; `near_horizon` có phần dư null tuyệt đối ban đầu ≈ 5,01436e−5, vượt 2e−5. | Tên header và mã băm không khớp phiên bản được dẫn. Mã thoát 0 từng có thể đi kèm lỗi. Không gộp với B1 Euler hoặc phiên B2 hiện hành. |

<a id="nguon"></a>

## 5. Danh mục nguồn và khả năng kiểm tra lại

### 5.1. Tài liệu trong dự án

| Tài liệu | Nội dung sử dụng |
|---|---|
| [B0_evaluation_trace_Euler.md](B0_evaluation_trace_Euler.md) · §2 | Nguồn chính cho khởi tạo, sai lệch tích phân và toàn mô hình B0, hồi quy `eval-b1-check-01/first` đạt 19 + 3 ca. Đợt `b0-verified` dùng snapshot `f5fef57`; checkout Euler `1dff779` có sửa đổi chưa commit, Release UHD 770, driver 32.0.101.7092. |
| [B1_verification.md](B1_verification.md) | Nguồn chính cho số đếm, sai khác, đối chứng âm, cấu hình máy, giới hạn timing và profile. Phần thử phần mềm ghi 14/14 test R0 và 23/23 test benchmark, không phải lượt đo tốc độ. |
| [B2_design.md](../design/B2_design.md) · §4–7 | Nguồn chính cho quỹ đạo, bất biến, giao đầu và lựa chọn bước. Tác giả ghi đã tái tạo đúng mã băm 8 CSV và tệp khóa từ cùng lần thu. |
| [B1_design.md](../design/B1_design.md) · §5 | Kết quả bất thường của nguyên mẫu DP5 cũ và giới hạn truy vết. |
| [Quy trình kiểm B1](BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#replay) | Dẫn lại số đo UBO và đối chứng âm; quy định phạm vi ảnh, phép ghép cặp. [B1_performance_validation.md](B1_performance_validation.md#L665) là thiết kế, các bảng §10 là **mẫu trống**, không phải một phiên đo nữa. |
| [README dự án](../../README.md) · [kiến trúc B0](../design/baseline_architecture.md) · [kiểm toán số](../design/baseline_numerical_audit.md) · [tối ưu lưới](../design/grid_optimization.md) · [linspace](../design/guide_linspace_for_grid.md) | Nguồn gốc B0 `dc263bb`, kiến trúc và cách đếm. Hàm GPU lịch sử mang tên RK4 nhưng thực hiện Euler; CPU lịch sử mới dùng RK4. Phân tích mã không phải số đo nút thắt. |
| [Hướng dẫn công cụ](../../src/blackhole-evaluation/README.md) · [thiết kế và công thức](../../src/blackhole-evaluation/THIET_KE.md) · [giao thức dữ liệu](../../src/blackhole-evaluation/DU_LIEU.md) · [yêu cầu nghiên cứu](../architecture/AGENT_REQUIREMENTS.md) | Định nghĩa chỉ số và ngưỡng, phân biệt bằng chứng thật với dữ liệu thử, mục tiêu và điều kiện nghiệm thu. |

### 5.2. Báo cáo cục bộ đã đối chiếu

Các liên kết dưới đây và các liên kết tới dữ liệu cục bộ ở trên chỉ hoạt động khi có thư mục tương ứng. [Quy tắc Git](../../.gitignore) loại các thư mục kết quả, bản dựng và hồ sơ máy. Đếm theo **phiên thu**, không theo số báo cáo, thư mục cảnh hoặc lần phân tích.

**B0 ngày 27/12.** Có hai phiên, năm bảng tóm tắt. Dữ liệu thô [b0-initial](../../benchmarks/results/b0-initial-20261227/raw/B0_initial/initial.csv) và [initial-release](../../benchmarks/results/initial-release-20261227/raw/B0_initial/initial.csv) có cùng SHA-256 bắt đầu bằng `1459e55e970a`. Các phân tích gồm [b0-initial/first](../../src/blackhole-evaluation/results/b0-initial-20261227/first/initial/initial_summary.csv), initial-release [first](../../src/blackhole-evaluation/results/initial-release-20261227/first/initial/initial_summary.csv), [review](../../src/blackhole-evaluation/results/initial-release-20261227/review/initial/initial_summary.csv), [verified](../../src/blackhole-evaluation/results/initial-release-20261227/verified/initial/initial_summary.csv) và [bản đọc lại review](../../src/blackhole-evaluation/results/initial-20261227-061307-347977/initial_summary.csv). Không cộng thành 150.015 mẫu độc lập.

**B0/B1 trên Intel UHD.** Có 5 hồ sơ kiểm tra và 7 báo cáo Markdown. Mỗi hàng dưới đây đều khớp 19 + 3 ca, nhưng không đủ điều kiện timing. Chọn tên phiên để xem quyết định kiểm tra, tên phân tích để xem báo cáo.

| Phiên | Báo cáo đã sinh | Ghi chú |
|---|---|---|
| [20261226-005635](../../benchmarks/results/20261226-005635/validation_gate.json) | [grid.json](../../benchmarks/results/20261226-005635/grid.json) | Có kết quả kiểm tra, không có báo cáo Markdown. |
| [intel-check01](../../benchmarks/results/intel-check01/validation_gate.json) | [first](../../benchmarks/results/intel-check01/derived/first/report.md) | Kiểm tra đầu ra. |
| [intel-b1-02](../../benchmarks/results/intel-b1-02/validation_gate.json) | [main](../../benchmarks/results/intel-b1-02/derived/main/report.md) · [review](../../benchmarks/results/intel-b1-02/derived/review/report.md) | Đầu ra khớp; hai lượt profile tĩnh bị loại. |
| [intel-b1-03](../../benchmarks/results/intel-b1-03/validation_gate.json) | [main](../../benchmarks/results/intel-b1-03/derived/main/report.md) · [review](../../benchmarks/results/intel-b1-03/derived/review/report.md) · [evaluation-01](../../benchmarks/results/intel-b1-03/derived/evaluation-01/report.md) | Phiên trong nhật ký Windows. |
| [b1-evaluation-20261227](../../benchmarks/results/b1-evaluation-20261227/validation_gate.json) | [fresh](../../benchmarks/results/b1-evaluation-20261227/derived/fresh/report.md) · [dashboard](../../benchmarks/results/b1-evaluation-20261227/derived/fresh/dashboard.html) | Có bảng chi tiết từng ca. |

**Bản phân tích và lưu trữ kèm theo.** [Kết quả công cụ](../../src/blackhole-evaluation/results/) gồm các bản `cpu-*`, `reference-*`, [final-reference](../../src/blackhole-evaluation/results/final-reference/dashboard.html), [final-demo](../../src/blackhole-evaluation/results/final-demo/dashboard.html), [final-legacy-review](../../src/blackhole-evaluation/results/final-legacy-review/dashboard.html) và các phiên trên. Các báo cáo theo cảnh của [intel-b1-03](../../src/blackhole-evaluation/results/intel-b1-03/evaluation-01/) và [b1-evaluation](../../src/blackhole-evaluation/results/b1-evaluation-20261227/fresh/) dùng lại cùng bộ 22 ca cho `static`, `camera`, `mass10`, `mass50`, `mass100`. [Kho R0 cũ](../../build/r0-archive-20261227/results/) lưu các bản phân tích trước đó, không bổ sung timing hợp lệ. [Bảng rà soát tại 1dff779](../../.vs/Doi_chieu_Black_Hole_B0-B3_1dff779.md#L93) ghi 47 kiểm thử ngoại tuyến đạt, 1 bỏ qua, không có phép đo renderer mới.

**Không có dữ liệu gốc tại đây cho hai đợt ngày 29/12.** Không tìm thấy các phiên `initial-b0-check-02`, `euler-b0-check-02`, `eval-b1-check-01` của `b0-verified`, hay `b2-a-d0bbeef` và đợt `b2-verified-d0bbeef` tại các đường dẫn được dẫn. Số đo tương ứng được trích từ hai báo cáo trong dự án, chưa tính lại từ dữ liệu gốc trong lần tổng hợp này.
