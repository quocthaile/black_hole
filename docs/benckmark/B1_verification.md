# B1 Measurement & Validation · Nhật ký kiểm chứng Windows

Ngày chạy tại máy là 26/12/2026 (UTC+7). Nhánh `research/bottleneck-corrected`, checkout
`502a993e6d855f37e008f6d57f72040620d2edae`, không có commit mới sau mốc prompt.
Trước khi sửa chỉ có `Prompt_Agent_B1_Measurement_Validation_R0.md` chưa track.
Xem [quy trình chạy và đọc dữ liệu](B1_performance_validation.md#9-quy-trình-powershell).
Các đường dẫn kết quả dưới đây thuộc máy chạy, được Git bỏ qua.

## Phạm vi và bằng chứng

| Trạng thái | Phạm vi |
|---|---|
| implemented | Generator, replay, 9 target tùy chọn, kiểm tra trước đo, validation, lịch timing và đối chứng, profile, adapter R0, dashboard và báo cáo |
| verified | Build OFF và ON, build song song và tăng dần, 11 tệp snapshot, dữ liệu 19 + 3 ca, 3 đối chứng, R0 CLI với dữ liệu thật và fixture tách riêng |
| measured | Bộ đếm, readback, trạng thái GL và WGL trên Intel UHD. Chỉ xác nhận tương đương đầu ra tại các ca đã chạy |
| blocked | Chưa có bằng chứng thiết lập VSync toàn hệ thống và từng EXE. Không có tỷ số CPU hoặc toàn khung. UBO thiếu còn khóa riêng toàn khung. Lượt profile static bị mất focus |

Máy chạy Windows 10.0.26200 x64, Core i5-13420H, Intel UHD Graphics, driver
32.0.101.7085, OpenGL 4.3 core, GLSL 4.30. Cấu hình Visual Studio 18 2026,
MSVC 19.52, Release, C++20, vcpkg x64-windows. Chỉ dùng shader Euler của snapshot.
Cửa sổ và framebuffer 800 × 600, viewport đầu (0,0,800,600), compute 200 × 150,
13 × 10 × 1 nhóm, local 16 × 16 × 1. Cả hai bản báo UBO Camera 80/128,
Disk 16/16, Objects 784/592 byte theo thứ tự yêu cầu/cấp phát. WGL trả 0 sau
swap đầu và cuối. Getter không xác nhận chính sách override của driver.

### Phiên intel-b1-03

`benchmarks/results/intel-b1-03/` có plan, build, input, raw, controls, gate và index.
Validation ID là `559faa189a4465d3b355b0ce168cbb29ca2885f13a9744a6c4885ffea50a00d3`.
Shader SHA-256 chung là `e5339cb06c7fae2e5299bc4b509b747d0cd0c8128e2b3ddb33c028c1f4982cbc`.
Từng process lưu chuỗi GLSL, compile/link, kích thước UBO, layout, clock, trạng thái và log.
`build/runtime/` lưu executable, DLL và shader đã stage của phiên.

| Suite | Khớp | Đỉnh sai | Index sai | Ma trận gửi/nhận sai | Pixel lưới sai | Pixel compute/cuối sai | VBO/EBO/lookup B0 | VBO/EBO/lookup B1 |
|---|---:|---:|---:|---:|---:|---:|---|---|
| diagnostic | 19/19 | 0 | 0 | 0/0 | 0 | 0/0 trên 3 ca | 19/19/19 | 9/1/1 |
| original | 3/3 | 0 | 0 | 0/0 | Không thu theo quy trình | 0/0 trên 3 ca | 3/3/3 | 2/1/1 |

Mỗi lần vẽ lưới cập nhật uniform đúng một lần. Lookup B1 trước main là 1.
Ở đối chứng bỏ x, B0 có thay đổi đỉnh. B1 giữ lưới cũ, sai 674 đỉnh tại
`x_only` và 674 tại `repeat_x`. `z_only` ghi VBO và khớp lại.
Hai bản sao độc lập bị bắt đúng `MISSING` và `FRAME_ORDER`.
Trên bản sao tạm sau validation, đổi một byte ảnh cuối làm kiểm tra gate trả
`ARTIFACT_HASH`. Thay file B1_timing.exe đã lưu làm kiểm tra plan trả `BUILD_HASH`.

### Các phép đo chưa đủ điều kiện

`validate` ghi `equivalent=true`, `timing_allowed=false`, `frame_valid=false` và trả 2.
Thử gọi `timing` xác nhận chặn với mã 2, `VSYNC_UNVERIFIED`, không khởi chạy lượt chính.
**NOT RUN** gồm 60 lượt timing, 40 lượt đối chứng chi phí, các lượt bù và thu Performance Monitor.
Chưa có số liệu để kết luận CPU grid, Average FPS, thời gian khung, P99 hoặc mức chuyển lợi thế.
Muốn đo CPU cần phiên mới với bằng chứng driver thật theo §9.2. Nếu cả hai UBO vẫn thiếu,
tỷ số toàn khung vẫn bị khóa. Không sửa UBO, thêm barrier trước quad hay đổi solver.
Kết quả trùng trên máy này không xác nhận đồng bộ trên các driver khác hoặc độ đúng vật lý.

Phiên riêng `benchmarks/results/intel-b1-02/` đã chạy `profile --scene static --gpu on`.
Mỗi bản phát 360 frame, thu 300/300 mẫu sau warm-up cho từng stage grid, compute và quad.
Mất focus từ frame 227 ở B0 và 203 ở B1 (event_flags=8), nên runner trả 2, phân tích trả 1.
Xem `derived/review/issues.json` và các tệp `raw/static-B*_profile-on/queries.csv`.
Không dùng thời gian các lượt đó. Profile không query và bốn scene còn lại **NOT RUN**.
Chạy lại profile trong phiên mới trên desktop không bị gián đoạn theo §9.2.

## Tệp, hàm và điểm đo

| Tệp | Trách nhiệm |
|---|---|
| CMakeLists.txt, benchmarks/b1/targets.cmake | Option mặc định OFF, add_b1_variant và dependency dùng chung |
| common.py, protocol.json, generate.py | verify, transform, products khóa snapshot và sinh mã có thể gỡ ngược |
| replay.py, replay.hpp | records, decode, load, encode, apply theo B1V1 |
| startup.hpp, capture.hpp | compiled, linked, preflight, inspectBlocks, calibrate, afterFrame, flush |
| readback.hpp, gpu.hpp | captureState, captureBuffers, captureGrid, captureOriginal, stamp, collect, finishQueries |
| evidence.py, run.py | fingerprint, schedule, prepare, launch, inspect_run, validate, checked_gate, capture |
| validation.py, analyze.py, report.py | compare, verify_controls, evaluate, convert_run, invoke, analyze, render, svg |
| src/r0/core/timing.py, core/report.py, r0.py | validate_collector, clock_floor, measured_run, paired_analysis, html, execute |
| benchmarks/b1/tests/test_protocol.py | Test tạm có nhãn fixture và round-trip OpenGL tùy chọn |
| README.md, docs/B1_performance_validation.md, src/r0/{README,DU_LIEU,THIET_KE}.md, examples/collector.template.json, .gitignore | Quy trình, hợp đồng, truy vết và tách dữ liệu sinh ra |

Các số dòng sau được đọc từ `build/msvc-vs2026/generated/b1/<variant>/measured.cpp`
của phiên. Xem biên gốc và các khoảng CPU lồng nhau ở [§6.1](B1_performance_validation.md#61-bảng-điểm-đo-đối-xứng).

| Điểm đo | B0 sinh | B1 sinh |
|---|---|---|
| Năm chuỗi GLSL, loader grid gọi hai lần | 428, 435, 464, 521 | 563, 570, 603, 665 |
| Lookup viewProj | 355 | 257 trước main |
| Biên frame gồm poll | 754–891 | 929–1072 |
| Trạng thái thực, biên generateGrid, đọc buffer | 805, 809–813, 817 | 985, 989–993, 997 |
| initGrid và gridChanged trong profile | Không có | 394, 405 |
| Cờ ghi VBO timing và bộ đếm EBO trace | 313, 328 | 476, 348 |
| Uniform update, ảnh lưới, ảnh cuối rồi texture | 358, 842, 868 | 489, 1023, 1049 |
| GPU grid, compute, quad | 375–379, 588–592, 397–401 | 505–509, 736–740, 529–533 |

## Kiểm tra đã chạy

- Các lệnh Git ở §9.1 trả 0 trước và sau. Không có diff staged, unstaged hay file lạ
  tại `src/baseline`, `src/cpu_hotpath`. SHA-256 byte gốc của cả 11 tệp không đổi.
  Git blob C++ là `926ac7c0cf6a9eb628ec27f29e000cec289a5c82` và
  `18c4127aff811c9a687dad456a9fcdf8ce00102b` tại `f5fef575128729595c6e8fa7d01d06db9240570c`.
- Từ `src/r0/`, `../../build/r0/Scripts/python.exe -m unittest -v` đạt 14/14 trước và sau.
  Python mặc định thiếu NumPy, gọi discovery từ root cũng thiếu đường dẫn package core.
  Dùng môi trường 3.12 có sẵn cho test cũ. `cpu-archive.csv` giữ SHA-256
  `b9960ddb035bffaf6d1636f00a8311e91ff8a4b2c757a32d4cf51ab0b178f949`.
- `cmake --preset msvc-vs2026 -DBLACK_HOLE_B1_BENCHMARK=ON` và
  `cmake --build --preset MSVC-Release --parallel 4` thành công, sinh đúng một lần mỗi bản.
  Build lặp không sinh hoặc compile lại. OFF build thành công trước và sau, solution cuối
  chỉ có ba executable gốc, startup BlackHole3D.
- `$env:B1_GL_TESTS='1'` và `python -m unittest discover -s benchmarks/b1/tests -v`
  đạt 23/23, gồm round-trip C++ thực, từ chối record hỏng và CLI bằng fixture tạm.
- `python benchmarks/b1/run.py prepare --session benchmarks/results/intel-b1-03 --with-profile`
  trả 0. `validate` và `timing` cùng phiên trả 2 như giải thích ở trên.
- `python benchmarks/b1/analyze.py --session benchmarks/results/intel-b1-03 --analysis-id main`
  và `python benchmarks/b1/report.py --session benchmarks/results/intel-b1-03 --analysis-id main`
  trả 0. Cả 5 lần gọi R0 chỉ có validation đều trả 0. Sau khi OFF, chạy lại bằng ID
  `review` cho `validation.csv`, `cases.json` và hai SVG trùng byte. Hình không có điểm đo timing.
- `python src/r0/r0.py benchmark --experiment inputs/intel-b1-03/main/static/experiment.json`
  trả 0. Báo cáo tổng ở `benchmarks/results/intel-b1-03/derived/review/dashboard.html`,
  chi tiết ở `src/r0/results/intel-b1-03/review/<scene>/dashboard.html`.
