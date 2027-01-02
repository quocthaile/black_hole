"""Báo cáo tĩnh, tự chứa, không có JS hay kết nối mạng."""
from html import escape
import math

STYLE = """
*{box-sizing:border-box}body{font:16px/1.5 'Segoe UI',Arial,sans-serif;background:#f2f5f6;color:#163344;margin:0}
main{max-width:1050px;margin:auto;padding:30px 28px}header{background:#0c293b;border-radius:16px;padding:32px 38px;color:white}
header p{color:#d5e3e9;margin:6px 0 0}h1{margin:12px 0 0;font-size:clamp(26px,4vw,37px);line-height:1.15}
.tag{font-size:12px;text-transform:uppercase;font-weight:700;letter-spacing:2px;color:#82e5c7}
h2{font-size:21px;margin:0 0 10px;line-height:1.2}h2 span{color:#168574;margin-right:15px;font-size:15px}
section{background:white;padding:24px 30px;margin-top:18px;border-radius:14px;border:1px solid #dae4e7}
p{color:#465f70;margin:8px 0}table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:14px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:9px 12px;border-bottom:1px solid #e3ecee}th{background:#eef4f6;font-weight:600}
td:first-child,th:first-child{text-align:left}td:first-child{font-weight:600}.ok{color:#087464}.bad{color:#b13724}
.scroll{overflow-x:auto;margin:16px 0 8px}.note{font-size:14px;color:#50687a}details{margin-top:12px}summary{cursor:pointer;color:#145d7e}
svg{display:block;width:100%;min-width:535px}footer{font-size:13px;color:#546b74;padding:18px 2px}
@media(max-width:620px){main{padding:10px}section,header{padding:18px}}
@media print{body{background:white;font-size:11pt}main{padding:0}header,section{break-inside:avoid}*{print-color-adjust:exact}summary{display:none}details:not([open]){display:none}}
"""


def cell(x):
    """Display False, zero and None distinctly."""
    if type(x) is bool or (isinstance(x, str) and x in ("PASS", "FAIL")):
        return ('<b class="ok">Đạt</b>' if x in (True, "PASS")
                else '<b class="bad">Không đạt</b>')
    if isinstance(x, dict):
        return escape(", ".join(f"{k}: {v}" for k, v in x.items()) or "—")
    if x is None:
        return "—"
    if isinstance(x, float):
        if x == 0:
            return "0"
        return f"{x:.3e}" if abs(x) < .001 else f"{x:.5g}"
    return escape(str(x))


def table(rows, fields):
    """Render columns in the supplied field order."""
    if not rows:
        return ""
    head = "".join(f"<th>{label}</th>" for label in fields.values())
    body = "".join(
        "<tr>" + "".join(f"<td>{cell(row[k])}</td>" for k in fields) + "</tr>"
        for row in rows
    )
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def chart(rows):
    """Plot CPU DP5 position errors against fixed step size.

    The logarithmic axis needs a positive plotting floor. The
    tooltip still shows the original error, including zero.
    """
    lo = min(-16, math.floor(min(math.log10(max(r["max_xyz"], 1e-19)) for r in rows)))
    hi = max(-4, math.ceil(max(math.log10(max(r["max_xyz"], 1e-19)) for r in rows)))

    def ordinate(v):
        return 24 + 194 * (hi - v) / (hi - lo)

    parts = [
        '<div class="scroll"><svg role="img" aria-label="Sai số vị trí theo bước DP5" viewBox="0 0 850 263">',
        '<g font-size="14" fill="#425968">',
    ]
    for j in range(hi, lo - 1, -2):
        y = ordinate(j)
        parts.append(f'<path d="M81 {y}H811" stroke="#dce5e8"/><text x="68" y="{y+5}" text-anchor="end">1e{j}</text>')
    path = []
    for i, r in enumerate(rows):
        x = 92 + 88 * i
        y = ordinate(math.log10(max(r["max_xyz"], 1e-19)))
        path.append(f"{x},{y}")
        parts.append(f'<text x="{x}" y="246" text-anchor="middle">1/{round(1/r["h"])}</text>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#08796b"><title>{r["max_xyz"]:.5e}</title></circle>')
    parts.append(
        '<polyline points="'
        + " ".join(path)
        + '" fill="none" stroke="#08796b" stroke-width="2.5"/></g></svg></div>'
    )
    return "".join(parts)


def initial_sections(data, section):
    """Keep unrun checks distinct from failed initial-state checks."""
    result = data.get("initial")
    if not result:
        section(
            "B0 · Không đủ dữ liệu",
            "<p>Toàn vẹn: chưa xác nhận. Tham chiếu, tái hiện và vật lý: NOT RUN. Xem lỗi bên dưới.</p>",
        )
        return
    exp = data["manifest"]["experiment"]
    raw = exp["raw"]
    checks = result["checks"]
    names = dict(
        integrity="Toàn vẹn và độ phủ",
        reference="Tự kiểm tra tham chiếu",
        reproduction="Tái hiện dự báo B0",
        physics="Vật lý B0",
    )
    verdict = [
        dict(
            test=label,
            status=(
                "NOT RUN" if checks[k] is None
                else ("PASS · Đạt" if checks[k] else "FAIL · Không đạt")
            ),
        )
        for k, label in names.items()
    ]
    body = table(verdict, dict(test="Phép kiểm tra", status="Kết quả"))
    source = (
        "GPU · " + raw.get("gl_renderer", "")
        if raw["source"] == "gpu"
        else "FIXTURE · Không phải phép đo GPU"
    )
    body += (
        "<p>"
        + escape(source + " · " + raw["session_id"] + " / " + exp["analysis_id"])
        + "</p>"
    )
    body += "<p>Nguồn: <code>" + escape(exp["raw_manifest"]) + "</code></p>"
    if "image" in raw:
        body += f'<p>RGBA8 khác {raw["image"]["different_pixels"]} pixel · {escape(raw["gl_status"])}.'
        if raw["image"]["diagnostic_only"]:
            body += " UBO thiếu dung lượng: đối chiếu ảnh chỉ dùng chẩn đoán."
        body += "</p>"
    body += (
        '<p><a href="manifest.json">Manifest</a> · <a href="initial_summary.csv">Tổng hợp</a>'
        ' · <a href="initial_errors.csv">Sai số từng tia</a></p>'
    )
    section("B0 tại λ = 0", body)

    groups = result["groups"]
    limits = result["limits"]
    body = table(
        groups,
        dict(
            case="Nhóm", expected="Cần", received="Nhận", valid="Hợp lệ",
            invalid="Ngoài miền", reasons="Lý do",
            mapping_pass="Đầu vào", reproduced="Dự báo",
            null_pass="Null", state_pass="Cùng tia",
        ),
    )
    if checks["physics"] is not None:
        body += (
            f'<p>Trong {result["valid"]} tia hợp lệ: '
            f'{sum(g["null_pass_failures"] for g in groups)} tia không đạt null, '
            f'{sum(g["state_pass_failures"] for g in groups)} tia không đạt kiểm tra cùng tia.</p>'
        )
    body += (
        f'<p>rₛ shader = {result["shader_rs_m"]:.12g} m · CPU = {result["cpu_rs_m"]:.12g} m.</p>'
        f'<p>Kiểm tra FP32 và ánh xạ ≤ {limits["fp32"]}; vật lý: η ≤ {limits["eta"]}, '
        f'sai số trạng thái sau chuẩn hóa ≤ {limits["state"]}. Góc tính bằng radian, r theo rₛ.</p>'
    )
    section("Độ phủ và ngưỡng", body)

    body = table(
        [r for r in groups if r["case"] != "camera" and r["valid"]],
        dict(
            case="Tia", dT="Ṫ B0", dT_null="Ṫ null", dT_ref="Ṫ cùng tia",
            N0="N₀", eta="η₀", epsilon="εṪ",
            dT_gap="|Ṫ − E/f|", state_error="Δ sau chia E",
        ),
    )
    body += (
        "<p>Ṫ null giữ phần không gian B0. Ṫ cùng tia dùng quan sát viên tĩnh, E₀ = 1. "
        "Chỉ bảng cùng tia mới chia toàn bộ tiếp tuyến B0 cho E. Không suy ra độ lệch quỹ đạo hay ảnh.</p>"
    )
    section("Tia chỉ định · giá trị không thứ nguyên", body)

    camera = next(r for r in groups if r["case"] == "camera")
    metrics = []
    for key, label in [
        ("eta", "η₀"),
        ("epsilon", "εṪ"),
        ("direction_error", "Hướng pixel"),
        ("state_error", "Trạng thái / E"),
        ("control_error", "Dự báo B0"),
    ]:
        metrics.append(
            dict(
                metric=label,
                **{k: camera.get(key + "_" + k) for k in ("median", "p95", "max", "pixel")},
            )
        )
    for row in metrics:
        for key in ("median", "p95", "max"):
            if row[key] is not None:
                row[key] = f'{row[key]:.9g}'
    section(
        "Camera · sai số",
        table(
            metrics,
            dict(
                metric="Đại lượng", median="Trung vị", p95="P95",
                max="Lớn nhất", pixel="Pixel (x,y)",
            ),
        ),
    )


def af_sections(data, section):
    """Separate numerical, native-grid and display errors."""
    manifest = data["manifest"]
    raw = manifest["experiment"]["raw"]
    results = data["af"]
    description = (
        f'{raw["config"]} ({raw["flags"]}) · {raw["solver"]} · {raw["mode"]} · '
        f'{raw["gl_renderer"]} · {manifest["session_id"]} / {manifest["analysis_id"]}'
    )
    body = (
        "<p>" + escape(description) + "</p><p>Build <code>"
        + escape(raw["build_id"]) + "</code></p>"
    )
    settings = raw["settings"]
    body += table(
        [{"parameter": key, "value": str(value)} for key, value in settings.items()],
        {"parameter": "Tham số", "value": "Giá trị đã dùng"},
    )
    body += '<p><a href="manifest.json">Hồ sơ</a> · <a href="batch_entry.json">Mục cho batch</a></p>'
    section("Bằng chứng A–F", body)

    if results["groups"]:
        body = table(
            results["groups"],
            dict(
                level="Mức", tolerance="Dung sai", case="Tia", checkpoints="Mốc",
                max_xyz="ΔXYZ (rₛ)", max_angle="Δ góc (rad)", max_exact="Giải tích",
                max_N="max |N|", max_dE="max |ΔE|", max_dLz="max |ΔLz|", max_dL="max |ΔL|",
                accepted="Nhận", rejected="Loại", rhs="RHS", passed="Đạt",
            ),
        )
        body += (
            '<p>83 mốc trên mỗi mức. B3 cắt bước tại mốc; không dùng số bước này làm workload ảnh.</p>'
            '<p><a href="errors.csv">Sai số từng mốc</a> · <a href="convergence.csv">Hội tụ</a></p>'
        )
        section("Quỹ đạo và bất biến", body)
        section(
            "Giao đầu và dừng tích phân",
            table(
                results["events"],
                dict(
                    level="Mức", case="Ca",
                    event="Giao", object="ID", expected="Chuẩn", expected_object="ID chuẩn",
                    event_lambda="λ giao", reference_lambda="λ chuẩn", lambda_error="|Δλ|",
                    stop="Dừng", stop_lambda="λ dừng",
                    accepted="Nhận", rejected="Loại", rhs="RHS", passed="Đạt",
                ),
            )
            + '<a href="events.csv">Chi tiết</a>',
        )

    if results["regression"]:
        section(
            "Hồi quy",
            table(
                results["regression"],
                dict(
                    level="Mức", case="Ca", differences="Số lệch", first="Lệch đầu",
                    max_delta="Lệch RGB lớn nhất",
                    steps_delta="Δ bước", rhs_delta="Δ RHS", passed="Khớp",
                ),
            )
            + '<a href="regression.csv">Chi tiết</a>',
        )

    if results["images"]:
        fields = dict(
            frame="Khung", phase="Pha", pair="Cặp", P="Tia", no_event="Không giao",
            rgba_pixels="Pixel RGBA lệch", max_delta="Max Δ",
            first_x="x đầu", first_y="y đầu",
            mae_rgb="MAE RGB", event_fraction="Tỷ lệ lệch nhãn", id_fraction="Tỷ lệ lệch ID",
            fewer_steps="Tia giảm bước", steps_delta="Δ bước", rhs_delta="Δ RHS", passed="Khớp",
        )
        rows = [dict.fromkeys(fields) | row for row in results["images"]]
        body = table(rows, fields) + (
            '<p>RGBA8 so trực tiếp khi cùng lưới. MAE dùng RGB 0–255, lọc tuyến tính trên lưới 800×600; '
            'nhãn và ID lấy điểm gần nhất. Không có ngưỡng chất lượng cho ảnh giảm độ phân giải.</p>'
            '<a href="images.csv">Chi tiết ảnh</a>'
        )
        section("Ảnh theo đường camera", body)


def frame_sections(data, section):
    """Separate individual runs from comparable timing groups."""
    runs = data["frame_runs"]
    rows = [dict(dict.fromkeys(("frame_ms", "fps", "p99_ms")), **r) for r in runs]
    for row in rows:
        row["group"] = row["conditions"][:12]
        row.setdefault("diagnostics", None)
    body = table(
        rows,
        dict(
            session_id="Phiên", target="Target", configuration="Mã", solver="Solver",
            scene="Cảnh", mode="Chế độ", gpu_scope="Phạm vi GPU", group="Điều kiện",
            samples="Khung", changed_frames="Đổi góc",
            frame_ms="frame_ms (ms)", fps="fps (khung/s)", p99_ms="p99_ms (ms)",
            status="Trạng thái", reason="Lý do",
            diagnostics="Phiên kiểm chứng cùng điều kiện",
        ),
    )
    body += (
        '<p>Thời gian vòng render gồm swap và poll. FPS tính từ tổng thời gian 300 khung chính.'
        ' P99 là phần tử thứ 297 sau khi sắp tăng. Các chỉ số này không đo độ trễ hiển thị.</p>'
        '<p><a href="summary.csv">Từng lượt</a> · <a href="manifest.json">Hồ sơ</a></p>'
    )

    if "frame_metrics" in data:
        run = rows[0]
        body += (
            '<p>'
            + escape(
                f'{run["machine"]} · {run["gpu"]} · {run["variant"]}/{run["configuration"]}'
                f' · {run["solver"]} · h = {run["h"]} · VRR {run["vrr"] or "chưa rõ"}'
            )
            + '</p>'
        )
        body += '<p>Nguồn <code>' + escape(run["raw_manifest"]) + '</code></p>'
        body += '<p>Build <code>' + escape(run["build_id"]) + '</code></p>'
        body += (
            '<p><a href="frames.csv">360 khung</a> · <a href="metrics.csv">Chỉ số</a>'
            ' · <a href="batch_entry.json">Mục chọn cho batch</a></p>'
        )
        body += table(
            data["frame_metrics"],
            dict(
                metric="Chỉ số", value="Giá trị", unit="Đơn vị",
                samples="Số mẫu", reason="Ghi chú",
            ),
        )
        if run["mode"] == "profile":
            body += (
                '<p>CPU đo cả hàm, có thể gồm chi phí phát query. GPU chỉ đặt mốc sát'
                ' glDrawElements, glDispatchCompute và glDrawArrays; khoảng đo vẫn chịu ảnh hưởng'
                ' của phụ thuộc và lịch thực thi. Không cộng CPU với GPU hoặc thay cho timing.</p>'
                '<p>Timestamp thiếu hoặc không hợp lệ được bỏ trống, không tính vào số mẫu'
                ' của công đoạn đó. Không so tốc độ với lượt replay B0/B1.</p>'
            )
        if run["mode"] == "workload":
            body += (
                '<p>P là số tia thực, M là số cầu. sphere_tests đếm ứng viên được xét.'
                ' RHS gồm cả bước lỗi dở dang. budget đếm tia hết ngân sách.</p>'
            )
            if "flags" in run:
                body += '<p><a href="distribution.csv">Phân bố số bước nhận và RHS từng tia</a></p>'
        body += '<p>DP5 cố định không sử dụng bộ điều khiển sai số, kể cả khi bản phát triển lưu các tham số này.</p>'
    section("Đo tay toàn khung", body)

    if "frame_groups" in data:
        groups = [dict(g, group=g["conditions"][:12]) for g in data["frame_groups"]]
        body = table(
            groups,
            dict(
                group="Điều kiện", target="Target", configuration="Mã", flags="Cờ",
                scene="Cảnh", runs="Lượt", metric="Chỉ số", unit="Đơn vị",
                median="Trung vị", minimum="Min", maximum="Max", status="Trạng thái",
            ),
        )
        if groups:
            body += '<p><a href="groups.csv">Thống kê nhóm</a></p>'
        else:
            body += '<p>CHƯA ĐO – chờ người dùng thực hiện trên Windows với timing đã xác minh.</p>'
        body += (
            '<p>Cần ít nhất 5 lượt timing hợp lệ cùng điều kiện. Mỗi lượt có trọng số bằng nhau.'
            ' Cảnh camera chỉ mô tả tương tác, không dùng để tính speedup theo cặp.</p>'
        )
        section("Thống kê giữa các lượt timing", body)

    if "speedups" in data:
        groups = [dict(row, group=row["conditions"][:12]) for row in data["speedups"]]
        body = table(
            groups,
            dict(
                group="Điều kiện", scene="Cảnh", pair="Cặp", effect="Kỹ thuật",
                pairs="Cặp khớp", excluded="Loại",
                median="Trung vị", minimum="Min", maximum="Max", status="Mẫu",
            ),
        )
        body += (
            '<p>Từng cặp lấy frame_ms bên trái chia bên phải, rồi mới tính trung vị. '
            'LOD chỉ được so với ET bật. Trên cảnh static, C/E và D/F chỉ đo chi phí bật LOD: '
            'không khung nào giảm lưới. A/F là tác động tổng hợp. Thời gian không chứng minh độ đúng.</p>'
            '<p><a href="pairs.csv">Từng cặp và lý do loại</a> · '
            '<a href="speedups.csv">Tổng hợp</a></p>'
        )
        if data.get("manifest", {}).get("design") == "ab_scalability":
            section("Scalability theo P · A/B", body)
        else:
            section("Speedup theo khối A–F", body)


def html(data):
    """Render the dashboard without recomputing any verdicts."""
    m = data["manifest"]
    parts = [
        '<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>blackhole-evaluation · '
        + escape(m["command"])
        + '</title><style>'
        + STYLE
        + '</style><main>',
        '<header><div class="tag">Black Hole &nbsp; / &nbsp; blackhole-evaluation &nbsp; · &nbsp; '
        + escape(m["command"])
        + '</div>',
        '<h1>Kiểm chứng kết quả mô phỏng</h1><p>' + escape(m["scope"]) + '</p>',
        '<p><strong>' + escape(data["status"]) + '</strong></p></header>',
    ]
    idx = 0

    def section(title, body):
        nonlocal idx
        idx += 1
        parts.append(f'<section><h2><span>{idx:02}</span>{title}</h2>{body}</section>')

    if m["command"] == "initial":
        initial_sections(data, section)
    if "af" in data:
        af_sections(data, section)
    if "frame_runs" in data:
        frame_sections(data, section)

    if "af_accuracy" in data:
        body = table(
            data["af_accuracy"],
            dict(
                session_id="Phiên", configuration="Mã", level="Mức", tolerance="Dung sai",
                checkpoints="Mốc", events_passed="Ca giao đạt", events="Tổng ca",
                max_xyz="Max ΔXYZ", max_angle="Max Δ góc", max_event_error="Max |Δλ|",
                accepted="Nhận", rejected="Loại", rhs="RHS", passed="Đạt",
            ),
        )
        body += (
            '<p>Đếm trên 3 đoạn có mốc và 5 ca sự kiện, không phải toàn khung. '
            '<a href="accuracy.csv">Tải bảng số học</a></p>'
        )
        section("Độ đúng và chi phí từng trace", body)

    if "af_images" in data:
        body = table(
            data["af_images"],
            dict(
                session_id="Phiên", pair="Cặp", phase="Pha", frames="Khung",
                P="Tia/khung", mae_rgb="MAE RGB",
                event_fraction="Tỷ lệ lệch nhãn", id_fraction="Tỷ lệ lệch ID",
                fewer_steps="Tia giảm bước", steps_delta="Δ bước", rhs_delta="Δ RHS",
                status="Đối chiếu",
            ),
        )
        body += (
            '<p>Trung bình sai số theo pha. Số tia giảm bước và Δ là tổng trên các khung của pha. '
            '<a href="image_summary.csv">Tải bảng ảnh</a></p>'
        )
        section("Dừng sớm, chuyển mức và phục hồi", body)

    if "batch" in data:
        body = '<details><summary>Xem từng chỉ số của các phiên</summary>'
        body += table(
            data["batch"],
            dict(
                session_id="Phiên", target="Target", configuration="Mã", flags="Cờ",
                scene="Cảnh", gpu_scope="Phạm vi GPU",
                case="Nhóm", samples="Số mẫu",
                metric="Chỉ số", value="Giá trị", status="Phép kiểm", reason="Ghi chú",
            ),
        ) + '</details>'
        if any(row["command"] != "frame" for row in data["batch"]):
            body += (
                '<p>XYZ theo rₛ shader. Kết quả vật lý xét đồng thời các tiêu chí trong báo cáo con.'
                ' Dấu gạch ngang chỉ số đo chưa có ngưỡng riêng.</p>'
            )
        body += '<p><a href="batch.csv">CSV</a> · <a href="manifest.json">Manifest</a></p>'
        for link in dict.fromkeys(r["report"] for r in data["batch"]):
            body += '<p><a href="' + escape(link) + '">' + escape(link) + '</a></p>'
        section("Đợt " + escape(m["batch_id"]), body)

    if "b2" in data:
        result = data["b2"]
        raw = m["experiment"]["raw"]
        body = (
            "<p>"
            + escape(
                raw["target"] + " · " + raw["gl_renderer"] + " · "
                + m["session_id"] + " / " + m["analysis_id"]
            )
            + "</p>"
        )
        body += "<p>Build CMake <code>" + escape(raw["frame_id"]) + "</code></p>"
        body += table(
            result["groups"],
            dict(
                case="Tia", h="h", checkpoints="Mốc",
                max_xyz="ΔXYZ (rₛ)", max_angle="Δ góc (rad)", max_exact="Giải tích",
                max_N="max |N|", max_dE="max |ΔE|", max_dLz="max |ΔLz|", max_dL="max |ΔL|",
                accepted="Nhận", rejected="Loại", rhs="RHS", passed="Đạt",
            ),
        )
        body += (
            '<p>83 mốc trực tiếp từ các bước GPU ở mỗi mức h. Tia inclined chỉ xét ngưỡng riêng'
            ' của tám biến ở λ = 0. Giảm h có thể làm tăng sai số làm tròn FP32.</p>'
            '<p><a href="checkpoints_h.csv">GPU h</a> · <a href="checkpoints_half.csv">GPU h/2</a>'
            ' · <a href="checkpoints.csv">R0</a> · <a href="errors.csv">Sai số từng mốc</a>'
            ' · <a href="solvers.csv">Tổng hợp</a> · <a href="convergence.csv">So hai mức h</a>'
            ' · <a href="manifest.json">Manifest</a></p>'
        )
        section("DP5 · Cấu hình A", body)

        body = table(
            result["events"],
            dict(
                case="Ca", h="h", event="Giao đầu", object="ID",
                expected="Chuẩn", expected_object="ID chuẩn",
                event_lambda="λ giao", reference_lambda="λ chuẩn", lambda_error="|Δλ|",
                stop="Dừng", stop_lambda="λ dừng", passed="Đạt",
            ),
        )
        body += (
            '<p><a href="events.csv">Chi tiết sự kiện</a> · Chỉ so λ khi loại giao và ID khớp.'
            ' Với miss, không có λ giao. Cấu hình A tiếp tục tới biên an toàn hoặc cuối đoạn.</p>'
        )
        if result["locked_h"] is not None:
            body += f'<p><a href="b2_lock.json">Đã khóa h = {result["locked_h"]}</a> sau khi kiểm tra cả hai mức.</p>'
        else:
            body += '<p>Chưa đủ điều kiện khóa h.</p>'
        section("Phân loại và thời điểm giao", body)

    if "euler" in data:
        e = data["euler"]
        raw = m["experiment"]["raw"]
        body = (
            "<p>"
            + escape(raw["gl_renderer"] + " · " + m["session_id"] + " / " + m["analysis_id"])
            + "</p>"
        )
        body += (
            f'<p>{e["records"]} dòng raw gồm bước 0 · {e["checkpoints"]} mốc λ nội suy tuyến tính'
            f' · h = {raw["h"]} m · không xét giao.</p>'
        )
        body += table(
            e["groups"],
            dict(
                case="Tia", steps="Bước", checkpoints="Mốc", E0="E₀",
                max_control_xyz="Đối chứng FP64", max_integration_xyz="ΔXYZ tích phân",
                max_model_xyz="ΔXYZ so R0", max_model_angle="Δ góc so R0 (rad)",
                max_N="max |N|", max_dLz="max |ΔLz|", max_dL="max |ΔL|", physics_pass="Vật lý",
            ),
        )
        body += (
            '<p>Các sai lệch là cực đại trên từng đoạn, XYZ theo rₛ shader. Tích phân so với DOP853'
            ' giải RHS lịch sử từ trạng thái GPU ban đầu. So với R0 bao gồm sai lệch khởi tạo,'
            ' phương trình và tích phân. Một mức h chưa xác định được bậc hội tụ.</p>'
            '<p>B0 không lưu T. dT dựng từ E/f, kiểm tra E chỉ có ý nghĩa đại số.</p>'
            '<p><a href="euler_summary.csv">Tổng hợp</a> · <a href="euler_errors.csv">Sai lệch từng mốc</a>'
            ' · <a href="manifest.json">Manifest</a></p>'
        )
        section("Forward Euler · B0", body)

    if "grid" in data:
        g = data["grid"]
        experiment = m.get("experiment", {})
        if "collector" in experiment:
            description = " · ".join(
                str(experiment[k]) for k in ("session_id", "scene", "gl_status", "vsync_status")
            )
            section("Phiên B1", "<p>" + escape(description) + "</p>")
        rows = g["cases"]
        matches = sum(r["output"] == "PASS" for r in rows)
        text = "Hồ sơ Mesa cũ · 2c2a34b" if g["historical"] else "Dữ liệu do bộ thu cung cấp"
        body = f'<p>{text}. Khớp đầu ra {matches}/{len(rows)} ca. Bảng đếm bên dưới chỉ dùng 19 ca diagnostic.</p>'
        body += table(
            g["totals"],
            dict(variant="Bản", vbo="Ghi VBO", ebo="Ghi EBO", lookups="Tra viewProj"),
        )
        body += '<p class="note">VBO và EBO tính theo từng ca. Số lần tra viewProj lấy ở dòng cuối. Các bộ đếm không cho biết thời gian chạy.</p>'
        body += '<details><summary>Xem từng ca và kết quả bộ đếm</summary>'
        body += table(
            rows,
            dict(
                mode="Chế độ", case="Trạng thái", output="Đầu ra",
                counters="Bộ đếm", detail="Chi tiết",
            ),
        )
        section("B0 và B1 · Lưới, ma trận và ảnh", body + '</details>')

    if "reference" in data:
        body = '<p>Hai lần giải DOP853 với dung sai khác nhau. Chênh XYZ tính theo rₛ. Cột giải tích lấy sai số lớn nhất trong tám biến chuẩn hóa.</p>'
        body += table(
            data["reference"],
            dict(
                case="Tia", samples="Mốc kiểm tra", checkpoints="Mốc xuất",
                max_control_xyz="Chênh XYZ", max_exact="Giải tích",
                max_N="max |N|", passed="Kết quả",
            ),
        )
        body += '<p class="note">Tia nghiêng dùng đối chiếu số. Dấu gạch ngang chỉ giá trị chưa có hoặc không áp dụng.</p>'
        section("Độ ổn định của nghiệm tham chiếu", body)

    if "b15_comparison" in data:
        rows = data["b15_comparison"]
        section("Đối chứng CPU FP64", table(rows, {key: key for key in rows[0]}) +
                "<p>Cặp đầu đổi khởi tạo, RHS và biểu diễn trạng thái khi giữ Euler. "
                "Cặp sau chỉ đổi tích phân. Không trừ hai cực đại để phân rã sai số; "
                "số lần gọi RHS không phải thời gian GPU.</p>")

    if "sweep" in data:
        body = '<p>Sai số vị trí lớn nhất trên 17 mốc λ của tia nghiêng, theo đơn vị rₛ. Trục đứng dùng thang logarit. Trục ngang là bước h.</p>'
        body += chart(data["sweep"])
        body += '<p class="note">Đây là phép thử DP5 trên CPU FP64. Khi sai số xuống rất thấp, giảm bước tiếp có thể làm tăng ảnh hưởng của làm tròn.</p>'
        body += '<details><summary>Xem số bước, số lần gọi RHS và bậc hội tụ quan sát được</summary>'
        body += table(
            data["sweep"],
            dict(h="h", steps="Bước", rhs="RHS", max_xyz="Sai số XYZ", order="Bậc p"),
        )
        section("DP5 trên CPU · Sai số theo bước tích phân", body + '</details>')

    if "solvers" in data:
        section(
            "Đối chiếu solver tại cùng λ",
            table(
                data["solvers"],
                dict(
                    case="Tia", variant="Bản",
                    max_xyz="Sai số XYZ", max_angle="Sai số góc (rad)", max_N="max |N|",
                    accepted="Nhận", rejected="Loại", rhs="RHS", passed="Kết quả",
                ),
            ),
        )

    if "timing" in data:
        t = data["timing"]
        body = '<p>Tỷ số thời gian B0/B1 theo cặp. Giá trị lớn hơn 1 cho biết B1 nhanh hơn ở phạm vi đo tương ứng.</p>'
        body += table(
            t["comparisons"],
            dict(
                scene="Cảnh", metric="Đại lượng", pairs="Cặp dùng",
                median="Trung vị", minimum="Nhỏ nhất", maximum="Lớn nhất",
            ),
        )
        body += table(
            t["runs"],
            dict(
                run_id="Lượt", variant="Bản", rebuild_pct="Dựng lại (%)",
                grid_ms="Lưới (ms)", frame_ms="Khung (ms)", p99_ms="P99 (ms)", fps="FPS",
            ),
        )
        if "pairs" in t:
            body += table(
                t["pairs"],
                dict(
                    pair_id="Cặp", order="Thứ tự",
                    S_grid="S grid", grid_reason="Lỗi lưới",
                    S_frame="S frame", frame_reason="Lỗi khung",
                ),
            )
            body += "<p>Thời gian dưới sàn và khung có UBO thiếu chỉ dùng chẩn đoán. Dấu gạch ngang chỉ tỷ số bị khóa.</p>"
        section("Hiệu năng B0 và B1", body)
    elif "batch" not in data and m["command"] != "frame":
        section(
            "Phạm vi kết quả",
            "<p>Hiệu năng · CHƯA ĐO trong báo cáo này. Không có kết luận về FPS hay hệ số tăng tốc.</p>",
        )

    if data["issues"]:
        section("Lưu ý", "".join("<p>" + escape(x) + "</p>" for x in data["issues"]))
    parts.append(
        '<footer>'
        + escape(m["protocol"])
        + ' &nbsp; · &nbsp; Python '
        + escape(m["python"])
        + ' &nbsp; · &nbsp; '
        + escape(m["platform"])
        + '</footer></main></html>'
    )
    return "".join(parts)
