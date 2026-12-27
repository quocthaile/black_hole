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
    if type(x) is bool or (isinstance(x, str) and x in ("PASS", "FAIL")):
        return ('<b class="ok">Đạt</b>' if x in (True, "PASS")
                else '<b class="bad">Lỗi</b>')
    if x is None:
        return "—"
    if isinstance(x, float):
        if x == 0:
            return "0"
        return f"{x:.3e}" if abs(x) < .001 else f"{x:.5g}"
    return escape(str(x))


def table(rows, fields):
    if not rows:
        return ""
    head = "".join(f"<th>{label}</th>" for label in fields.values())
    body = "".join("<tr>" + "".join(f"<td>{cell(row[k])}</td>" for k in fields) + "</tr>"
                   for row in rows)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def chart(rows):
    lo = min(-16, math.floor(min(math.log10(max(r["max_xyz"], 1e-19)) for r in rows)))
    hi = max(-4, math.ceil(max(math.log10(max(r["max_xyz"], 1e-19)) for r in rows)))
    def ordinate(v):
        return 24 + 194*(hi-v)/(hi-lo)
    parts = ['<div class="scroll"><svg role="img" aria-label="Sai số vị trí theo bước DP5" viewBox="0 0 850 263">',
             '<g font-size="14" fill="#425968">']
    for j in range(hi, lo-1, -2):
        y = ordinate(j)
        parts.append(f'<path d="M81 {y}H811" stroke="#dce5e8"/><text x="68" y="{y+5}" text-anchor="end">1e{j}</text>')
    path = []
    for i, r in enumerate(rows):
        x = 92+88*i
        y = ordinate(math.log10(max(r["max_xyz"], 1e-19)))
        path.append(f"{x},{y}")
        parts.append(f'<text x="{x}" y="246" text-anchor="middle">1/{round(1/r["h"])}</text>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#08796b"><title>{r["max_xyz"]:.5e}</title></circle>')
    parts.append('<polyline points="'+" ".join(path)+'" fill="none" stroke="#08796b" stroke-width="2.5"/></g></svg></div>')
    return "".join(parts)


def html(data):
    m = data["manifest"]
    parts = ['<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>Black Hole · Kiểm chứng R0</title><style>'+STYLE+'</style><main>',
             '<header><div class="tag">Black Hole &nbsp; / &nbsp; R0 &nbsp; · &nbsp; '+escape(m["command"])+'</div>',
             '<h1>Kiểm chứng kết quả mô phỏng</h1><p>'+escape(m["scope"])+'</p></header>']
    idx = 0
    def section(title, body):
        nonlocal idx
        idx += 1
        parts.append(f'<section><h2><span>{idx:02}</span>{title}</h2>{body}</section>')
    if "grid" in data:
        g = data["grid"]
        experiment = m.get("experiment", {})
        if "collector" in experiment:
            description = " · ".join(str(experiment[k]) for k in
                                     ("session_id", "scene", "gl_status", "vsync_status"))
            section("Phiên B1", "<p>"+escape(description)+"</p>")
        rows = g["cases"]
        matches = sum(r["output"] == "PASS" for r in rows)
        text = "Hồ sơ Mesa cũ · 2c2a34b" if g["historical"] else "Dữ liệu do bộ thu cung cấp"
        body = f'<p>{text}. Khớp đầu ra {matches}/{len(rows)} ca. Bảng đếm bên dưới chỉ dùng 19 ca diagnostic.</p>'
        body += table(g["totals"], dict(variant="Bản", vbo="Ghi VBO", ebo="Ghi EBO", lookups="Tra viewProj"))
        body += '<p class="note">VBO và EBO tính theo từng ca. Số lần tra viewProj lấy ở dòng cuối. Các bộ đếm không cho biết thời gian chạy.</p>'
        body += '<details><summary>Xem từng ca và kết quả bộ đếm</summary>'
        body += table(rows, dict(mode="Chế độ", case="Trạng thái", output="Đầu ra", counters="Bộ đếm", detail="Chi tiết"))
        section("B0 và B1 · Lưới, ma trận và ảnh", body+'</details>')
    if "reference" in data:
        body = '<p>Hai lần giải DOP853 với dung sai khác nhau. Chênh XYZ tính theo rₛ. Cột giải tích lấy sai số lớn nhất trong tám biến chuẩn hóa.</p>'
        body += table(data["reference"], dict(case="Tia", samples="Mốc kiểm tra", checkpoints="Mốc xuất",
                  max_control_xyz="Chênh XYZ", max_exact="Giải tích", max_N="max |N|", passed="Kết quả"))
        body += '<p class="note">Tia nghiêng dùng đối chiếu số. Dấu gạch ngang chỉ giá trị chưa có hoặc không áp dụng.</p>'
        section("R0 · Độ ổn định của nghiệm tham chiếu", body)
    if "sweep" in data:
        body = '<p>Sai số vị trí lớn nhất trên 17 mốc λ của tia nghiêng, theo đơn vị rₛ. Trục đứng dùng thang logarit. Trục ngang là bước h.</p>'
        body += chart(data["sweep"])
        body += '<p class="note">Đây là phép thử DP5 trên CPU FP64. Khi sai số xuống rất thấp, giảm bước tiếp có thể làm tăng ảnh hưởng của làm tròn.</p>'
        body += '<details><summary>Xem số bước, số lần gọi RHS và bậc hội tụ quan sát được</summary>'
        body += table(data["sweep"], dict(h="h", steps="Bước", rhs="RHS", max_xyz="Sai số XYZ", order="Bậc p"))
        section("DP5 trên CPU · Sai số theo bước tích phân", body+'</details>')
    if "solvers" in data:
        section("Đối chiếu solver tại cùng λ", table(data["solvers"],
                dict(case="Tia", variant="Bản", max_xyz="Sai số XYZ", max_angle="Sai số góc (rad)",
                     max_N="max |N|", accepted="Nhận", rejected="Loại", rhs="RHS", passed="Kết quả")))
    if "timing" in data:
        t = data["timing"]
        body = '<p>Tỷ số thời gian B0/B1 theo cặp. Giá trị lớn hơn 1 cho biết B1 nhanh hơn ở phạm vi đo tương ứng.</p>'
        body += table(t["comparisons"], dict(scene="Cảnh", metric="Đại lượng", pairs="Cặp dùng", median="Trung vị", minimum="Nhỏ nhất", maximum="Lớn nhất"))
        body += table(t["runs"], dict(run_id="Lượt", variant="Bản", rebuild_pct="Dựng lại (%)", grid_ms="Lưới (ms)", frame_ms="Khung (ms)", p99_ms="P99 (ms)", fps="FPS"))
        if "pairs" in t:
            body += table(t["pairs"], dict(pair_id="Cặp", order="Thứ tự", S_grid="S grid",
                          grid_reason="Lỗi lưới", S_frame="S frame", frame_reason="Lỗi khung"))
            body += "<p>Thời gian dưới sàn và khung có UBO thiếu chỉ dùng chẩn đoán. Dấu gạch ngang chỉ tỷ số bị khóa.</p>"
        section("Hiệu năng B0 và B1", body)
    else:
        section("Phạm vi kết quả", "<p>Chưa nạp lượt đo hiệu năng. Không có kết luận về FPS hay hệ số tăng tốc.</p>")
    if data["issues"]:
        section("Lưu ý", "".join("<p>"+escape(x)+"</p>" for x in data["issues"]))
    parts.append('<footer>'+escape(m["protocol"])+' &nbsp; · &nbsp; Python '+escape(m["python"])+' &nbsp; · &nbsp; '+escape(m["platform"])+'</footer></main></html>')
    return "".join(parts)
