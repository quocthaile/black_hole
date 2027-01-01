# Black Hole B1 · Thiết kế Performance Benchmark and Validation

**Phạm vi** — Windows x64, đối chứng B0/B1 trên nhánh [`research/bottleneck-corrected`][head]. Đã đọc mã và lịch sử Git tại `HEAD = f5fef575128729595c6e8fa7d01d06db9240570c`, đúng mốc yêu cầu. Các số dòng B0, B1 và GLSL bên dưới đều theo SHA này, trước khi chèn điểm đo.

**Trạng thái triển khai** — B0 dựng lại mỗi khung, B1 giữ VBO/EBO và location. Bộ thu lưu replay, bằng chứng đọc ngược, đối chứng âm và sàn từng lượt. Xem [nhật ký nghiệm thu](B1_verification.md) và [cách chạy](#9-quy-trình-powershell).

Theo [yêu cầu agent](../architecture/AGENT_REQUIREMENTS.md#12-quy-trình-bắt-buộc-cho-agent-khi-nhận-công-việc), B-01 khóa 7 + 4 tệp. B-03 cố định máy, input và shader. P-01 đo CPU và GPU riêng, P-02 đối chiếu cache, bộ nhớ và upload. E-01, E-02 yêu cầu Average FPS, thời gian khung, P99 và lượt ghép cặp có thể kiểm tra lại. Phạm vi đề cương gồm trang 1–2 và 4–7, đối chiếu bản khung §3.6, §5.6, §6.3 và Phụ lục B–C.

## 1. Đối tượng và câu hỏi nghiên cứu

| Mốc khóa luận | Định danh và bằng chứng | Vai trò |
|---|---|---|
| B0 · Historical Baseline | `BlackHole3D_baseline`, [`src/baseline/black_hole.cpp`][b0] và ba shader cùng thư mục | Mốc phần mềm để so đầu ra và chi phí |
| B1 · CPU Hot Path Optimization | `BlackHole3D_cpu_hotpath`, [`src/cpu_hotpath/black_hole.cpp`][b1] và ba shader cùng thư mục | Chỉ thay đổi phía CPU trong cặp khảo sát |

Xem [tổng quan B0–B3](../../README.md#versions). Chỉ hai snapshot trên thuộc thí nghiệm.
[blackhole-evaluation](../../src/blackhole-evaluation/README.md#commands) là công cụ ngoại tuyến:
lệnh `benchmark` kiểm tra và tổng hợp dữ liệu đã thu, không giải quỹ đạo; lệnh `reference`
giải và tự kiểm tra quỹ đạo riêng. Phép đo B0 tại λ = 0 dùng phiên khác và không đổi gate B1.

Loại `BlackHole3D` (`src/black_hole.cpp`, `shaders/`) khỏi danh sách chạy, kể cả khi đang dùng Euler. Đó là target phát triển, có thể thay đổi khi tích hợp B2. Không sửa phương trình, điều kiện dừng, cách dựng lưới, shader hay hai thư mục mốc. Không dùng `CPU-geodesic.cpp` làm đối chứng cho phép đo này.

| Câu hỏi | Đại lượng quyết định | Giới hạn suy luận |
|---|---|---|
| B1 có giữ đầu ra B0? | Sai khác đỉnh, chỉ số, `viewProj`, ảnh lưới, texture compute và ảnh cuối ở cùng đầu vào | Chỉ kết luận cho dữ liệu đã đọc, máy và driver đã kiểm tra. Không xác nhận nghiệm vật lý |
| CPU tiết kiệm bao nhiêu cho một lần `generateGrid()`? | Chênh lệch ms/lần, $S_{\mathrm{grid}}$, tỷ lệ dựng lại thực tế, số lần ghi và byte yêu cầu | Tính cả lần trả về sớm. Số lệnh API chỉ giải thích cơ chế |
| Toàn khung thay đổi thế nào? | Trung bình ms/frame, Average FPS, P99 từng lượt và $S_{\mathrm{frame}}$ từng cặp | Tách thời gian CPU gửi lệnh và chờ khỏi khoảng thực thi GPU. Báo cả kết quả hòa và chậm hơn |

## 2. Hiện trạng và bằng chứng theo SHA

### 2.1. Build và shader thực thi

- [`CMakeLists.txt`, dòng 1–26, 46–60][cmake] đặt CMake 4.2+, C++20, MSVC `/utf-8`, liên kết OpenGL, GLEW, GLFW và GLM. [`CMakePresets.json`, dòng 9–37][presets] chọn `Visual Studio 18 2026`, x64, `x64-windows`, toolchain từ `VCPKG_ROOT`. Dùng đúng `msvc-vs2026` và `MSVC-Release`. Ghi cả [`builtin-baseline`](../../vcpkg.json#L1-L8) lẫn phiên bản thư viện thực cài.
- `add_black_hole_shaders`, dòng 28–44, chạy `copy_if_different` tới `bin/<configuration>/<target>/` trong cây build. [README, dòng 106–142][readme] yêu cầu dùng thư mục chứa executable làm working directory. B0 dòng 176–204, 327–463 và B1 dòng 213–246, 428–576 tạo OpenGL 4.3 core, đọc `grid.vert`, `grid.frag`, `geodesic.comp` bằng đường dẫn tương đối. Vertex shader và fragment shader cho quad là hai chuỗi GLSL nhúng trong C++.
- [`geodesic.comp` B0][gl0] và [B1][gl1], dòng 83–110, 138–149, gọi `geodesicRHS()` **một lần** trong `rk4Step()` rồi cộng $h\,k_1$ vào sáu biến. Đây là **Forward Euler**, `D_LAMBDA = 1e7`, tối đa 60 000 bước, có thể dừng sớm. `numSteps = 80000` trong `main()` không điều khiển shader.
- B0 dòng 169–172, 464–496 và B1 dòng 204–207, 580–611 cấp lại texture `GL_RGBA8` mỗi khung. Cả hai nhánh `cam.moving` dùng 200 × 150. GLSL dòng 1–4, 117–127, 138 xác nhận 13 × 10 × 1 nhóm, local size 16 × 16 × 1, 33 280 invocation, 3 280 trả về ngoài miền, 30 000 pixel hữu hiệu. Cửa sổ 800 × 600 không quyết định số tia.

**Đã đối chiếu bằng Git.** `git diff --exit-code` cho hai thư mục mốc trả 0 khi so `HEAD` với cả [`2c2a34b`][snapshot] và [`d1965d0`][m0]. `git ls-files --eol` cho thấy hai tệp grid của B0 được lưu CRLF, của B1 lưu LF. Ba cặp tệp shader trong working tree hiện trùng byte. Hash dưới đây tính từ blob sau đúng một phép thay CRLF bằng LF, không bỏ khoảng trắng hay BOM. Hai chuỗi quad được trích giữa dấu phân cách raw string, kể cả xuống dòng đầu, không tính NUL kết thúc.

| Nội dung chung B0/B1 | SHA-256 sau chuẩn hóa xuống dòng |
|---|---|
| `geodesic.comp` | `9924ebbcaa42a667a429eee73fd9d438843ace32718af5d0118ba5893e23d4fe` |
| `grid.vert` | `03d2ca432e5707e37870237e4a4ba602b074582064aaeb729b0657b180d66724` |
| `grid.frag` | `0d198d3f9b944a279bc2477cbe26a20d31144f8c498135ab86dce7ee846b852f` |
| Quad vertex, B0 dòng 328–336, B1 dòng 430–438 | `f006a476736c38559b2e79eee3fc82d6844993f4f37a1aa969acb4813ad73797` |
| Quad fragment, B0 dòng 338–345, B1 dòng 440–447 | `b1d92ea6425800dec507c4ec7f8ef3fb08f821adf3b8fec69c41c644ad0be2a2` |

Đây là bằng chứng về **nguồn**. Khi chạy phải xác nhận riêng file đã stage, chuỗi đưa vào `glShaderSource` và trạng thái compile/link, kể cả chương trình quad vốn chưa kiểm tra lỗi. Không lấy build C++ thành công làm kết quả kiểm tra GLSL.

### 2.2. Luồng xử lý và chi phí lý thuyết

`Engine engine` là biến toàn cục (B0 dòng 613, B1 dòng 742). Constructor chạy trước `main()`. Vòng lặp thật ở B0 dòng 640–710 và B1 dòng 780–858. `renderScene()` là đường khác, không đặt điểm đo ở đó.

```mermaid
flowchart LR
    A["Clear, thời gian và vòng lặp vật thể"] --> B["generateGrid(objects)"]
    B --> C["viewProj = proj * view"]
    C --> D["drawGrid(viewProj)"]
    D --> E["glViewport và dispatchCompute(camera)"]
    E --> F["drawFullScreenQuad()"]
    F --> G["glfwSwapBuffers"]
    G --> H["glfwPollEvents"]
```

Gọi $N$ là số phần tử `objects`, $V=26^2=676$, $I=4\cdot25^2=2500$. Lưới dùng `spacing = 1e10f` và chia nguyên `25 / 2`, nên trục chạy từ −12 đến 13 lần spacing. Mỗi ô thêm hai đoạn từ `i` đến `i+1` và `i+26`. Giữ nguyên biên hở.

| Công việc | B0 | B1 |
|---|---|---|
| Dựng lưới | Dòng 229–299 tạo hai vector cục bộ, lặp đỉnh rồi vật thể, dựng chỉ số và ghi hai buffer mỗi khung. $O(V(1+N)+I)$ | Dòng 274–328 tạo X, Z, VAO, EBO một lần, $O(V+I)$. Lần đầu còn phải tính độ cao và ghi VBO |
| Kiểm tra và cập nhật | Không có nhánh tái sử dụng nội dung | Dòng 331–394 kiểm tra kích thước và từng bộ `(posRadius.x, posRadius.z, mass)` theo thứ tự, tối đa $O(1+N)$. Nếu đổi, đặt lại `y`, tính `r_s` một lần mỗi vật thể, cộng theo thứ tự cũ tại mỗi đỉnh, ghi VBO và sao chép `gridObjects`. Chi phí thêm $O(V(1+N)+N)$ |
| Bộ nhớ CPU cho lưới | Vector tạm $O(V+I)$ mỗi lần gọi | Giữ `gridVertices`, `gridObjects`, $O(V+N)$ giữa các khung. Chỉ số tạm $O(I)$ trong `initGrid()` |
| Vẽ | Dòng 300–314 tra vị trí `viewProj` mỗi lần | Dòng 244 lưu `gridViewProjLocation` sau link. Dòng 397–411 vẫn cập nhật ma trận và vẽ mỗi khung |

Vòng cặp vật thể nằm trước lưới (B0 dòng 657–684, B1 dòng 799–833), có cấu trúc $O(N^2)$ ngay cả khi `Gravity=false`. Chỉ nhánh cập nhật vận tốc, vị trí và in console bị tắt. Phải giữ vòng lặp ấy. Trên GPU, [GLSL dòng 68–81, 138–176][gl1] có kiểm tra giao với tối đa `min(N,16)` vật thể được upload. Camera có thể thay đổi số bước thực thi mà không làm đổi lưới. Đây là các cơ chế cần phân biệt khi đọc thời gian toàn khung.

### 2.3. Công cụ trong lịch sử Git

[Commit cha `d1965d089ac594fa4c3d28a0450354c33515624c`][m0] còn bộ M0. `f5fef57` xóa chín tệp được theo dõi trong `benchmarks/`. Có thể kiểm tra bằng `git show d1965d0:benchmarks/README.md` và `git diff --stat d1965d0 HEAD -- benchmarks`, không cần đổi branch.

| Bằng chứng tại `d1965d0` | Phần dùng lại | Phần cần thay |
|---|---|---|
| [`configs/m0.json`, dòng 3–15][m0config] và [`capture_presentmon.ps1`, dòng 25–26, 105–180][m0capture] | Process mới, PID, cwd, hash executable/DLL/shader, cấu hình máy và log | M0 dùng `BlackHole3D_baseline` và `BlackHole3D`, cảnh tĩnh, 5 lượt mỗi bản, làm nóng 10 s, thu 30 s. Cấu hình cũ ghi C++17. Không mang các lựa chọn này sang B1 |
| [`normalize_presentmon.py`, dòng 26–99, 113–142][m0stats] | Kiểm tra dữ liệu, giữ raw và hash, công thức FPS theo tổng thời gian | M0 chọn một PID/swap chain, bỏ Present đầu, nội suy percentile kiểu 7. B1 dùng frame ID, bỏ 60 khung và tính nearest rank |
| [`verify_baseline.py`, dòng 25–49][m0verify] | Kiểm tra danh tính nguồn kể cả quy ước CRLF | Khóa cũ gồm B0 và shader **development**, thiếu B1. Khóa mới chỉ xét hai thư mục mốc, tách danh tính bộ thu |

[PresentMon 1.10, bảng cột CSV, `msBetweenPresents`][pm] và [M0 README, dòng 109–120][m0readme] mô tả khoảng giữa hai Present quan sát được. M0 không biết lúc vào/ra hàm C++, nhánh trả sớm hay nội dung VBO. Chỉ dùng PresentMon trong lượt profiling độc lập nếu cần kiểm tra nhịp trình bày. Không quy đổi khoảng Present thành `grid_ns`, `frame_ns` hoặc thời gian GPU. [`b1_reference.py`, dòng 14–45 ở nguyên mẫu `d0861d4`][dp] dùng DOP853 cho quỹ đạo, không thuộc lệnh `benchmark`.

## 3. Kiến trúc triển khai

| Phương án | Khả năng quan sát | Quyết định |
|---|---|---|
| Chạy hai executable gốc dưới PresentMon hoặc Visual Studio CPU Usage | Khoảng Present hoặc phân bố mẫu CPU. Khó đo một lần trả sớm, không có bản sao trạng thái theo khung | Dùng để giải thích bổ sung. Phân biệt [Total CPU và Self CPU trong Call Tree][vs] |
| Sửa hai snapshot hoặc duy trì hai bản sao C++ có chèn mã | Truy cập đủ dữ liệu nhưng phải đồng bộ thủ công, dễ lệch nguồn | Loại |
| Sinh translation unit trong cây build bằng một script với các điểm chèn đã khóa | Đọc trực tiếp `engine`, `camera`, `objects`, `viewProj` và đánh dấu đúng lệnh GL. Diff kiểm toán được | **Chọn cho cả hai bản** |

### 3.1. Cấu trúc và ranh giới thay đổi

```text
benchmarks/
  targets.cmake              # khai báo riêng các target đo
  b0_b1/protocol.json              # phiên bản, SHA mốc, cảnh, số khung, thứ tự, tiêu chí
  b0_b1/generate.py                # kiểm tra nguồn, sinh C++ và diff cho từng variant
  b0/generate.py        # sinh mã cho B0_initial, ngoài chín target của thí nghiệm B1
  b0/initial/capture.hpp        # đọc trạng thái tại λ = 0, không có trong timing
  b0/capture.py         # thu hoặc phân tích lại phiên λ = 0 độc lập
  b0_b1/replay.py                  # tạo bảng trạng thái đầy đủ theo frame
  common/startup.hpp                # dữ liệu trước main, điểm chèn lúc link chương trình
  b0_b1/capture.hpp                # replay, đồng hồ, bộ đếm, đọc ngược và xuất raw
  run.py                     # preflight, khởi chạy tuần tự, lưu manifest và log
  b0_b1/analyze.py                 # adapter B1 gọi blackhole-evaluation, xử lý ngoại tuyến
  b0_b1/report.py                  # bảng Markdown, CSV và hai hình SVG
  tests/test_protocol.py     # kiểm thử schema, ca âm, ghép cặp, thống kê
build/msvc-vs2026/generated/b1/<variant>/
  measured.cpp  changes.diff  source.json
benchmarks/results/<session_id>/
  plan.json  inputs/  build/  raw/  controls/  derived/
```

1. Thêm `option(BLACK_HOLE_B1_BENCHMARK ... OFF)` và `include(benchmarks/targets.cmake)` có điều kiện ở **CMakeLists.txt gốc**, sau các hàm hiện có. Gọi helper ngay tại thư mục gốc vì đường dẫn shader dùng `CMAKE_CURRENT_SOURCE_DIR`. Khi OFF, không tìm Python và không thêm target. Không đổi preset, `vcpkg.json`, startup project hay đường chạy mặc định.
2. Khi ON, tìm Python 3.10+ với thư viện chuẩn. Dùng `add_custom_command(OUTPUT ... DEPENDS ... VERBATIM)` theo từng variant, phụ thuộc source thật, script và protocol. Sinh đúng **một** `measured.cpp` cho mỗi snapshot. Để tránh nhiều project MSBuild ghi cùng đầu ra, dùng một `add_custom_target` cho mỗi variant với `DEPENDS` trỏ tới tệp sinh. Nối từng executable dùng tệp này với target sinh mã bằng `add_dependencies` theo [CMake 4.2, ví dụ `generate_table_csv`][cmakegen]. Dùng lại `add_black_hole_executable` và `add_black_hole_shaders` cho từng target đo. Chỉ trỏ về `src/baseline` hoặc `src/cpu_hotpath` theo bảng ở mục 1.
3. Tạo `B0_validation`, `B1_validation`, `B0_timing`, `B1_timing` và sau đó `B0_profile`, `B1_profile`. Dùng compile definitions riêng theo mode để loại hoàn toàn mã đọc ngược và profiling khỏi timing. Hai target phụ `B0_frame_only`, `B1_frame_only` là đối chứng của timing. `B1_negative_x` là đối chứng của validation. Dùng chung tệp sinh với các khối điều kiện tại điểm chèn, không có solver thứ hai trong bộ thu.
4. `generate.py` đọc blob ở SHA mốc bằng `git cat-file blob <sha>:<path>`, kiểm tra danh sách 7 tệp B0 và 4 tệp B1, từ chối tệp lạ, thiếu, symlink hoặc khác ngoài CRLF → LF. Khóa blob `black_hole.cpp` lần lượt là `926ac7c0cf6a9eb628ec27f29e000cec289a5c82` và `18c4127aff811c9a687dad456a9fcdf8ce00102b`. Dùng đoạn văn bản bao quanh lệnh làm điểm neo, yêu cầu đúng một khớp ở từng hàm, không chèn theo số dòng đơn thuần.
5. Chỉ trong tệp sinh, đổi chữ ký `int main()` thành `int main(int argc, char** argv)`, chèn header, hook và cờ đối chứng, thay đăng ký callback, giới hạn vòng lặp và xuất dữ liệu sau vòng lặp. Cho phép bỏ qua dispatch và quad ở 16 ca diagnostic không cần ảnh cuối, lưu kết quả `gridChanged()` và lookup lồng ở B0 vào biến tạm tại chỗ. Mỗi biểu thức gốc chỉ được đánh giá một lần, đúng nhánh. Phải kiểm tra phép gỡ các thay đổi khôi phục đúng nguồn đã chuẩn hóa. Lưu diff, hash generator, header, tệp sinh và compile definitions. Nếu lệch, dừng build. Kiểm tra lại nguồn và tài sản lúc preflight kể cả khi build tăng dần không sinh lại C++.
6. Khai báo các hook dùng trong thân hàm inline và đặt dữ liệu khởi động có khởi tạo tĩnh (`constinit`, kiểu đơn giản) trước định nghĩa `struct Engine`. Ghi nhận năm chuỗi shader tại `glShaderSource` trước khi xóa shader object, kiểm tra compile/link và lưu log lỗi. Có thể lưu chuỗi rồi để Python tính SHA-256 sau lượt. Ghi nhận riêng lookup B1 dòng 244 trước `main()`. Không đặt lại giá trị này khi mở phiên. Các hook cần kiểu đầy đủ của `Engine` được định nghĩa sau struct, trước `Engine engine`. Không phụ thuộc tham số CLI để thu sự kiện trước `main()`.

### 3.2. Ba chế độ, cùng đầu vào

| `mode` | Phần được bật | Dữ liệu dùng để kết luận |
|---|---|---|
| `validation` | `diagnostic` hoặc `original`, bộ đếm chi tiết, đọc ngược theo mục 5. `trace=true` chỉ biểu thị thu trạng thái kiểm tra | Tính tương đương và kiểm tra cơ chế |
| `timing` | `trace=false`, `instrumentation=primary`. Đồng hồ khung, đồng hồ lưới và một cờ ghi VBO. Đối chứng `frame_only` chỉ có đồng hồ khung | Chỉ `role=main` với `primary` đi vào bảng hiệu năng chính |
| `profile` | `trace=true`, thời gian công đoạn CPU, bộ đếm, tùy chọn GPU timestamp và công cụ hệ thống | Phân tích nguyên nhân, không ghép với timing |

```mermaid
flowchart TD
    S["Hai snapshot và shader đã khóa"] --> G["Sinh mã đo, lưu diff, build Release"]
    P["protocol.json"] --> I["Replay cố định và plan.json"]
    I --> R["run.py kiểm tra nguồn, máy, cwd, shader"]
    G --> R
    R --> V["validation B0 và B1"]
    V --> A["validation.py đối chiếu 19 + 3 ca và thử bộ phát hiện lỗi"]
    A -->|Thiếu hoặc sai| X["Giữ raw và lý do, chặn so tốc độ"]
    A -->|Đạt| T["timing theo cặp AB và BA"]
    A -->|Đạt| D["profile riêng khi cần"]
    T --> H["blackhole-evaluation kiểm tra từng lượt và ghép cặp"]
    D --> L["Bảng giải thích riêng"]
    H --> K["Thống kê, bảng và hình cho khóa luận"]
```

Giao diện dưới đây là hợp đồng triển khai mới. C++ không gọi Python trong frame loop. Python dùng `subprocess.run` với danh sách đối số, đường dẫn tuyệt đối, `cwd=exe.parent` và log riêng. Mỗi process chạy một scene, một mode, một variant. Exit code 0 chỉ xác nhận đã xuất đủ dữ liệu theo yêu cầu của process. Runner quyết định gate tương đương, blackhole-evaluation kiểm lại đầu ra và điều kiện tổng hợp theo phạm vi.

```text
run.py prepare    -> khóa build, máy, plan và inputs
run.py validate   -> chạy hai suite, đối chứng âm, gọi validation.py để quyết định
run.py timing     -> yêu cầu kết quả validation khớp, chạy lịch và frame_only
run.py profile    -> chạy độc lập, không cập nhật kết quả timing
<target>.exe --input <absolute.bin> --out <absolute_dir> --run-id <id> --scene <name> [--gpu off|on]
b1bench::load(path) -> các trạng thái trong RAM
b1bench::apply(state, camera, objects, Gravity) -> thay đầu vào của đúng một khung
b1bench::captureBuffers(engine) -> VBO và EBO sau generateGrid()
b1bench::captureGrid(engine, viewProj) -> uniform và ảnh lưới sau drawGrid()
b1bench::captureOriginal(engine) -> ảnh cuối rồi texture
b1bench::flush(path) -> ghi dữ liệu sau vòng lặp
analyze.py -> kiểm tra bằng chứng, tạo validation.csv, runs.csv và comparisons.csv
report.py  -> chỉ đọc dữ liệu đã kiểm tra và sinh báo cáo
```

Với validation, `--scene` nhận `diagnostic` hoặc `original`. Với timing và profile, nhận tên trong mục 7.1. Mode và variant do target quyết định và phải khớp với plan. `--gpu` chỉ dùng cho profile, mặc định `off`. Mọi lỗi trước khi có manifest hoàn chỉnh do runner ghi lại.

## 4. Replay theo frame

### 4.1. Trạng thái chuẩn và định dạng

B0 dòng 31–65, 122–149 và B1 dòng 32–73, 147–180 xác định trạng thái `S0`. Tạo một lần bằng `replay.py`. Dùng IEEE 754 binary32 cho trường `float`, ký hiệu `f32(v)` là làm tròn về kiểu đó. Kiểm tra bit với trường thực của chương trình ở đầu `main()` trước khi áp dụng replay. Không dùng con trỏ hay padding làm dữ liệu so sánh.

- Camera nhìn về `(0,0,0)`, `radius=f32(6.34194e10)`, `azimuth=0`, `elevation=f32(π/2)`. `dragging=panning=moving=false`, `Gravity=false`. FOV dọc 60°, near `1e9f`, far `1e14f`. Không cập nhật bằng sự kiện chuột.
- Ba phần tử theo thứ tự `A,B,H` dưới đây. Mọi `velocity=(0,0,0)`. Ký hiệu A, B, H chỉ định danh khi tạo tệp, không thêm trường vào `ObjectData`. `mH=f32(8.54e36)`, `rH=f32(2.0*6.67430e-11*mH/(299792458.0*299792458.0))`, tính biểu thức trung gian bằng binary64 như constructor. Không thay biến toàn cục `SagA`.

| Phần tử | `posRadius` (m) | `color` | `mass` (kg) |
|---|---|---|---|
| A | `(4e11,0,0,4e10)` | `(1,1,0,1)` | `f32(1.98892e30)` |
| B | `(0,0,4e11,4e10)` | `(1,0,0,1)` | như A |
| H | `(0,0,0,rH)` | `(0,0,0,1)` | `mH` |

Mỗi `inputs/<scene>.bin` chứa magic bốn byte ASCII `B1V1`, số khung `uint32`, rồi các record little-endian liên tiếp, không padding. Một record gồm `frame:uint32`, 6 `float32` theo thứ tự `target.xyz,radius,azimuth,elevation`, 4 `uint8` cho `dragging,panning,moving,Gravity`, `count:uint32` và `count` bộ 12 `float32` theo thứ tự `posRadius.xyzw,color.rgba,mass,velocity.xyz`. Dùng `record_id=frame`. Tệp `inputs/<scene>.json` ánh xạ từng ID đến tên ca (tên scene với timing) và `state_sha256` của toàn bộ record kể cả frame. Khi so hai khung lặp trong cùng suite, chỉ so phần trạng thái sau trường frame. Khóa cả hai tệp trong plan. Từ chối giá trị không hữu hạn, cờ ngoài 0/1, số lượng sai theo cảnh, dữ liệu thừa hoặc thiếu.

Nạp trước tất cả record, `reserve` đủ chỗ cho danh sách lớn nhất. Thay lời gọi `setupCameraCallbacks` tại B0 dòng 641, B1 dòng 782 bằng thiết lập replay. Giữ `glfwPollEvents()`, ghi cờ sự kiện đóng, thu nhỏ, đổi kích thước hoặc mất focus. Áp dụng **toàn bộ** record trước `glClearColor`. Giữ `glfwGetTime()` và `dt` gốc nhưng không dùng cho replay. Trong validation, tuần tự hóa lại trạng thái thực ngay trước `generateGrid()`, so bit với input. Trong timing, lưu chỉ số record thực vừa áp dụng và tra hash sau lượt. Không băm dữ liệu trên đường đo.

### 4.2. Ma trận `diagnostic`

Tạo mỗi dòng bằng cách giữ trạng thái dòng trước và thực hiện đúng thay đổi trong bảng, trừ khi có chỉ dẫn khôi phục. Camera ở `orbit` và `zoom` là tư thế sau thao tác, các cờ giữ nguyên. B0 luôn dựng, ghi VBO, EBO và tra `viewProj` một lần mỗi dòng. Cột “B1 dựng” cũng là kỳ vọng ghi VBO. Mỗi lần vẽ đều phải cập nhật `viewProj`.

| frame | Ca | Thao tác tạo record | B1 dựng | Ma trận so với trước | Ảnh hưởng theo mã, trước khi so B0 với B1 |
|---:|---|---|:---:|---|---|
| 0 | `initial` | `S0` | Có | Khởi tạo | Tạo topology và EBO |
| 1 | `static` | Giữ nguyên | Không | Giữ | Tái sử dụng |
| 2 | `orbit` | `azimuth=0.25`, `elevation=1.25` | Không | Đổi | Đổi phép chiếu lưới lên màn hình và hướng tia |
| 3 | `zoom` | `camera.radius=f32(5.5e10)` | Không | Đổi | Đổi vị trí camera |
| 4 | `y_only` | `A.posRadius.y=f32(1e10)` | Không | Giữ | Có thể đổi giao vật thể, không đổi độ cao lưới |
| 5 | `radius_only` | `A.posRadius.w=f32(5e10)` | Không | Giữ | Có thể đổi giao vật thể |
| 6 | `color_only` | `A.color=(0,1,1,1)` | Không | Giữ | Có thể đổi màu khi trúng vật thể |
| 7 | `velocity_only` | `A.velocity.x=1024` | Không | Giữ | Không gửi velocity tới shader, Gravity tắt |
| 8 | `x_only` | `H.posRadius.x=f32(1e10)` | Có | Giữ | Đổi trường độ cao, có thể đổi giao vật thể |
| 9 | `repeat_x` | Giữ đúng record 8 trừ frame | Không | Giữ | Phải giữ đúng VBO vừa cập nhật |
| 10 | `z_only` | `H.posRadius.z=f32(1e10)` | Có | Giữ | Đổi khoảng cách trong mặt X–Z |
| 11 | `mass_only` | `H.mass=f32(0.75*mH)` | Có | Giữ | Đổi `r_s` trong lưới, shader không dùng mảng `mass` |
| 12 | `reorder` | Đổi chỗ phần tử 0 và 2, thành `H,B,A` | Có | Giữ | Đổi thứ tự cộng và thứ tự thử giao |
| 13 | `add` | Nối bản sao B với `x=f32(-4e11)` | Có | Giữ | Tăng số phần tử lên 4 |
| 14 | `remove` | Bỏ phần tử cuối | Có | Giữ | Trở về đúng danh sách dòng 12 |
| 15 | `empty` | Danh sách rỗng | Có | Giữ | Mọi độ cao về 0, vẫn đủ đỉnh và chỉ số |
| 16 | `empty_static` | Giữ danh sách rỗng | Không | Giữ | Không tái tạo topology |
| 17 | `restore` | Khôi phục toàn bộ `S0` kể cả camera | Có | Đổi | Phải tái hiện dòng 0 |
| 18 | `restored_static` | Giữ nguyên | Không | Giữ | Tái sử dụng sau khôi phục |

Cột ảnh hưởng mô tả phụ thuộc dữ liệu, không yêu cầu một vật thể luôn nhìn thấy được. Ví dụ, đổi màu có thể không đổi pixel nào. Việc đổi thứ tự có thể giữ nguyên kết quả số ở một đỉnh dù vẫn phải dựng lại.

### 4.3. Ma trận `original`

Mở process mới, chạy đủ chuỗi render gốc. Không phát lại ngầm các dòng 3–7 của `diagnostic`.

| frame | Ca | Record | B0 dựng | B1 dựng | Bắt buộc so ở cùng frame |
|---:|---|---|:---:|:---:|---|
| 0 | `initial` | `S0` | Có | Có | Texture compute và ảnh cuối |
| 1 | `orbit` | Từ 0, đặt hai góc như `diagnostic[2]` | Có | Không | Texture compute và ảnh cuối |
| 2 | `x_only` | Từ 1, chỉ đặt `H.posRadius.x=f32(1e10)` | Có | Có | Texture compute và ảnh cuối |

Khóa đối chiếu là `(suite,frame,case_id,state_sha256)`. Hai ca `x_only` khác suite có đầu vào khác nhau. Không bắt ảnh của `orbit` hoặc `x_only` phải trùng với ảnh liền trước.

## 5. Kiểm chứng đầu ra trước khi đo

### 5.1. Điểm lấy dữ liệu bắt buộc

Cả hai suite lấy VBO, EBO, ma trận gửi/nhận và bộ đếm ở mọi frame. `diagnostic` lấy ảnh lưới cả 19 ca. Sau khi khôi phục GL state, tiếp tục compute và quad ở initial, orbit và mass_only. Giữ swap và poll cả 19 ca. `original` chạy trọn render, không lấy ảnh lưới. `original` không đọc gì giữa dispatch và quad. Dùng hàng pixel theo thứ tự trả về của OpenGL, gốc dưới trái, không lật, nén mất dữ liệu, đổi gamma, cắt biên hay bỏ alpha.

| Suite | Điểm lấy trong mỗi process | Phạm vi bắt buộc mỗi frame |
|---|---|---|
| Cả hai | Ngay sau `generateGrid()`, kể cả trả sớm. Đọc nội dung `gridVBO` và `gridEBO` thực tế | 676 bộ `(x,y,z)` binary32 theo thứ tự VBO, 2 500 `GLuint` 32 bit theo thứ tự EBO |
| Cả hai | Lưu 16 phần tử từ `glm::value_ptr(viewProj)` tại `glUniformMatrix4fv`. Đọc lại bằng `glGetUniformfv` sau `drawGrid()` với đúng location đã lưu | Hai dãy 16 binary32, column-major, `count=1`, `transpose=GL_FALSE`. Kiểm tra cả giá trị gửi và giá trị nhận |
| `diagnostic` | Ngay sau `drawGrid()`, trước mọi lệnh vẽ quad hoặc swap | `grid.rgba`, toàn bộ 800 × 600 × 4 = 1 920 000 byte |
| original và 3 ca diagnostic | Ngay sau `drawFullScreenQuad()`, trước `glfwSwapBuffers()` | `final.rgba`, toàn bộ 800 × 600 × 4 = 1 920 000 byte |
| original và 3 ca diagnostic | Sau khi lấy `final.rgba`, vẫn trước swap và trước lần `glTexImage2D` kế tiếp | `compute.rgba`, texture `engine.texture` mức 0, 200 × 150 × 4 = 120 000 byte |

**Đọc buffer và ma trận.** Kiểm tra `gridVAO` trỏ đúng buffer thuộc tính 0 và EBO, `gridIndexCount=2500`, stride `sizeof(glm::vec3)` và độ dài qua `GL_BUFFER_SIZE`. Bind lần lượt hai tên buffer vào `GL_COPY_READ_BUFFER` rồi dùng `glGetBufferSubData` từ offset 0 đến hết, khôi phục binding trước đó. Không thay EBO của VAO. Bỏ qua padding giữa các đỉnh khi tuần tự hóa xyz. Lưu 8 112 byte thành phần đỉnh, 10 000 byte chỉ số, 64 byte cho mỗi ma trận. Bắt location trả về từ lệnh gốc, không gọi `glGetUniformLocation` bổ sung để kiểm tra. Xem [OpenGL 4.3 Core, §6.7, tr. 68–69][buffers] và [`GetUniformfv`, tr. 148][uniform].

**Đọc pixel và đồng bộ.** Kiểm tra default framebuffer double-buffered, `GL_READ_FRAMEBUFFER=0` khi đọc, chọn `glReadBuffer(GL_BACK)`. Dùng bộ nhớ client với `GL_PIXEL_PACK_BUFFER` bằng 0, `GL_PACK_ALIGNMENT=1`, row length và hai skip bằng 0. Dùng `glReadPixels(0,0,800,600,GL_RGBA,GL_UNSIGNED_BYTE,...)`. Sau ảnh cuối, gọi `glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT)` rồi `glGetTexImage(GL_TEXTURE_2D,0,GL_RGBA,GL_UNSIGNED_BYTE,...)` trên texture vừa ghi. Khôi phục active texture, binding, read buffer và pack state. Các lần đọc đồng bộ về client có thể chặn CPU, không cần `glFinish()`. Xem [`ReadPixels`, tr. 453][pixels], [`GetTexImage`, tr. 211][tex] và [§7.12, tr. 138–139][barrier].

**Hai giới hạn của snapshot cần ghi trong báo cáo.**

1. B0 dòng 495, B1 dòng 610 chỉ dùng `GL_SHADER_IMAGE_ACCESS_BARRIER_BIT`. Quad dùng `texture()`. [§7.12][barrier] phân biệt truy cập image, texture fetch và đọc texture về CPU. Không thêm `GL_TEXTURE_FETCH_BARRIER_BIT`, fence hay đọc ngược giữa compute và quad để làm cho hai ảnh khớp. Barrier sau quad chỉ phục vụ lần đọc texture. Ảnh trùng trên một driver không chứng minh tính khả chuyển của đồng bộ gốc.
2. B0 dòng 219–223, 497–545, B1 dòng 262–266, 613–672 và GLSL dòng 5–28 có khác biệt tiềm tàng giữa layout C++ và `std140`. Với `sizeof(glm::vec4)=16`, `sizeof(float)=sizeof(int)=4`, CPU cấp 592 byte cho `Objects`. Layout đầy đủ với `mass[16]` stride 16 cần $16+2\cdot16\cdot16+16\cdot16=784$ byte. Shader hiện không dùng `mass`. Kiểm tra từng block active bằng `GL_UNIFORM_BLOCK_DATA_SIZE` so với `GL_BUFFER_SIZE` và ghi offset/stride, không suy ra kích thước driver báo từ phép tính. Không so byte padding, phần tử chưa dùng hoặc coi C++ `bool` là hợp đồng đóng gói GLSL. Xem [§7.6.2.2 quy tắc 4 và §7.6.3, tr. 124–126][ubo] và [numerical audit, dòng 50–54](../design/baseline_numerical_audit.md#L50-L54).

Nếu block active không đủ dung lượng, ghi `gl_status=UBO_UNDERSIZED` và cả hai kích thước. Theo §7.6.3 kết quả shader có thể không xác định. Khi có, `PASS` chỉ xác nhận sự trùng khớp quan sát được trên driver đang dùng. Khi đó chỉ được xét tỷ số CPU lưới sau khi đủ toàn bộ ca, hai phía cùng giới hạn và không có lỗi GL hay sai khác. Ghi `frame_valid=false`. Vẫn hiển thị thời gian khung, FPS và P99 đo được ở bảng chẩn đoán, không công bố $S_{\mathrm{frame}}$ cho trường hợp này. Không sửa layout trong bản đo.

### 5.2. Quy tắc so sánh và bộ đếm

Đối chiếu theo **thứ tự gốc** trước khi ghép. Mỗi artifact có đường dẫn, kích thước, kiểu, shape, SHA-256. Đọc đủ dữ liệu, kiểm tra miền chỉ số $[0,675]$, topology theo mục 2.2, giá trị hữu hạn và ma trận gửi/nhận. So từng thành phần bằng bit, kể cả dấu của 0, không dùng epsilon. Một đỉnh sai nếu bất kỳ thành phần nào sai. Một pixel sai nếu bất kỳ kênh RGBA nào sai. Lưu số phần tử sai, vị trí và hai giá trị sai đầu tiên, sai lệch tuyệt đối cực đại để chẩn đoán. Không chỉ so ảnh xem trước hoặc hash tổng.

- `PASS` yêu cầu đủ 19 cặp đỉnh, chỉ số, ma trận và ảnh lưới, đủ 3 cặp texture và ảnh cuối ở mỗi suite, **0 sai khác** trên mọi dữ liệu bắt buộc, đúng replay và đúng bộ đếm. Kiểm tra thêm `empty` phẳng, `restore` tái hiện `initial` và `repeat_x` tái hiện `x_only` của cùng suite.
- `FAIL` khi có dữ liệu sai, có lỗi OpenGL, location `-1`, sai thứ tự, sai loại hoặc sai bộ đếm. `MISSING` khi thiếu record, thiếu ảnh, thiếu hash hoặc tệp ngắn. Lưu mọi nguyên nhân nếu có nhiều lỗi. `NOT_REQUIRED` cho dữ liệu nằm ngoài suite, ví dụ ảnh cuối của diagnostic/static. Không biến thiếu dữ liệu thành 0 sai khác.
- Nếu chương trình thất bại trước `main()`, runner lưu stderr, exit code và manifest chưa hoàn thành. Không bắt đầu timing khi validation hoặc các kiểm thử phát hiện lỗi không đạt. Ràng buộc quyết định với SHA nguồn, diff, protocol, danh tính từng binary trong plan, shader, driver, máy và hash các input tương ứng. Thay đổi bất kỳ thành phần nào thì tạo phiên mới và kiểm tra lại.

Đếm tại lệnh thật, chỉ tính buffer lưới. Mỗi lần đi vào phần tính lại độ cao tính một `rebuild`, kể cả danh sách rỗng. Tách `initGrid`, `gridChanged` và lần trả sớm. Đếm `glBufferData` và cộng đối số `size` riêng cho VBO và EBO. Với một lần ghi, số byte yêu cầu là $676\,\mathrm{sizeof}(\mathrm{glm::vec3})$ và $2500\,\mathrm{sizeof}(\mathrm{GLuint})$. Đây là lượng dữ liệu gửi qua API, không suy ra lưu lượng bus, số lần driver cấp phát hay VRAM. Đối chiếu `rebuild == vbo_calls` ở mỗi frame cho hai snapshot này.

Đếm riêng `glGetUniformLocation(gridShaderProgram,"viewProj")` và `glUniformMatrix4fv`. Không tính lookup `screenTexture` ở B0 dòng 321, B1 dòng 420. Lưu `lookup_startup` một lần ở manifest, `lookup_delta` trong khung và `lookup_cumulative = lookup_startup + sum(lookup_delta)` đến hết khung. Lấy **giá trị lũy kế cuối**, không cộng các giá trị lũy kế. Với dữ liệu lịch sử cũng chỉ lấy dòng cuối từng process/suite.

| Nguồn | B0 · VBO / EBO / lookup | B1 · VBO / EBO / lookup | Diễn giải |
|---|---|---|---|
| Lịch sử, bản khung C.2, Bảng C.1, tr. 41, hồ sơ [17] tr. 35 | 19 / 19 / 19 | 9 / 1 / 1 | 19 ca trên Mesa llvmpipe, OpenGL 4.5, GCC 14.2 Release, mốc `2c2a34b`. Chỉ đối chiếu chuỗi tương ứng |
| Kỳ vọng theo mã, `diagnostic` mới | 19 / 19 / 19 | 9 / 1 / 1 | B1 dựng ở 0, 8, 10, 11, 12, 13, 14, 15, 17. Cả hai cập nhật giá trị ma trận 19 lần |
| Kỳ vọng theo mã, `original` mới | 3 / 3 / 3 | 2 / 1 / 1 | Mỗi bản cập nhật ma trận 3 lần. Mỗi process B1 có một lookup trong constructor |

Các dòng kỳ vọng là dữ liệu cho kiểm thử tự động. Ô kết quả Windows tại mục 10 phải do bộ thu điền.

### 5.3. Đối chứng âm bắt buộc

1. Chỉ trong `B1_negative_x` vô hiệu hóa đúng toán hạng `obj.posRadius.x != previous.posRadius.x ||` ở [B1 dòng 340][b1x]. Giữ nguyên z, mass, thứ tự và kích thước. Kiểm tra diff chỉ khác bản validation tại điều kiện này ngoài định danh target. Chạy đủ 19 ca, so với B0 chuẩn, không dừng ở sai khác đầu tiên.
2. Trước hết xác nhận B0 có ít nhất một đỉnh đổi từ `velocity_only` sang `x_only`. Bản lỗi phải giữ VBO cũ ở cả `x_only` và `repeat_x`, dẫn đến số đỉnh khác B0 **lớn hơn 0 ở từng ca**. Kiểm tra riêng sai khác ảnh lưới và bộ đếm. Không dùng số pixel lịch sử làm ngưỡng trên Windows. `z_only` phải kích hoạt cập nhật trở lại. Chỉ phát hiện bộ đếm sai mà bỏ sót đỉnh sai thì bộ kiểm tra chưa đạt.
3. Tạo hai bản sao dữ liệu kiểm thử độc lập. Bỏ `original/1/final.rgba` ở một bản, yêu cầu `MISSING`. Hoán vị hai dòng `x_only` và `repeat_x` trong CSV ở bản kia, yêu cầu `FRAME_ORDER` kể cả khi các giá trị hình học trùng nhau. Kiểm tra trực tiếp nguyên nhân sau khi ghi nhận manifest không khớp, không để bước sort che lỗi.
4. Đặt các bản lỗi trong `controls/`, `negative_control=true`. Kiểm thử của bộ phát hiện đạt khi quan sát đủ lỗi dự kiến. Các ca gây lỗi vẫn giữ trạng thái sai trong hồ sơ của chúng và luôn bị loại khỏi thống kê.

## 6. Phép đo và chi phí quan sát

### 6.1. Bảng điểm đo đối xứng

[`B0`][b0] và [`B1`][b1] trong bảng đều là `black_hole.cpp` ở đúng thư mục mốc. Ký hiệu **C** là chênh lệch `std::chrono::steady_clock::now()` trên luồng render, lưu ns nguyên. **G** là cặp `GL_TIMESTAMP`, lưu ns GPU. **Đ** là đếm sự kiện hoặc byte, không dùng đồng hồ. Một khoảng C phát sinh hai lượt đọc đồng hồ và lưu mẫu. Với hàm được gọi, đặt biên ngay trước câu lệnh gọi và ngay sau khi trả về.

| Điểm và dòng B0 / B1 | Biên bắt đầu → kết thúc | Mode, đồng hồ và đầu ra | Chi phí hoặc giới hạn |
|---|---|---|---|
| `main` 650–704 / 792–852 | Trước `glClearColor` → sau `glfwPollEvents` | timing, profile · C `frame_ns` | Gồm khoảng lưới, gửi lệnh, chặn trong driver, swap và poll. Loại replay, ghi mẫu sau khung và I/O |
| Vòng vật thể 657–684 / 799–833 | Trước vòng ngoài → sau vòng ngoài | profile · C `objects_ns` | Hai lần đọc C, gồm công việc còn lại khi Gravity tắt |
| `generateGrid` 690 / 837 | Trước `engine.generateGrid(objects)` → ngay sau trả về | timing, profile · C `grid_ns` | Gồm cả khởi tạo nếu có, kiểm tra, tính, cấp phát, upload, chờ driver, hủy biến cục bộ hoặc trả sớm |
| `initGrid` — / 351–352, thân 274–328 | Trước → sau lời gọi lần đầu | profile · C `init_grid_ns`, Đ `init_calls` | Nằm trong `grid_ns` khung 0. B0 ghi N/A, so bằng `grid_ns[0]` |
| `gridChanged` — / 353–354, thân 331–346 | Trước đánh giá → sau khi lưu kết quả bool, trước rẽ nhánh | profile · C `changed_ns`, Đ `changed_calls,early_return` | Không gọi lần hai. Khung khởi tạo không kiểm tra. Hai lần đọc có thể lấn át phép so |
| Ghi VBO 287–288 / 390–392, EBO 290–291 / 323–325 | Từng `glBufferData` từ khi gọi đến khi trả về | validation, profile · Đ `vbo_calls,ebo_calls,vbo_bytes,ebo_bytes`. profile thêm C `vbo_ns,ebo_ns` | Chi phí cập nhật bộ đếm và đồng hồ, đã nằm trong khoảng lưới. Timing chỉ đánh dấu VBO |
| Tạo ma trận 692–694 / 839–842 | Trước `lookAt` → sau `proj * view` | profile · C `matrix_ns` | Nằm ngoài `drawGrid` |
| `drawGrid` 695 / 843 | Trước → sau lời gọi | profile · C `draw_grid_ns` | Gồm cập nhật uniform và gửi lệnh vẽ, có thể chờ driver |
| `viewProj` 302–303 / 244, 400 | Bao lời gọi lookup gốc, đếm update tại `glUniformMatrix4fv` | validation, profile · Đ `lookup_delta,uniform_updates`. profile thêm C `lookup_ns` | B0 tách biểu thức lồng vào biến cục bộ đúng một lần. B1 ghi C ở startup, không cộng vào khung 0 |
| `dispatchCompute` 699 / 847 | Trước → sau lời gọi, bao cả barrier | profile · C `dispatch_cpu_ns` | Gồm `glTexImage2D`, upload UBO và gửi compute. Có thể đặt C con quanh 471–478, 482–484 / 588–593, 597–599 cho `texture_ns,ubo_ns` |
| `drawFullScreenQuad` 700 / 848 | Trước → sau lời gọi | profile · C `quad_cpu_ns` | Gồm lookup sampler và thay đổi GL state |
| `glfwSwapBuffers` 703 / 851, `glfwPollEvents` 704 / 852 | Trước → sau từng lời gọi | profile · C `swap_ns,poll_ns` | Swap gồm cả chi phí gọi và phần bị chặn, không cô lập chính xác thời gian đợi |
| `glDrawElements` 310 / 407, `glDispatchCompute` 492 / 607, `glDrawArrays` 324 / 423 | Một timestamp trước và một sau **từng lệnh GL** | profile tùy chọn · G `gpu_grid_ns,gpu_compute_ns,gpu_quad_ns` | Sáu query mỗi khung, có thể gây nhiễu. Khoảng compute không gồm upload hay barrier sau dispatch |

Không cộng cấp con với cấp cha, không cộng C với G. Dùng `grid_ns` so hai bản ở mọi khung, không đặt `init_grid_ns` hay `changed_ns` của B0 bằng 0. Đọc [Microsoft, `steady_clock`, Remarks][clock] về đồng hồ đơn điệu. C đo thời gian thực trôi qua phía CPU, kể cả khi luồng bị tạm dừng.

### 6.2. Vòng timing tối thiểu

```text
load_and_check_inputs()
allocate samples[360] and touch all pages
calibrate_clock_before()
for f = 0..359:
    apply(inputs[f])
    rebuilt = false
    t0 = steady_clock.now()
    clear_color_and_depth()
    original_clock_and_object_loops()
    g0 = steady_clock.now()
    engine.generateGrid(objects)
    g1 = steady_clock.now()
    original_view_projection_and_drawGrid()
    original_viewport_dispatchCompute_and_drawFullScreenQuad()
    glfwSwapBuffers(engine.window)
    glfwPollEvents()
    t1 = steady_clock.now()
    samples[f] = (f, applied_record_id, ns(g1-g0), ns(t1-t0), rebuilt, event_flags)
calibrate_clock_after()
flush_samples_and_logs()
```

Giả mã trên chỉ đặt biên cho mã gốc. Gán `rebuilt=true` ngay sau lệnh ghi `gridVBO` của cả hai bản, một lần mỗi lần ghi. Đối chiếu cờ với phép đếm ở validation. Không chạy lại `gridChanged()`, quét đỉnh, đọc GPU, bật query, thu trace, log console từng khung hay cấp phát bộ nhớ cho mẫu trong vòng lặp. Giữ nguyên cấp phát vốn có của mô phỏng. Không chèn `glFinish()`. Chuyển chênh lệch sang `std::chrono::nanoseconds` sau `t1`. Ghi riêng `frame_ns[0]` và `grid_ns[0]`. Thời gian tạo context, link, tra uniform trong constructor không nằm trong hai giá trị này.

### 6.3. Độ phân giải và nhiễu do bộ đo

- Trên chính luồng render, trước khung 0 và sau khung 359, lấy mỗi lần 10 000 cặp `now()` liên tiếp quanh một phạm vi rỗng có cùng cách lưu timestamp như lưới. Lưu tất cả chênh lệch, `steady_clock::period`, `is_steady`, tỷ lệ 0, giá trị dương nhỏ nhất, P50, P99 từng đợt. Dùng nearest rank. Đơn vị ns của tệp không bảo đảm độ phân giải 1 ns. Xem [Microsoft, *Acquiring high-resolution time stamps*, mục Resolution, Precision, Accuracy, and Stability][qpc].
- Quy tắc bảo thủ của `b1-v1` là lấy $L$ bằng giá trị lớn nhất trong hai P99 rỗng và hai giá trị dương nhỏ nhất. Nếu một đợt không có chênh lệch dương, ghi `CLOCK_UNRESOLVED`. Nếu có chênh lệch âm hoặc đồng hồ không đơn điệu, loại lượt. Không trừ $L$ khỏi bất kỳ mẫu nào.
- Giữ cả `grid_ns=0` có timestamp thật, báo tỷ lệ bằng 0 và tỷ lệ $\le L$. Khi trung bình phạm vi đang xét $\le L$ hoặc không xác định được $L$, ghi `BELOW_RESOLUTION` cho phạm vi ấy. Giữ giá trị thô dưới nhãn giới hạn, không báo tỷ số hay phần trăm tiết kiệm cho phạm vi đó. Không gộp nhiều lời gọi trong một khung để khuếch đại tín hiệu vì việc này thay đổi trạng thái cache của lưới.
- Kiểm tra ảnh hưởng điểm đo bằng hai cặp phụ cho **mỗi** variant và scene, cùng lịch 360/60, chạy `primary → frame_only` rồi `frame_only → primary`, process mới. Bản `frame_only` bỏ hai lần đọc đồng hồ lưới và cờ VBO. Tính chênh lệch trung bình khung và chênh lệch P99 theo chiều `primary` trừ `frame_only` trong mỗi cặp phụ. Đặt `instrumentation_sensitive=true` nếu độ lớn trung vị chênh lệch trung bình khung của một trong hai variant lớn hơn hoặc bằng độ lớn trung vị chênh lệch B0−B1 chính. Khi đó nêu rõ không tách được tác động nhỏ của B1 lên khung khỏi nhiễu đo. Không hiệu chỉnh số liệu bằng cách trừ đối chứng. Không đưa lượt phụ vào nhóm chính.

### 6.4. GPU và profiling mở rộng

Áp dụng [OpenGL 4.3 Core, §4.2.1 và §4.3, tr. 43–45][query]. Kiểm tra `GL_QUERY_COUNTER_BITS` cho `GL_TIMESTAMP`. Dành sẵn ba cặp query cho mỗi frame trong 360 khung để không ghi đè query chưa đọc. Nếu không hỗ trợ hoặc không cấp phát được, tắt riêng GPU timing và ghi lý do.

```text
glQueryCounter(start[f,stage], GL_TIMESTAMP)
original_GL_command()
glQueryCounter(stop[f,stage], GL_TIMESTAMP)
after frame f: try_read_pending_through(f - 8)
after loop: poll remaining queries for at most 2 s before destroying context
```

Chỉ đọc `glGetQueryObjectui64v(...,GL_QUERY_RESULT,...)` sau khi `GL_QUERY_RESULT_AVAILABLE` đúng ở cả hai đầu. Kiểm tra hiệu không âm và không vượt phạm vi bộ đếm, giữ timestamp thô và ID khung **phát** lệnh. Nếu chưa sẵn sàng sau hạn, tràn hoặc sai thứ tự, để trống và ghi `GPU_PENDING` hoặc `GPU_INVALID`. Báo số mẫu có dữ liệu trên 300 từng stage. Không nội suy, không báo tỷ số GPU cho chuỗi thiếu. Query không tạo ra mốc thời gian chung với đồng hồ CPU. Tránh suy ra độ trễ một tia bằng cách chia thời gian dispatch cho số tia hoặc số bước.

Khi cần giải thích kết quả, chạy thêm `profile` cho cùng scene, tách lần có query khỏi lần chỉ đo C. Dùng Visual Studio Performance Profiler CPU Usage với symbols và thông tin module, ghi rõ nếu dùng `MSVC-RelWithDebInfo`. Không trộn lượt đó vào Release. Theo bản khung §3.6 và §6.3.7, thu tài nguyên riêng bằng Windows Performance Monitor theo PID và adapter, chu kỳ đề xuất 1 s, lưu timestamp và số mẫu. Nếu cửa sổ dưới 10 mẫu, lặp lại scene ở lượt profiling dài hơn, đánh dấu từng chu kỳ. Báo trung bình theo thời gian và đỉnh.

| Chỉ số tùy chọn | Cách diễn giải |
|---|---|
| CPU utilization | $100\,\Delta(t_{\rm user}+t_{\rm kernel})/(L_{\rm cpu}\Delta t_{\rm wall})$, ghi số bộ xử lý logic $L_{\rm cpu}$ |
| GPU utilization | Ghi % từng engine, xác định engine bận nhất. Không cộng các engine có thể chạy song song |
| RAM và GPU memory | [Process Working Set][working] theo MiB. [Dedicated và Shared GPU memory][gpu] tách riêng, không cộng Shared vào RAM lần nữa. Thiếu bộ đếm ghi N/A và lý do |

## 7. Thiết kế thực nghiệm trên Windows x64

### 7.1. Cảnh và biến độc lập

Định nghĩa khóa lưới $K_f$ là danh sách **có thứ tự** các bộ `(posRadius.x,posRadius.z,mass)` sau khi áp dụng frame $f$, kể cả độ dài. Xét $d_f=[K_f\ne K_{f-1}]$ và $b_f$ là cờ thực tế dựng lại theo mục 6.2. Tính riêng tỷ lệ đầu vào đổi $q=\sum_{f=60}^{359} d_f/300$ và tỷ lệ dựng lại $p_v=\sum_{f=60}^{359} b_{v,f}/300$ cho từng variant $v$. Phải xét cả chuyển tiếp 59 → 60. Khởi tạo ở frame 0 không phải một mẫu thay đổi đầu vào.

**Quét một biến.** Giữ camera và ba vật thể như `S0`. Với $k\in\{0,1,5,10\}$, tính số nguyên $j_f=\lfloor fk/10\rfloor$. Chỉ đặt `objects[2].mass` bằng `mH` khi $j_f$ chẵn và `f32(0.75*mH)` khi lẻ. Giữ cố định `posRadius.w`, `SagA` và dữ liệu đĩa. Đặt từ giá trị gốc ở từng khung, không nhân dồn. Cách này buộc B1 kiểm tra đến phần tử cuối, không đổi hình cầu, màu hay camera mà compute sử dụng. Miền có lợi quan sát được gắn với vị trí phần tử thay đổi này.

**Camera.** Đặt $r=f\bmod60$, $u=\min(r,60-r)/30$. Từ `S0`, dùng `azimuth=f32(0.5*u)`, `radius=f32(f32(6.34194e10)*(1-0.125*u))`, giữ elevation ban đầu. Đặt `dragging=moving=true`, `panning=false` cho toàn cảnh này. Tính biểu thức trung gian bằng binary64 khi tạo tệp, phát lại bit đã lưu. Camera orbit và zoom theo chu kỳ, không thay đổi vật thể.

| `scene` | Loại cảnh | Kỳ vọng chuyển tiếp trong 300 khung | Kỳ vọng dựng B0 / B1 | Phân tích |
|---|---|---:|---:|---|
| `static` | Tĩnh, $k=0$ | 0 | 300 / 0 | Chi phí kiểm tra và trả sớm |
| `camera` | Chỉ camera | 0 | 300 / 0 | Ảnh hưởng của view và tập tia khi lưới được tái sử dụng |
| `mass10` | $k=1$ | 30 | 300 / 30 | Hỗn hợp 10% cập nhật |
| `mass50` | $k=5$ | 150 | 300 / 150 | Hỗn hợp 50% cập nhật |
| `mass100` | Lưới thay đổi liên tục, $k=10$ | 300 | 300 / 300 | Chi phí kiểm tra, tính lại và sao chép ngay cả khi không thể trả sớm |

`static` cũng là điểm 0% của phép quét. Không trộn `camera` vào đường quét. Các số đếm trong bảng là kỳ vọng từ công thức. Tính lại từ input đã giải mã và kiểm tra cờ VBO từng frame, kể cả warm-up. B0 phải dựng ở mọi khung, B1 phải dựng khi $f=0$ hoặc $d_f=1$. Nếu lệch, giữ raw, đánh dấu `REBUILD_MISMATCH`, không đổi nhãn cảnh theo kết quả thực tế.

Mô hình giải thích sau warm-up là $\bar t_{\mathrm{grid,B1}}=(1-p_{\mathrm{B1}})\bar t_{\mathrm{reuse}}+p_{\mathrm{B1}}\bar t_{\mathrm{rebuild}}$ với hai trung bình có điều kiện trong **cùng lượt**. Nhóm không có mẫu ghi N/A và chỉ dùng nhóm có mẫu. Không dùng hai đầu mút của đường quét để giả định chi phí ở các mức giữa.

### 7.2. Điều kiện ghép cặp

1. Khóa máy, Windows build, CPU, RAM, GPU/adapter, driver, phiên bản GL/GLSL, MSVC x64 Release, cờ tối ưu và floating-point, phiên bản dependency, màn hình, refresh rate, VRR, chế độ nguồn và trạng thái AC. Trong timing, dùng cùng phiên desktop, cùng chính sách driver, không chạy song song hai bản, không debugger, overlay, profiler hay tải nền chủ động. Ghi các gián đoạn. Không đặt ngưỡng phần cứng tùy đoán.
2. Kiểm tra `glfwGetWindowSize` và `glfwGetFramebufferSize` đều 800 × 600, viewport đầu tiên `(0,0,800,600)` vì `glViewport` gốc nằm **sau** lưới. Ghi cấu hình màu, depth, samples, double buffer. Kiểm tra texture thực và dispatch ở validation, ghi `cw,ch,groupsX,groupsY` tại lần dispatch đầu tương ứng. Mọi lượt cùng 200 × 150, FOV 60°, `Gravity=false`, cùng input theo scene. Cửa sổ hiển thị, không bị che, đổi kích thước hay thu nhỏ.
3. Trong binary đo, sau khi context hiện hành và trước frame 0 gọi `glfwSwapInterval(0)`. Cả hai bản thường không đặt swap interval. Kiểm tra lỗi GLFW, sự hỗ trợ `WGL_EXT_swap_control` và lấy `wglGetSwapIntervalEXT` qua `glfwGetProcAddress`. Ghi giá trị sau lần swap đầu tiên, ngoài đồng hồ, và sau khung 359 hoặc cuối suite. Yêu cầu cả hai bằng 0. Theo [GLFW, Buffer swapping][glfw] driver có thể ghi đè yêu cầu. Theo [WGL_EXT_swap_control, phần Additions to the WGL Specification][wgl], thay đổi áp dụng ở lần swap kế tiếp.
4. Lưu bằng chứng cấu hình VSync toàn hệ thống và theo tên từng executable, tắt giới hạn FPS, xác minh không có override bắt chờ. Getter chỉ xác nhận thiết lập của context. Nếu không xác nhận được, có override, hoặc nhịp khung cho thấy có thể bị khóa theo màn hình, ghi `VSYNC_UNVERIFIED` và kiểm tra riêng bằng profiling/PresentMon. Không dùng FPS cao hoặc một cột `SyncInterval` làm bằng chứng duy nhất. Không công bố cặp chính khi điều kiện VSync còn chưa rõ.

### 7.3. Lịch chạy

Chọn **6 cặp độc lập mỗi scene** để cân bằng thứ tự, cao hơn mức tối thiểu 5. Lập lịch trước khi đo. Duyệt vòng `j=1..6`, mỗi vòng chạy lần lượt `static, camera, mass10, mass50, mass100`. Trong mỗi scene chạy liền hai process, `j` lẻ B0 → B1, `j` chẵn B1 → B0. Chờ process đóng hoàn toàn rồi nghỉ 5 s trước process tiếp theo. Dùng cùng quy tắc cho mọi lượt. Có 30 cặp, 60 lượt chính theo kế hoạch, không tính kiểm tra nhiễu và profiling.

- Khởi động lại context, chương trình, lưới, camera, danh sách vật thể, bộ đếm và replay từ đầu mỗi lần. Không chạy trước một frame ẩn. Giữ toàn bộ **360 dòng 0–359**, loại **0–59** khỏi thống kê, lấy đúng **300 dòng 60–359**. Không lọc ngoại lệ hay chọn lượt nhanh nhất.
- Ghi riêng cặp bị ngắt, không dùng lại một nửa. Nếu chưa đủ 5 cặp hoàn chỉnh vì lỗi thu hoặc môi trường, chạy bù **cả cặp** với ID mới, cùng thứ tự của cặp lỗi và liên kết `replaces_pair_id`. Cho phép một lần bù mỗi cặp lỗi trong phiên. Không chạy bù vì tỷ số thấp, độ phân giải kém hay P99 cao. Nếu vẫn thiếu thì báo chưa đủ.
- Chạy đối chứng `frame_only` sau lịch chính. Mỗi kết quả chỉ được liên kết với validation cùng phiên theo mục 5.2. Phạm vi xác nhận ảnh là 19 + 3 ca đã nêu, không suy rộng thành đã so pixel ở cả 360 khung timing.

## 8. Hợp đồng dữ liệu và blackhole-evaluation

[Data Protocol](../../src/blackhole-evaluation/DU_LIEU.md) tách raw, hồ sơ phân tích và kết quả.
Các mục dưới đây chỉ áp dụng cho `benchmark`. `reference` chạy trên CPU; `initial` dùng
[schema riêng](../../src/blackhole-evaluation/configs/initial.json), không thêm lượt vào plan B1.

### 8.1. Schema raw b1-v1

JSON và CSV dùng UTF-8, số thập phân dùng dấu chấm, thời gian gốc là số nguyên ns, byte là số nguyên, cờ CSV nhận 0/1. Giá trị thiếu dùng JSON `null` hoặc ô CSV rỗng kèm `reason`. Không dùng 0, NaN hay vô cực thay cho thiếu. ID là chuỗi. `run_id` duy nhất toàn phiên, `pair_id` duy nhất theo cặp, `frame` là số nguyên bắt đầu từ 0. Mọi đường dẫn dữ liệu trong hồ sơ tính từ thư mục phiên.

**Trước khi chạy**, tạo `plan.json` với `schema_version=b1-v1`, `session_id`, `snapshot_sha`, `checkout_sha`, danh sách và hash input, cấu hình, lịch `(scene,pair_id,order,variant,run_id,role,mode,instrumentation)` và bản đồ target → binary. Lưu nguồn, generator, diff, shader, log build và thông tin toolchain trong `build/`. Chỉ định thư mục phiên mới. Một lần chạy bù có bản ghi bổ sung riêng, không sửa lịch ban đầu.

**Mỗi process** có `raw/<run_id>/manifest.json`, `stdout.log`, `stderr.log` và tệp theo mode. Đối chứng dùng cấu trúc tương tự dưới `controls/`. Runner ghi thông tin khởi chạy trước rồi đóng hồ sơ bằng manifest kết quả sau khi process thoát. Lập danh sách kích thước và SHA-256 của từng tệp, không tự băm chính manifest. Khóa hash các manifest trong `index.json` sau thu. Trước đó, ghi riêng `validation_gate.json` sau `validate` với `validation_id`, hash của plan, manifest validation, kết quả đối chứng âm và quyết định cho phép chạy. Runner phải kiểm tra lại các hash này trước timing và profile. Tệp gốc chỉ đọc khi phân tích.

Trường `role` nhận `validation`, `negative`, `main`, `overhead` hoặc `profile`. Cả hai thành viên của mỗi cặp kiểm tra nhiễu có `role=overhead`, cùng `pair_id` phụ và cùng variant, khác `instrumentation`. Dùng `role=negative` cho đối chứng âm. Hai nhóm này nằm dưới `controls/`. Chỉ `role=main` được xét cho hai tỷ số chính.

| Nhóm trong `manifest.json` | Trường bắt buộc |
|---|---|
| Định danh | `schema_version,session_id,run_id,pair_id,order,variant,snapshot_target,target,scene,suite,role,mode,instrumentation,trace,negative_control,plan_sha256` |
| Nguồn và build | `repository,branch,snapshot_sha,checkout_sha,dirty_paths,source_blob,source_sha256,generated_sha256,diff_sha256,collector_sha256,protocol_sha256,exe_sha256,dll_sha256,build_id`. `build_id` trỏ đến preset, CMake, compiler, flags, architecture, cấu hình và gói vcpkg trong `build/` |
| Shader và replay | `cwd,shader_source_sha256,shader_staged_sha256,shader_loaded_sha256,shader_loaded_lf_sha256,compile_status,link_status,input_sha256,index_sha256,record_count,validation_id`. Các hash shader là ánh xạ theo stage và chương trình |
| Máy | `machine_id,windows_build,cpu,logical_cpus,ram_bytes,gpu,adapter_id,driver,gl_vendor,gl_renderer,gl_version,glsl_version,power_plan,ac,display,refresh_hz,vrr,driver_override,evidence_path` |
| Tải và trình bày | `window,framebuffer,viewport,pixel_format,compute,groups,local_size,gpu_queries,fov_deg,gravity,object_count,swap_requested,swap_first,swap_last,vsync_status,ubo_sizes,gl_status`. Trường thay đổi theo ca tham chiếu record tương ứng |
| Thực thi | `pid,argv,start_utc,end_utc,exit_code,frames_expected,warmup,clock,calibration,lookup_startup,artifacts,status,reasons`. `calibration` chứa thông tin mục 6.3 và đường dẫn mẫu rỗng |

Các khóa không áp dụng được ghi `null` có giải thích, ví dụ `pair_id` ở validation và `validation_id` trước khi ra quyết định. Định danh B1 trong `variant` luôn là `B1`. Không dùng nhãn cũ để ghép với nguyên mẫu DP5.

**Các tệp theo khung** dùng khóa chung `run_id,variant,scene,mode,trace,frame,record_id,state_sha256,status,reason`. Với timing, `state_sha256` là hash record đã chọn theo ID, được tra sau lượt, không được ghi là hash đo lại từ bộ nhớ chương trình.

| Tệp | Cột bổ sung hoặc nội dung |
|---|---|
| `raw/<run_id>/validation.csv` | `suite,case_id,rebuild,init_calls,changed_calls,early_return,vbo_calls,ebo_calls,vbo_bytes,ebo_bytes,lookup_delta,lookup_cumulative,uniform_updates,artifact_index`. Chỉ mục trỏ đến `<suite>/<frame>/` chứa dữ liệu mục 5.1 |
| `raw/<run_id>/frames.csv` | `pair_id,role,instrumentation,warmup,frame_ns,grid_ns,rebuilt,event_flags`. Đối chứng `frame_only` để trống `grid_ns,rebuilt` |
| `raw/<run_id>/profile.csv` | Các cột C và Đ của mục 6.1, mỗi hàng một frame. Tách `startup.json` cho sự kiện trước vòng lặp |
| `raw/<run_id>/gpu.csv` | `stage,start_ns,stop_ns,elapsed_ns,available,read_frame`, khóa mở rộng bằng `stage`. Thiếu query ghi lý do ở đúng frame |
| `raw/<run_id>/resources.csv` | Tùy chọn, khóa riêng `run_id,pid,timestamp_ns,adapter_id,engine,counter,value,unit,period_ms,status,reason` |

**Dữ liệu dẫn xuất** ghi dưới `derived/<analysis_id>/` mới. Lưu phiên bản và hash mã phân tích, danh sách tệp nguồn cùng hash, lệnh chạy, định nghĩa và quy tắc làm tròn. Mọi số liệu hiển thị được tính từ dữ liệu chưa làm tròn.

| Tệp | Mỗi dòng và các trường tối thiểu |
|---|---|
| `validation.csv` | Một cặp ca. `validation_id,suite,frame,case_id,state_sha256,run_b0,run_b1,vertex_diff,index_diff,matrix_diff,uniform_diff,grid_pixel_diff,compute_pixel_diff,final_pixel_diff,counters_ok,missing,status,reason` |
| `runs.csv` | Một lượt. `run_id,pair_id,scene,variant,role,order,n_raw,n_used,grid0_ns,frame0_ns,input_changes,rebuilds,q,p,grid_mean_ms,reuse_mean_ms,rebuild_mean_ms,frame_mean_ms,avg_fps,p99_ms,clock_floor_ns,grid_zero_fraction,grid_valid,frame_valid,reason` |
| `comparisons.csv` | Một cặp kể cả cặp bị loại. `pair_id,scene,order,run_b0,run_b1,validation_id,config_sha256,delta_grid_ms,delta_frame_ms,delta_fps,delta_p99_ms,S_grid,S_frame,grid_valid,frame_valid,reason` |
| `scenes.csv` | Một scene và một metric. `scene,metric,unit,n_planned,n_attempted,n_valid,median,min,max,status,reason`. Thêm `variant` cho số đo riêng từng bản |
| `issues.json` | `run_id,pair_id,frame,scope,code,expected,observed,evidence_path` cho lỗi, mẫu thiếu, đối chứng âm và cảnh báo |
| `overhead.csv` | Một cặp phụ. `pair_id,scene,variant,run_primary,run_frame_only,delta_frame_ms,delta_p99_ms,status,reason`. Tổng hợp cờ `instrumentation_sensitive` trong báo cáo theo scene |
| `report.md` và hai SVG | Dữ liệu nguồn, tiêu chí, liên kết hồ sơ và các bảng mục 10 |

### 8.2. blackhole-evaluation kiểm tra điều kiện ghép

`analyze.py` chạy ngoại tuyến, đọc manifest, **tính lại** hash và kết quả từ tệp gốc. Không tin riêng trường `status` do process ghi. Đối với `role=main`, ghép chính xác hai thành viên của `(session_id,scene,pair_id)` theo plan. Mỗi bên phải là target được phép, đúng thứ tự khởi chạy, không chồng thời gian và không tái sử dụng `run_id`.

Tạo `config_sha256` bằng JSON khóa sắp tăng, UTF-8, không khoảng trắng ngoài chuỗi, không NaN, từ các trường chung đã xác minh. Bao gồm SHA mốc và checkout, protocol, phiên bản bộ thu chung, flags và dependency chung, năm hash shader thực nạp, input và index, scene, máy, nguồn điện, GL, màn hình, trạng thái VSync, kích thước, mode, trace, instrumentation, biên đồng hồ, 360/60. So từng trường để báo lý do khi khác. Không yêu cầu trùng PID, thời điểm, đường dẫn, tên target, hash C++ hoặc executable **giữa** B0 và B1. So các trường riêng này với đúng bản ghi đã khóa cho variant và mode. Kiểm tra tệp stage bằng byte với nguồn riêng, hash chuỗi thực nạp phải trùng giữa hai bên. Tính thêm `shader_loaded_lf_sha256` từ chính chuỗi này sau CRLF → LF để so với mục 2.1. Không cho khác biệt shader bị bỏ qua vì dùng chung tên file.

| Phát hiện | Xử lý ở blackhole-evaluation |
|---|---|
| Thiếu hoặc sai đầu ra, negative control không bắt lỗi, shader sai, compile/link lỗi, cấu hình chung thiếu hoặc khác, VSync chưa xác nhận | Khóa cả hai tỷ số, giữ lỗi và bằng chứng. Trường hợp block thiếu dung lượng xử lý riêng theo mục 5.1 |
| `role` khác `main`, `trace=true`, sai mode, `instrumentation` khác `primary`, dữ liệu đối chứng hoặc profiler chen vào | Không nhận làm timing chính |
| Thiếu, trùng, đảo khung, thừa dòng, `record_id` sai, không đủ warm-up, gián đoạn, `exit_code` khác 0 hoặc lệch cờ dựng | Loại lượt và cặp khỏi cả hai tỷ số, kể cả khi lỗi nằm ở warm-up. Không sort để sửa, không chèn mẫu |
| Thiếu một variant hoặc nhiều hơn một lượt cho cùng thành viên | Ghi `PAIR_INCOMPLETE` hoặc `PAIR_DUPLICATE`, không lấy lượt ở cặp khác thay thế |
| Đồng hồ lưới thiếu mẫu hoặc dưới ngưỡng | Không có $S_{\mathrm{grid}}$. Có thể giữ $S_{\mathrm{frame}}$ nếu chuỗi khung độc lập đầy đủ |
| Thời gian khung thiếu, bằng 0 hoặc dưới ngưỡng | Không báo FPS, P99 hoặc $S_{\mathrm{frame}}$ cho lượt chưa đủ. Chỉ giữ so sánh lưới nếu tất cả ID và dữ liệu lưới còn hợp lệ |
| Thời lượng âm, thứ tự timestamp vô lý, `grid_ns > frame_ns` khi có đủ hai đồng hồ | Lỗi toàn vẹn phép đo, loại cả lượt |
| Thiếu GPU timestamp hoặc counter tùy chọn | Ghi số mẫu có dữ liệu và N/A kèm lý do cho phần thiếu. Không hủy timing CPU |

### 8.3. Thống kê từng lượt và từng cặp

Với $F=300$, đặt $g_f=\mathrm{grid\_ns}_f/10^6$ và $t_f=\mathrm{frame\_ns}_f/10^6$. Cộng bằng số nguyên ns trước khi chia để tránh làm tròn từng khung. Theo bản khung (3.1), §3.4, tr. 7,

$$
\bar g=\frac{\sum_f g_f}{F},\qquad
\bar t=\frac{\sum_f t_f}{F},\qquad
\mathrm{Average\ FPS}=\frac{1000}{\bar t},\qquad
P99=t_{(\lceil0.99F\rceil)}=t_{(297)}.
$$

Dãy $t_{(i)}$ sắp tăng, đánh số từ 1, nên trong Python dùng `sorted(frame_ns)[296] / 1e6`. Chỉ sort bản sao sau khi kiểm tra chuỗi frame. Không lấy trung bình FPS tức thời hoặc percentile nội suy. Average FPS ở đây phản ánh tốc độ theo biên khung đã định, không đo số khung thực sự hiển thị trên màn hình.

Với cặp $j$, dùng cùng 300 frame ở mỗi phía,

$$
S_{\mathrm{grid},j}=\frac{\bar g_{0,j}}{\bar g_{1,j}},\qquad
S_{\mathrm{frame},j}=\frac{\bar t_{0,j}}{\bar t_{1,j}}.
$$

`delta_grid_ms` và `delta_frame_ms` lấy B0 trừ B1, `delta_p99_ms` cũng lấy B0 trừ B1. `delta_fps` lấy B1 trừ B0. Giá trị dương biểu thị cải thiện. Nếu báo phần trăm giảm thời gian, dùng $100(1-\bar t_1/\bar t_0)$ cho đúng phạm vi, chỉ khi cả hai trung bình phân giải được.

```text
for run in plan:
    check_manifest_artifacts_and_identity(run)
    if primary_timing(run):
        require raw.frame == [0, 1, ..., 359] in arrival order
        require replay ids, warmup flags and rebuild pattern match plan
        measured = raw[60:360]
        summarize each complete clock independently on measured
        preserve startup, zero counts and invalid scopes
for pair in planned_and_replacement_pairs:
    check membership, order, validation_id and common configuration
    for scope in (grid, frame):
        if both members eligible for scope and means above their clock floors:
            save ratio of means and signed differences
        else:
            save null and all reasons
for scene, scope:
    summarize all eligible pairs by median, minimum, maximum and count
    publish headline comparison only if count >= 5
```

Đơn vị lặp độc lập là **cặp chạy**. Mỗi tỷ số có trọng số như nhau. Nếu số lượng chẵn, trung vị là trung bình hai giá trị giữa. Báo từng cặp, tách kiểm tra theo AB/BA và số cặp bị loại theo nguyên nhân. Với mỗi chỉ số riêng từng bản, dùng cùng tập cặp hợp lệ của phạm vi đó. Không chia hai trung vị, gộp tất cả frame của nhiều lượt để tính P99, hoặc xem 300 khung là 300 phép lặp độc lập. Dưới 5 cặp, giữ thống kê chẩn đoán kèm `INSUFFICIENT_PAIRS`.

### 8.4. Hợp đồng với blackhole-evaluation

`b1-v1` lưu chứng cứ process. Một số trường manifest được nhóm trong `machine`, `binary`, `startup`
và `calibration`. Tệp startup.txt ghi các giá trị context gốc, `samples.csv` và `queries.csv` do C++ xuất.
Runner bổ sung ID, hash và cờ warm-up vào CSV cùng thư mục, không tính FPS trong collector.
`run.py validate` gọi `grid.fresh()` ngay sau khi ghép ca. Khi phân tích lại, adapter kiểm hash
và đối chiếu lại từ artifact rồi gọi CLI, không dùng nhãn MATCH có sẵn làm bằng chứng.

[DU_LIEU.md](../../src/blackhole-evaluation/DU_LIEU.md) chốt format `R0-sketch-1`. Chỉ `core/timing.py` tính FPS, P99
và tỷ số B0/B1. Đầu vào dùng `src/blackhole-evaluation/inputs/<session>/<analysis>/<scene>/`, báo cáo riêng từng cảnh
dùng `src/blackhole-evaluation/results/<session>/<analysis>/<scene>/`. Bảng `comparisons.csv` trong derived chứa từng cặp,
còn blackhole-evaluation dùng `pairs.csv` cho từng cặp và `comparisons.csv` cho tổng hợp. Raw luôn giữ nguyên.
Mẫu dưới sàn không được trừ hay thay bằng 0. Các lỗi cấu trúc được lưu ở `issues.json` và loại cả cặp.
Dữ liệu profile không vào `frames.csv` của blackhole-evaluation.

## 9. Quy trình PowerShell

Từ gốc repo, dùng Windows x64, Visual Studio 2026, CMake 4.2+, Python 3.10+ và `VCPKG_ROOT` thật.
Đóng profiler, overlay và tác vụ nền chủ động. Để cửa sổ hiện, giữ focus, không đổi nguồn điện,
kích thước hay thiết lập display giữa các lượt. Chỉ chạy một runner mỗi lần. Không sửa checkout
hoặc rebuild trong phiên đang thu.

### 9.1. Kiểm tra nguồn, build và test

```powershell
$ErrorActionPreference = 'Stop'
function Invoke-B1Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with $LASTEXITCODE" }
}
if (-not $env:VCPKG_ROOT -or
    -not (Test-Path -LiteralPath (Join-Path $env:VCPKG_ROOT 'scripts/buildsystems/vcpkg.cmake'))) {
    throw 'Check VCPKG_ROOT'
}
$base = 'f5fef575128729595c6e8fa7d01d06db9240570c'
function Test-B1Snapshot {
    Invoke-B1Checked git @('branch','--show-current')
    Invoke-B1Checked git @('rev-parse','HEAD')
    Invoke-B1Checked git @('status','--short')
    Invoke-B1Checked git @('diff','--exit-code',$base,'--','src/baseline','src/cpu_hotpath')
    Invoke-B1Checked git @('diff','--cached','--exit-code',$base,'--','src/baseline','src/cpu_hotpath')
    Invoke-B1Checked git @('ls-files','--others','--exclude-standard','--','src/baseline','src/cpu_hotpath')
    Invoke-B1Checked python @('benchmarks/b0_b1/generate.py','--check')
}
Test-B1Snapshot
$before = Get-ChildItem src/baseline,src/cpu_hotpath -Recurse -File -Force | Get-FileHash
Invoke-B1Checked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=OFF')
Invoke-B1Checked cmake @('--build','--preset','MSVC-Release','--parallel','4')
Invoke-B1Checked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=ON') |
    Tee-Object -FilePath build/b1-config.log
Invoke-B1Checked cmake @('--build','--preset','MSVC-Release','--parallel','4') |
    Tee-Object -FilePath build/b1-build.log
Invoke-B1Checked cmake @('--build','--preset','MSVC-Release','--parallel','4') |
    Tee-Object -FilePath build/b1-incremental.log
$env:B1_GL_TESTS = '1'
Invoke-B1Checked python @('-m','unittest','discover','-s','benchmarks/tests','-v')
Remove-Item Env:B1_GL_TESTS
```

Test toàn bộ công cụ cần NumPy và SciPy. Dùng Python 3.12 hoặc môi trường đã cài đúng `requirements.txt`.
Nếu chưa có `build/evaluation`, tạo bằng `Invoke-B1Checked py @('-3.12','-m','venv','build/evaluation')`
và cài bằng `Invoke-B1Checked build/evaluation/Scripts/python.exe @('-m','pip','install','-r','src/blackhole-evaluation/requirements.txt')`.

```powershell
Push-Location src/blackhole-evaluation
try { Invoke-B1Checked ../../build/evaluation/Scripts/python.exe @('-m','unittest','-v') }
finally { Pop-Location }
```

### 9.2. Kiểm chứng và đo

Để mở timing cần tự xác minh trong bảng điều khiển driver, lưu ảnh hoặc bản xuất
PNG, JPG, PDF hoặc ZIP vào `build/`. Cùng thư mục, lập `driver.json` từ bằng chứng.
Ví dụ cấu trúc dưới đây chỉ dùng khi đúng thiết lập thật. VRR nhận on, off hoặc unsupported.
Ghi đầy đủ các EXE đã chọn. Nếu driver ép chờ hoặc giới hạn FPS, không xác nhận application.
Runner kiểm tra khai báo, lưu file, khóa hash và kiểm tra getter WGL. Người thu chịu trách nhiệm
đối chiếu nội dung ảnh và nhịp trình bày nếu nghi bị khóa theo refresh rate.

```json
{
  "global": "application", "fps_limit": false, "vrr": "off",
  "evidence": "driver-screenshots.zip",
  "applications": {
    "B0_validation.exe": "application", "B1_validation.exe": "application",
    "B1_negative_x.exe": "application",
    "B0_timing.exe": "application", "B1_timing.exe": "application",
    "B0_frame_only.exe": "application", "B1_frame_only.exe": "application",
    "B0_profile.exe": "application", "B1_profile.exe": "application"
  }
}
```

```powershell
$id = [guid]::NewGuid().ToString('N')
$session = Join-Path $PWD "benchmarks/results/$id"
$runner = 'benchmarks/run.py'
$prepare = @($runner,'prepare','--session',$session,'--build','build/msvc-vs2026',
             '--protocol','benchmarks/b0_b1/protocol.json','--with-profile')
if (Test-Path -LiteralPath 'build/driver.json') { $prepare += @('--driver','build/driver.json') }
Invoke-B1Checked python $prepare
Invoke-B1Checked python @($runner,'validate','--session',$session)
Invoke-B1Checked python @($runner,'timing','--session',$session)
```

Nếu thiếu bằng chứng, `validate` vẫn chạy bộ kiểm chứng. Khi `equivalent=true`
và `timing_allowed=false`, mã 2 kèm `VSYNC_UNVERIFIED` khóa timing. Chuyển đến §9.3
để xem validation. Muốn mở khóa phải chuẩn bị phiên mới với bằng chứng thật.
Nếu `equivalent=false`, kiểm tra `validation_gate.json`, manifest và stderr.
Một phiên có lượt bị ngắt giữ cả hai nửa cặp, ghi lượt bù vào `index.json`.
Mã khác 0 không xóa dữ liệu. Chạy phân tích trên phần đã thu để đọc lỗi.

Profile dùng process riêng sau khi đạt tương đương và kiểm lại gate. Có thể dùng phiên
riêng với cùng các bước prepare, validate. Chọn `--gpu off`, `on` hoặc `if-supported`
(cả hai). Thêm `--scene static` để chẩn đoán riêng một cảnh. Dùng Performance Monitor
tạo Data Collector Set mỗi giây cho Process/ID Process, % Processor Time, Working Set,
GPU Engine/Utilization Percentage và GPU Process Memory/Dedicated Usage, Shared Usage.
Chọn instance theo PID ở manifest và LUID adapter, tách engine, lưu log ngoài raw.
Ghi N/A nếu không ánh xạ được. Đọc cách tổng hợp ở §6.4.

```powershell
Invoke-B1Checked python @($runner,'profile','--session',$session,'--gpu','if-supported')
```

### 9.3. Phân tích, đọc lại và trả cấu hình

```powershell
function New-B1Analysis {
    param([string]$AnalysisId)
    $common = @('--session',$session,'--analysis-id',$AnalysisId)
    & python benchmarks/b0_b1/analyze.py @common
    $analysisExit = $LASTEXITCODE
    $derived = Join-Path $session "derived/$AnalysisId"
    if ($analysisExit -ne 0) {
        Get-Content -LiteralPath "$derived/issues.json"
        if (-not (Test-Path -LiteralPath "$derived/analysis.json")) { throw 'Analysis blocked' }
        Write-Warning "Incomplete data, analysis exit $analysisExit"
    }
    Invoke-B1Checked python (@('benchmarks/b0_b1/report.py') + $common)
    Start-Process "$derived/dashboard.html"
}
$analysis = 'main'
New-B1Analysis $analysis
Invoke-B1Checked python @('src/blackhole-evaluation/blackhole_evaluation.py','benchmark','--experiment',"inputs/$id/$analysis/static/experiment.json")
New-B1Analysis 'review'
Invoke-B1Checked cmake @('--preset','msvc-vs2026','-DBLACK_HOLE_B1_BENCHMARK=OFF')
Test-B1Snapshot
$after = Get-ChildItem src/baseline,src/cpu_hotpath -Recurse -File -Force | Get-FileHash
if (Compare-Object $before $after -Property Path,Hash) { throw 'Snapshot byte change' }
```

Mỗi ID mới chỉ tạo dữ liệu dẫn xuất và đầu vào/kết quả blackhole-evaluation mới. `report.py` từ chối
ghi đè báo cáo. `analysis.json` nối chỉ mục raw với mã thoát và đường dẫn dashboard
từng cảnh. `files.json` khóa các bảng đầu vào của bước report. Mở dashboard JSON để
đọc giá trị không làm tròn. Điểm vào mới giữ các lệnh cũ và không đọc đường dẫn bên ngoài `src/blackhole-evaluation/`.

## 10. Bảng và hình cho khóa luận

Đặt các bảng sau liền nhau trong báo cáo cho từng máy, kèm SHA, `session_id`, `validation_id`, `analysis_id` và đường dẫn raw. Dấu — là chưa đo. N/A phải kèm lý do. Các bảng dưới đây là mẫu trống. Xem số quan sát trong từng phiên.

**Bảng A · Tương đương đầu ra**

| Suite | Số cặp đủ / yêu cầu | Đỉnh sai | Chỉ số sai | Phần tử ma trận sai | Pixel lưới sai | Pixel compute sai | Pixel cuối sai | VBO / EBO / lookup của B0 và B1 | Trạng thái |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| diagnostic | — / 19 | — | — | — | — | — (3 ca) | — (3 ca) | — | NOT RUN |
| original | — / 3 | — | — | — | N/A | — | — | — | NOT RUN |

N/A trong bảng A chỉ các artifact không bắt buộc của suite. Tính tổng sai khác trên toàn bộ ca đủ dữ liệu, liệt kê riêng ca thiếu, lỗi GL và kết quả phát hiện `x_only`, `repeat_x`, thiếu ảnh, đảo thứ tự. Không hòa dữ liệu đối chứng âm vào bảng A.

**Bảng B · Theo từng lượt, cùng cấu trúc với Bảng 6.9 của bản khung**

| Scene, pair_id, run_id | Bản | $q$ / $p_v$ | Khung 0 · grid / frame (ms) | CPU lưới (ms/lần) | Frame (ms) | Average FPS | P99 (ms) | GPU compute (ms, profile riêng) |
|---|---|---|---|---:|---:|---:|---:|---:|
| — | B0 | — | — | — | — | — | — | — |
| — | B1 | — | — | — | — | — | — | — |

**Bảng C · So sánh ghép cặp**. Mỗi ô số ghi trung vị [min, max]. Các cột $n$ đếm cặp hợp lệ theo phạm vi. Kèm bảng từng cặp và lý do loại.

| Scene | $n_{\rm grid}$ | Δ CPU lưới (ms/lần) | $S_{\rm grid}$ | $n_{\rm frame}$ | Δ frame (ms) | $S_{\rm frame}$ | Δ FPS | Δ P99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| static | — | — | — | — | — | — | — | — |
| camera | — | — | — | — | — | — | — | — |
| mass10 | — | — | — | — | — | — | — | — |
| mass50 | — | — | — | — | — | — | — | — |
| mass100 | — | — | — | — | — | — | — | — |

**Hình 1 · CPU lưới theo tỷ lệ dựng lại.** Trục X là $100p_{\mathrm{B1}}$ thực đo, trục Y là trung bình ms/lần của từng lượt, hai đường B0 và B1 ở **cùng input**. Ghi cả $q$ và $p_{\mathrm{B0}}$ ở chú thích để không hiểu nhầm B0 cũng tái sử dụng lưới. Dùng bốn điểm quét ở mục 7.1, hiển thị từng lượt, trung vị và khoảng min–max. Đánh dấu riêng điểm dưới ngưỡng, không nối qua mức thiếu.

**Hình 2 · Frame time và P99 theo cảnh.** Dùng năm nhóm cảnh, hai màu B0/B1. Hai ô đồ thị cùng trục X, trục Y tính bằng ms, lần lượt biểu diễn trung bình khung và P99 tính trong từng lượt. Vẽ trung vị và min–max, ghi số cặp. Không đặt FPS lên trục phụ. Báo FPS bên cạnh trong bảng B.

**Cách kết luận.** $S>1$ có lợi cho B1, $S=1$ ngang nhau, $S<1$ B1 chậm hơn. Dải min–max cắt 1 cho thấy thứ tự chưa ổn định, không phải khoảng tin cậy. Theo §3.6 của bản khung, chỉ khoanh khoảng chuyển khi hai mức kề đổi phía so với 1 và mức kế tiếp xác nhận phía mới. Áp dụng đối xứng cho trường hợp mất lợi thế khi $p$ tăng. Nếu thiếu mức kế tiếp hoặc luôn cùng phía, báo đúng các mức quan sát. Không nội suy một điểm giao chính xác. Nếu cần thu hẹp khoảng, mở phiên mới và thêm mức giữa đã chốt trước, thay $k/10$ bằng phân số tương ứng trong công thức mục 7.1.

Nếu $S_{\rm grid}>1$ nhưng $S_{\rm frame}$ gần 1, so độ lớn tuyệt đối của Δ grid với frame, rồi xem `draw_grid_ns`, `swap_ns` và thời gian GPU ở profile. GPU, hàng đợi driver hoặc phần chờ có thể chi phối. Khi lưới đổi liên tục, B1 vẫn phải kiểm tra, làm phẳng, tính lại, tải VBO và sao chép danh sách. Nếu B1 chậm hơn, kiểm tra các chi phí này, thứ tự chạy, P99 và nhiễu trước khi quy kết. Hai snapshot thay đổi nhiều thao tác CPU cùng lúc, nên cặp này chỉ tách được đóng góp của **cả nhóm** CPU Hot Path Optimization. Không gán phần trăm tăng tốc riêng cho từng tối ưu.

## 11. Nghiệm thu và thứ tự triển khai

### 11.1. Checklist nghiệm thu cho bản triển khai

- [ ] `git diff` và danh sách tệp xác nhận hai snapshot nguyên vẹn. Khi option OFF, build và chạy thường giữ nguyên. Đổi thử một điểm neo trên fixture phải làm bước sinh thất bại.
- [ ] Kiểm tra thư mục chạy, binary, DLL, từng shader stage, trạng thái compile/link, viewport đầu tiên, kích thước UBO và VSync. Thử shader stage sai hoặc thiếu phải bị chặn trước timing.
- [ ] Kiểm tra đầu vào từng record, đúng thứ tự 19 + 3 ca, đủ artifact, 0 sai khác, đúng lookup trước `main()`, đúng update mỗi lần vẽ và đúng số byte theo ABI.
- [ ] Đối chứng bỏ so sánh x bị bắt ở cả hai khung. Thiếu ảnh và đảo thứ tự có mã lỗi riêng. Thử thêm khung trùng, thiếu khung warm-up, thiếu một bản, bật trace, khác hash và mẫu dưới độ phân giải.
- [ ] Chạy thử parser trên dãy kiểm thử số nguyên 1–300, xác nhận P99 có hạng 297. Kiểm tra FPS từ tổng thời gian, trung vị số cặp chẵn, chia cho 0, mẫu GPU thiếu và việc loại đối chứng. Không đưa fixture vào dataset thực nghiệm.
- [ ] Kiểm tra năm scene, đủ 360 ID mỗi lượt, đúng 60/300, đúng chuyển tiếp 59 → 60 và tỷ lệ dựng thực tế. Lưu startup, lịch AB/BA, hiệu chuẩn và đối chứng chi phí đo.
- [ ] Chỉ công bố từng phạm vi khi đủ điều kiện và tối thiểu 5 cặp. Truy được từng điểm về manifest và raw, tái tạo thống kê từ thư mục chỉ đọc, ghi rõ dữ liệu thiếu và kết quả bất lợi.

### 11.2. Thứ tự triển khai theo tệp

1. **`benchmarks/b0_b1/protocol.json`, `replay.py`, `tests/test_protocol.py`** — khóa mốc, schema, chuỗi 19 + 3, năm scene, lịch và kiểm thử chuyển tiếp, hash, thống kê.
2. **`generate.py`, `startup.hpp`, `targets.cmake`, `CMakeLists.txt`** — thêm option mặc định OFF, kiểm tra danh tính nguồn, sinh diff và build hai target validation từ đúng snapshot. Xác nhận đường chạy thường.
3. **`capture.hpp`, `run.py`, `analyze.py`** — hoàn thành validation, bộ đếm trước `main()`, đọc ngược, đối chiếu và `B1_negative_x`. Chưa mở timing khi bộ phát hiện lỗi chưa đạt.
4. **`capture.hpp`, `targets.cmake`, `run.py`** — thêm hai target timing và hai đối chứng `frame_only`, hiệu chuẩn, bộ nhớ mẫu, manifest, thu 360 khung và lịch ghép cặp.
5. **`analyze.py`, `report.py`, `tests/test_protocol.py`** — kiểm tra độc lập từng phạm vi, sinh bảng A–C và hai hình. Đây là mốc tối thiểu có thể bàn giao phép đo B0/B1.
6. **`targets.cmake`, `capture.hpp`, `run.py`, `analyze.py`** — bổ sung profile các công đoạn, GPU timestamp đọc trễ và dữ liệu tài nguyên khi cần. Dùng adapter ở §8.4.

[head]: https://github.com/quocthaile/black_hole/tree/f5fef575128729595c6e8fa7d01d06db9240570c
[snapshot]: https://github.com/quocthaile/black_hole/tree/2c2a34b6a953a7f5bd1b9e9e57ca27c86af39cb8
[cmake]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/CMakeLists.txt#L1-L60
[presets]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/CMakePresets.json#L9-L37
[readme]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/README.md#L64-L142
[b0]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/baseline/black_hole.cpp
[b1]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/cpu_hotpath/black_hole.cpp
[b1x]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/cpu_hotpath/black_hole.cpp#L331-L346
[gl0]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/baseline/geodesic.comp
[gl1]: https://github.com/quocthaile/black_hole/blob/f5fef575128729595c6e8fa7d01d06db9240570c/src/cpu_hotpath/geodesic.comp
[m0]: https://github.com/quocthaile/black_hole/tree/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks
[m0config]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks/configs/m0.json#L3-L15
[m0capture]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks/scripts/capture_presentmon.ps1#L25-L180
[m0stats]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks/scripts/normalize_presentmon.py#L26-L142
[m0verify]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks/scripts/verify_baseline.py#L25-L49
[m0readme]: https://github.com/quocthaile/black_hole/blob/d1965d089ac594fa4c3d28a0450354c33515624c/benchmarks/README.md#L109-L120
[dp]: https://github.com/quocthaile/black_hole/blob/d0861d43fe4860751b3b2a60f9731867df829f1f/benchmarks/scripts/b1_reference.py#L14-L45
[pm]: https://github.com/GameTechDev/PresentMon/blob/v1.10.0/README-ConsoleApplication.md
[vs]: https://learn.microsoft.com/en-us/visualstudio/profiling/cpu-usage?view=visualstudio
[clock]: https://learn.microsoft.com/en-us/cpp/standard-library/steady-clock-struct?view=msvc-170
[qpc]: https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps
[glfw]: https://www.glfw.org/docs/latest/window_guide.html#buffer_swap
[wgl]: https://registry.khronos.org/OpenGL/extensions/EXT/WGL_EXT_swap_control.txt
[query]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=64
[buffers]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=89
[uniform]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=169
[pixels]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=474
[tex]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=232
[barrier]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=159
[ubo]: https://registry.khronos.org/OpenGL/specs/gl/glspec43.core.pdf#page=145
[working]: https://learn.microsoft.com/en-us/windows/win32/memory/working-set
[gpu]: https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/
[cmakegen]: https://cmake.org/cmake/help/v4.2/command/add_custom_command.html
