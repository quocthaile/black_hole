# Black Hole · Đánh giá trước khi merge và đợt đo mới từ B0

Ngày 02/01/2027 · [Mã mô phỏng b547c0e](https://github.com/quocthaile/black_hole/tree/b547c0eed6ba3873c8dee88467aa730df4740414) · [So sánh với main tại 0f74de4](https://github.com/quocthaile/black_hole/compare/0f74de4ae0fcb6436f95a7a5cd709aa023c93f67...b547c0eed6ba3873c8dee88467aa730df4740414)

**Khuyến nghị mở Draft PR cho mã nghiên cứu, tạm hoãn merge.** Có 31 commit phía nghiên cứu, 0 commit riêng của main, 164 tệp thay đổi. GitHub không trả về workflow run hay commit status cho SHA được kiểm tra. Mã nguồn đủ để review thiết kế và bộ kiểm chứng. Lần rà soát này chưa chạy bản Release trên Windows với MX230.

Nhánh `analysis/blackhole-mx230-b0-b3` giữ kết quả phân tích và công cụ gọi CLI. Nhánh `research/blackhole-b3-adaptive` tại `b547c0eed6ba3873c8dee88467aa730df4740414` là nguồn thu. Không trộn hai SHA khi chấm. Phạm vi bám theo [B-01, B-02, B-03 và P-01](../../architecture/AGENT_REQUIREMENTS.md#3-baseline-và-điều-kiện-thực-nghiệm).

## 1. Những điểm cần giải quyết khi đưa vào main

| Mức ưu tiên | Bằng chứng | Hướng xử lý |
|---|---|---|
| Cao | [REPLAY_BRANCHES](../../../benchmarks/common/evidence.py#L24) chỉ chứa hai nhánh nghiên cứu. [fingerprint](../../../benchmarks/common/evidence.py#L133-L135) chặn trước khi kiểm build. [load_plan](../../../benchmarks/common/evidence.py#L268-L280) kiểm lại tên nhánh trong hồ sơ. Đã tái hiện `Unexpected branch analysis/blackhole-mx230-b0-b3`. | Nếu muốn thu trực tiếp từ main, cập nhật chính sách nguồn có kiểm soát cùng test dương/âm và hướng dẫn. Nếu giữ nhánh nghiên cứu làm nguồn thu cố định, ghi rõ cách dùng checkout riêng trong README trên main. Tránh bỏ điều kiện nguồn hoặc đổi nhãn hồ sơ. |
| Cao | [Bộ tạo B0/B1](../../../benchmarks/b0_b1/generate.py#L19-L38) cần đối tượng Git tại `f5fef57`. [Kiểm B2](../../../benchmarks/b2/check_snapshot.py#L39-L49) đọc shader gốc tại `21fb040`. Cả hai là tổ tiên của `b547c0e`. | Ưu tiên merge giữ lịch sử gốc. Nếu squash hoặc rebase, cần giữ và fetch các revision gốc. Kiểm bằng clone mới, đủ lịch sử, rồi chạy hai lệnh snapshot. |
| Cao | Chưa có bằng chứng build và thực thi Release trên máy đích trong đợt mới. [Hồ sơ B0/B1 cũ](../../benckmark/TONG_HOP_KET_QUA_DO_B0_B2.md#L70-L78) có VSync chưa xác nhận và UBO Objects thiếu dung lượng. | Kiểm MSVC, renderer thực, UBO và VSync. Giữ snapshot. Phân biệt quyền dùng `S_grid` với `S_frame`. Kết quả lịch sử không xác nhận lỗi hay FPS trên MX230 hiện tại. |
| Trung bình | [README](../../../README.md#versions) có B3, còn bảng số liệu B0–B2 chốt ở `50275c4`. [Hướng dẫn thu](../../benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#setup) kiểm nhánh nghiên cứu. | Nêu revision của các kết quả cũ và quy trình chọn checkout. Gắn log chạy thử trên Windows vào PR trước khi đánh dấu sẵn sàng merge. |

Hoàn tất 126 phiên là mục tiêu cho kết luận thực nghiệm đầy đủ. Việc nghiệm thu mã có thể xét riêng sau khi tái lập được build, xác nhận thu và chấm được các phiên đại diện, kiểm điều kiện loại và giải quyết chính sách nhánh.

## 2. Dữ liệu mới có thể sử dụng

Đã tạo thư mục kết quả mới từ checkout sạch ở SHA trên. Linux x86_64, Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0. Đợt này chưa có dữ liệu phần cứng MX230.

| Hạng mục | Bằng chứng mới | Phạm vi |
|---|---|---|
| B0/B1 và B2 | Hai lệnh `--check` trả 0. Tạo thành công mã có gắn điểm đo B0, B1 và hai probe `initial`, `euler`. | Kiểm toàn vẹn và tạo mã, chưa chạy EXE |
| Kiểm thử phần mềm trên P3 | `benchmarks/tests` đạt 50, bỏ qua 7. `blackhole-evaluation/tests` đạt 95, bỏ qua 11. Bộ kiểm phạm vi GPU trên mã sinh ra chạy thêm 4 ca đạt, có trùng phạm vi bộ test chung. | Tổng 145 đạt, 18 bỏ qua, không có test thất bại trong hai bộ gốc |
| CPU R0 | [reference.csv](reference.csv) có 3/3 tia đạt và 83 checkpoint. Sai lệch lớn nhất giữa hai cấu hình DOP853 là 1,14 × 10⁻¹² rₛ, dưới 10⁻¹⁰ rₛ. [convergence.csv](convergence.csv) có 9 mức bước. | Tự kiểm nghiệm tham chiếu và khảo sát hội tụ trên CPU |
| B1.5 | [b15_summary.csv](b15_summary.csv) có 18 hàng. Đầu ra gốc có 498 checkpoint và 12 hàng so sánh. | Tách ảnh hưởng của mô hình và phương pháp tích phân trên CPU FP64 |
| B0 thực, replay B0/B1, B2 GPU và Precision | Chưa thu trên MX230. | Chưa công bố thời gian hay speedup |
| Development P1–P5 | 0/126 phiên MX230 trong đợt này. | Chưa đủ dữ liệu xếp hạng hoặc kết luận crossover |

Đã so sánh 8 CSV tính lại với 8 CSV cùng lệnh của lần kiểm tra trước trên cùng môi trường. Tất cả khớp từng byte. Các CSV trong thư mục này giữ giá trị gốc, chuẩn hóa văn bản UTF-8 không BOM và xuống dòng LF. Kết quả nguyên bản với manifest và dashboard được lưu riêng. Không nhập các bảng rời này như phiên GPU.

### 2.1. Diễn giải số liệu CPU

Với tia `inclined`, sai số XYZ cực đại trên các checkpoint, đơn vị rₛ.

| Solver | h = 1/32 | h = 1/64 | Lần đánh giá RHS ở h = 1/32 |
|---|---:|---:|---:|
| `B1_legacy_cpu` | 2,83620 | 2,87283 | 256 |
| `B15_corrected_cpu` | 0,117991 | 0,058622 | 256 |
| `B2_dp5_cpu` | 3,4306 × 10⁻¹² | 1,0849 × 10⁻¹³ | 1.536 |

Ở h = 1/32, hai nhánh Euler có cùng số lần tính RHS. Sự chênh lệch thuộc nhóm thay đổi khởi tạo, hệ phương trình và biểu diễn. So hai nhánh đã sửa, DP5 dùng sáu lần số RHS trên cùng lưới. Khi giảm h một nửa, sai số Corrected Euler giảm khoảng 2,01 lần và DP5 giảm khoảng 31,62 lần trên tia này. Đây là tỷ số sai số tại hai mức bước, không phải tỷ số thời gian. Không dùng các hàng CPU để thay cho `B0_initial`, `B0_euler` hay trace B2 GPU.

Cả hai lệnh số học trả mã 0 với `dashboard.passed=true`. `manifest.verified=false` vì không có phiên renderer được xác thực ở các lệnh này. Một phép so sánh CPU hoàn tất không có nghĩa mọi solver đều đạt ngưỡng vật lý.

### 2.2. B1.5 làm gì?

Câu hỏi cần trả lời là **nếu vẫn dùng Forward Euler, quỹ đạo photon cải thiện bao nhiêu khi áp dụng mô hình đã sửa của B2?** B1.5 chạy trong [b15.py](../../../src/blackhole-evaluation/core/b15.py#L18-L63). Tên Corrected Euler trong dự án chỉ việc sửa mô hình và giữ Forward Euler. Thuật toán vẫn có một lần gọi RHS mỗi bước, không có bước dự đoán và hiệu chỉnh kiểu Heun.

1. **Khởi tạo tia.** Với $r_s=1$, $f=1-1/r$ và $E_0=1$, [cartesian](../../../src/blackhole-evaluation/core/reference.py#L39-L52) phân hướng đơn vị thành phần xuyên tâm và phần tiếp tuyến. Giữ thành phần xuyên tâm và chia phần tiếp tuyến cho $\sqrt f$. [to_spherical](../../../src/blackhole-evaluation/core/reference.py#L139-L156) đặt $\dot T_0=1/f_0$.
2. **Tiến hóa tám thành phần.** B1 lịch sử theo dõi sáu thành phần không gian và tái dựng $\dot T$ từ năng lượng. B1.5 tích phân cả $y=(T,r,\theta,\phi,\dot T,\dot r,\dot\theta,\dot\phi)$ theo tham số affine $\lambda$. Dấu chấm ở đây là đạo hàm theo $\lambda$.
3. **Sửa vế phải.** Đặt $Q=\dot\theta^2+\sin^2\theta\,\dot\phi^2$. Trong gia tốc xuyên tâm, hạng $rQ$ của [historical_rhs](../../../src/blackhole-evaluation/core/euler.py#L40-L52) trở thành $rfQ$ trong [slope](../../../src/blackhole-evaluation/core/convergence.py#L31-L39). B1.5 cũng tích phân $\ddot T=-\dot T\dot r/(r^2 f)$.
4. **Giữ nguyên bước Euler.** Gọi $F$ là hàm slope của mô hình đã sửa. Mọi thành phần của bước mới lấy đạo hàm tại cùng trạng thái cũ, $y_{n+1}=y_n+hF(y_n)$. B2 CPU dùng lại cùng khởi tạo và $F$, nhưng chuyển sang tổ hợp sáu stage của DP5.

**Ví dụ với [tia inclined](../../../src/blackhole-evaluation/configs/rays.json#L18-L25).** Tại $r_0=5$, $f_0=0{,}8$. Nếu đưa cùng một trạng thái ban đầu đã sửa vào cả hai RHS, gia tốc xuyên tâm là 0,081 với công thức cũ và 0,063 với công thức mới. Hai cột common_legacy_d2r và common_corrected_d2r ghi phép thử này. Khi mỗi solver dùng khởi tạo của chính nó, initial_null_fraction lần lượt xấp xỉ 0,2 và 8,88 × 10⁻¹⁷. Đó là sai lệch trước bước tích phân đầu tiên. Sau khi tiến đến $\lambda=8$, bảng mục 2.1 báo cực đại trên 17 mốc. B1 → B1.5 thay cả khởi tạo lẫn RHS, nên chưa tách riêng đóng góp của từng sửa đổi. B1.5 → B2 mới cô lập thay đổi phương pháp tích phân.

### 2.3. Tái lập phần ngoại tuyến

Tại gốc checkout mã nguồn đã khóa, sau khi cài `src/blackhole-evaluation/requirements.txt`, chọn thư mục đầu ra chưa tồn tại.

```powershell
python benchmarks/b0_b1/generate.py --check
python benchmarks/b2/check_snapshot.py --check
python src/blackhole-evaluation/blackhole_evaluation.py reference --out results/fresh-20270102-reference
python src/blackhole-evaluation/blackhole_evaluation.py b15 --out results/fresh-20270102-b15
python -m unittest discover -s benchmarks/tests -v
Push-Location src/blackhole-evaluation
try { python -m unittest discover -s tests -v } finally { Pop-Location }
```

## 3. Khởi động trên Windows và MX230

[Script gọi CLI](../../../tools/analysis/start_mx230_baseline.py) đã qua 7 kiểm thử logic ngoại tuyến trong [test_start_mx230_baseline.py](../../../tools/analysis/test_start_mx230_baseline.py). Chưa xác nhận thực thi trên Windows. Mỗi giai đoạn dùng CLI chính thức tại checkout nguồn. Không sửa shader, bộ thu hoặc quy tắc hợp lệ. Giai đoạn setup tạo hoặc dùng lại venv `build/evaluation`, cài gói của evaluator và cấu hình, build MSVC Release trong `build/msvc-vs2026`. Dùng checkout riêng nếu đang bảo quản một build cũ.

### 3.1. Hai checkout cùng tồn tại

Mở Developer PowerShell for VS 2026 ở gốc repo `black_hole`, trên nhánh nghiên cứu tại SHA đã nêu. Dùng thư mục ngắn, clone đủ lịch sử. Đoạn đầu tạo worktree phân tích một lần. Nếu đã giải nén gói riêng thì có thể đặt `$tool` trỏ tới script trong gói và bỏ lệnh tạo worktree.

```powershell
git fetch origin
git worktree add --track -b analysis/blackhole-mx230-b0-b3 ..\bh-analysis origin/analysis/blackhole-mx230-b0-b3
$tool = '..\bh-analysis\tools\analysis\start_mx230_baseline.py'
$tag = 'mx230-b547-01'
py -3.12 $tool check
if ($LASTEXITCODE) { throw 'Kiểm tra nhánh, SHA và P3' }
py -3.12 $tool setup --tag $tag
if ($LASTEXITCODE) { throw 'Kiểm tra build và test' }
```

Cần Windows x64, Python 3.12, CMake ≥ 4.2, vcpkg, Visual Studio 18 2026, OpenGL 4.3 Core. Xác nhận đúng MX230 cho các EXE theo [§02.3](../../benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#driver), cắm sạc, giữ power plan và tần số quét ổn định. Không dùng debugger hoặc profiler trong timing. Lưu ảnh hoặc tệp xuất cấu hình thực tế. Không tự tạo bằng chứng driver.

### 3.2. Chạy từng giai đoạn với cùng tag

```powershell
py -3.12 $tool b0 --tag $tag
if ($LASTEXITCODE) { throw 'Kiểm tra hai probe B0' }
```

Đọc `initial_summary.csv` và `euler_summary.csv` dưới `src/blackhole-evaluation/results/<tag>-<kind>/verify/<kind>/`. B0 có thể trượt tiêu chí số học. Script giữ lại mã chấm 1 khi báo cáo có nguồn thật và hợp lệ, dừng khi hồ sơ sai. Nếu có `UBO_UNDERSIZED`, chỉ dùng ảnh B0 cho chẩn đoán.

```powershell
$driver = "build/$tag-driver-replay.json"
py -3.12 $tool replay --tag $tag --driver $driver
```

Tạo JSON cho 9 EXE bằng hướng dẫn §02.3 trước khi truyền `--driver`. Khi chưa có bằng chứng, có thể bỏ tham số đó để chạy chẩn đoán với tag riêng. Cần phiên replay mới để đo timing chính. Bộ thu kiểm 19 + 3 ca, đối chứng âm rồi profile trước timing. Nếu `timing_allowed=false` thì không thu timing. Nếu `frame_valid=false`, không dùng FPS, P99 hoặc speedup toàn khung ngay cả khi được đo `S_grid`. Xem `benchmarks/results/<tag>-replay/derived/verify/`, đặc biệt `issues.json`, `scenes.csv` nếu có và `complexity_cpu.csv`. Chỉ trích số có ít nhất 5 cặp hợp lệ theo từng cảnh và phạm vi.

```powershell
py -3.12 $tool b2 --tag $tag
```

Giai đoạn này chạy lại R0 và B1.5 trên máy đích, sau đó thu B2 GPU. Chỉ đi tiếp khi có `b2_lock.json` đúng phiên và build. Không dùng lại ID đã có. Giữ `build/baseline-<tag>/events.jsonl`, log CLI và hồ sơ gốc. Các đường dẫn raw, manifest và phần cứng nên lưu riêng, không commit vào nhánh dùng chung.

### 3.3. Phần còn lại của chiến dịch

Theo [hướng dẫn chung §06–11](../../benckmark/BlackHole_B0_to_B3_Benchmark_Guide_Windows_MX230.md#precision) cho Precision riêng, hồi quy A với B2, thu P3 và các mức phụ. Cài thêm `benchmarks/b2/precision/requirements.txt` theo §02.1 trước phép đo Precision. Công cụ khởi động kết thúc ở B2.

```mermaid
flowchart TD
    A["B0 initial và euler"] --> B["Replay B0 và B1"]
    B --> C{"Đủ điều kiện timing?"}
    C -->|Có| D["Đánh giá grid và kiểm frame_valid"]
    C -->|Không| E["Giữ kết quả chẩn đoán"]
    A --> F["R0, B1.5 và B2 GPU"]
    F --> G{"Khóa B2 và hồi quy A đạt?"}
    G -->|Có| H["P3 đo đủ A–F, 54 phiên"]
    G -->|Không| I["Dừng so sánh development"]
    H --> J["P1, P2, P4, P5 đo AB, 72 phiên"]
    J --> K["Kiểm từng batch và số cặp"]
    D --> L["Tổng hợp theo phạm vi"]
    E --> L
    K --> L
```

P3 có 8 đối chứng. Bốn mức phụ chỉ đo AB với thứ tự AB, BA, AB, BA, AB. Trong 126 phiên development có 70 timing, 14 workload, 14 profile, 14 trace và 14 images. Không dùng lịch 270 phiên cũ cho chiến dịch này. Cần đo tài nguyên riêng và công bố các lượt loại. Số liệu từ CPU, snapshot, Precision và development thuộc các nhóm khác nhau.
