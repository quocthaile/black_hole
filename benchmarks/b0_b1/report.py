"""Render verified derived tables without touching raw or recomputing speedups.
python benchmarks/b0_b1/report.py --session benchmarks/results/first --analysis-id review
Creates report.md, dashboard.json/html and two SVG figures beside analysis.json.
"""
import argparse
from html import escape
from pathlib import Path
from statistics import median
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.session import (EVALUATION, P, SCENES, SUITES, digest, inventory, read_csv, read_json,
                    require, safe_id, session_path, write_json)
from core.report import STYLE, table


def svg(runs, pairs, grid):
    """Use only paired observations. Break the line at missing sweep levels."""
    fields = [("grid_ms", "CPU generateGrid · ms/lần")] if grid else [
        ("frame_ms", "Thời gian khung · ms"), ("p99_ms", "P99 · ms")]
    scope = "grid" if grid else "frame"
    scenes = [s for s in SCENES if not grid or s != "camera"]
    valid = {r["pair_id"] for r in pairs if r[scope+"_valid"] == "True"}
    groups = {s: [r for r in runs if r["scene"] == s and r["pair_id"] in valid] for s in scenes}
    height = len(fields)*300+65
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {height}" font-family="Segoe UI, sans-serif" font-size="14">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="720" y="25" fill="#086b69">● B0</text><text x="800" y="25" fill="#b04916">● B1</text>']
    for panel, (metric, title) in enumerate(fields):
        top = 300 * panel
        parts.append(f'<text x="24" y="{top+25}" font-size="18">{title}</text>')
        peak = max([float(r[metric]) for group in groups.values() for r in group] or [1])
        for i in range(5):
            y = top+235-45*i
            parts.append(f'<path d="M80 {y}H850" stroke="#dfe9ea"/>')
            if valid:
                parts.append(f'<text x="73" y="{y+5}" text-anchor="end">{peak*i/4:.4g}</text>')
        previous = {}
        for i, scene in enumerate(scenes):
            group = groups[scene]
            count = len(group)//2
            x = 135+165*i
            label = scene
            if grid:
                b1 = next((r for r in group if r["variant"] == "B1"), None)
                if b1:
                    x = 110 + float(b1["p"])*700
                    label = f'{float(b1["p"])*100:g}%'
                else:
                    x = 110 + SCENES[scene]*70
            parts.append(f'<text x="{x}" y="{top+259}" text-anchor="middle">{label}</text>')
            parts.append(f'<text x="{x}" y="{top+280}" text-anchor="middle">n={count}</text>')
            if count < P["min_pairs"]:
                previous.clear()
                parts.append(f'<text x="{x}" y="{top+140}" text-anchor="middle" fill="#876c58">—</text>')
                continue
            for variant, color in [("B0", "#086b69"), ("B1", "#b04916")]:
                values = [float(r[metric]) for r in group if r["variant"] == variant]
                ys = [top+235-180*v/peak for v in values]
                center = median(ys)
                pos = x if grid else x + (-13 if variant == "B0" else 13)
                if grid and variant in previous:
                    left, last = previous[variant]
                    parts.append(f'<path d="M{left} {last}L{pos} {center}" stroke="{color}" stroke-width="2"/>')
                previous[variant] = pos, center
                parts.append(f'<path d="M{pos} {min(ys)}V{max(ys)}" stroke="{color}" stroke-width="2"/>')
                for j, y in enumerate(ys):
                    offset = 4*(j-(count-1)/2)
                    parts.append(f'<circle cx="{pos+offset}" cy="{y}" r="2.8" fill="{color}" opacity=".55"/>')
                parts.append(f'<circle cx="{pos}" cy="{center}" r="5" fill="{color}"/>')
    caption = ("X = tỷ lệ dựng B1 cùng đầu vào q · B0 dựng 100%" if grid else "Cảnh theo lịch")
    if not valid:
        caption = "Chưa có cặp hợp lệ trong phạm vi này"
    parts.append(f'<text x="25" y="{height-25}">{caption} · Trung vị và min–max · n là số cặp</text></svg>')
    return "".join(parts)


def suite_totals(cases):
    totals = []
    for suite, names in SUITES.items():
        group = [r for r in cases if r["mode"] == suite]
        require([r["case"] for r in group] == names, "CASE_ORDER")
        row = dict(suite=suite, matches=sum(r["status"] == "MATCH" for r in group))
        for column in ("different_vertices", "different_indices", "matrix_diff", "uniform_diff",
                       "grid_different_pixels", "tex_different_pixels", "final_different_pixels"):
            values = [int(r[column]) for r in group if r[column] != ""]
            row[column] = sum(values) if values else None
        for prefix in ("b0", "b1"):
            vbo = sum(int(r[prefix+"_vbo"]) for r in group)
            ebo = sum(int(r[prefix+"_ebo"]) for r in group)
            lookup = group[-1][prefix+"_viewProj_lookups_total"]
            row[prefix] = f"{vbo}/{ebo}/{lookup}"
        totals.append(row)
    return totals


def markdown(rows, fields):
    if not rows:
        return "Chưa có dữ liệu."
    lines = ["| "+" | ".join(fields.values())+" |", "|"+"---|"*len(fields)]
    for row in rows:
        cells = []
        for key in fields:
            value = row[key]
            text = "—" if value is None or value == "" else str(value)
            cells.append(text.replace("|", "/"))
        lines.append("| "+" | ".join(cells)+" |")
    return "\n".join(lines)


def render(session, out):
    from b0_b1.analyze import profile_rows, verified_session
    require(inventory(out, ["files.json"]) == read_json(out/"files.json"), "Changed or already reported")
    summary = read_json(out/"analysis.json")
    require(summary["index_sha256"] == digest(session/"index.json"), "Reanalyze the current index")
    plan, index, gate, _, _, _ = verified_session(session)
    require(summary["session_id"] == session.name and summary["analysis_id"] == out.name
            and summary["checkout_sha"] == plan["checkout_sha"] and summary["snapshot_sha"] == plan["snapshot_sha"]
            and summary["validation_id"] == gate["validation_id"], "REPORT_IDENTITY")
    tables = {}
    for name in ("validation", "runs", "comparisons", "scenes", "overhead", "profile"):
        path = out/(name+".csv")
        tables[name] = read_csv(path) if path.exists() else []
    # Check the derived scope, target, sample counts and times against raw.
    profiles = {job["run_id"]: job for job in plan["schedule"] if job["mode"] == "profile"}
    for row in tables["profile"]:
        require(row["run_id"] in profiles, "REPORT_PROFILE_ID")
        item = profiles.pop(row["run_id"])
        expected = profile_rows(session, plan, gate, index, item)
        require(row == {k: "" if v is None else str(v) for k, v in expected.items()}, "REPORT_PROFILE")
    for scene, link in summary["reports"].items():
        dashboard = EVALUATION/"results"/session.name/out.name/scene/"dashboard.html"
        require(scene in SCENES and Path(link["path"]) == dashboard and dashboard.is_file(), "REPORT_LINK")
    tables["totals"] = suite_totals(tables["validation"])
    data = dict(summary, branch=plan["branch"], dirty_paths=plan["dirty_paths"], **tables, issues=read_json(out/"issues.json"))
    write_json(out/"dashboard.json", data)
    status = summary["context"]
    title = f'B1 · {summary["session_id"]} / {summary["analysis_id"]}'
    lines = [f'Windows {summary["machine"]["windows_build"]} · {status["gl_renderer"]} · {status["gl_version"]}',
             f'Nhánh {plan["branch"] or "(detached HEAD)"} · Snapshot {summary["snapshot_sha"]} · Checkout {summary["checkout_sha"]}',
             f'Validation {summary["validation_id"]} · Raw {summary["raw_session"]}',
             f'{status["vsync_status"]} · {status["gl_status"]} · Objects cần {status["ubo3"].split(",")[0]} byte, cấp {status["ubo3"].split(",")[1]} byte',
             "Chỉ xác nhận trùng bit trên driver này. Barrier gốc chỉ dùng SHADER_IMAGE_ACCESS. Chưa đánh giá độ chính xác vật lý.",
             "Diagnostic lấy ảnh lưới cả 19 ca, compute và ảnh cuối ở initial, orbit, mass_only. Original chỉ bỏ ảnh lưới.",
             f'Đối chứng x_only và repeat_x sai {summary["controls"]["negative_x"]} đỉnh. Đã bắt MISSING và FRAME_ORDER.']
    if not tables["runs"]:
        lines.append("Timing chính chưa có dữ liệu. Không có kết luận về tăng tốc.")
    else:
        lines.append("Δ thời gian tính bằng B0 trừ B1, Δ FPS bằng B1 trừ B0. Tỷ số B0/B1 dưới 1 nghĩa là B1 chậm hơn.")
    if status["gl_status"] != "OK":
        lines.append("UBO thiếu dung lượng. Thời gian khung chỉ dùng chẩn đoán.")
    if tables["profile"]:
        lines.append("Profile riêng: CPU đo cả hàm, có thể gồm phát query. GPU đo từng lệnh GL, "
                     "chịu ảnh hưởng của phụ thuộc và lịch thực thi. Không cộng hai loại thời gian "
                     "hoặc suy ra tăng tốc so với phiên đo tay B2.")
    for scene, flag in summary["instrumentation_sensitive"].items():
        if flag:
            lines.append(scene+" · instrumentation_sensitive. Chưa tách được tác động lên khung khỏi nhiễu đo.")
        elif flag is None:
            lines.append(scene+" · Chưa đủ cặp hợp lệ để kết luận về nhiễu đo.")
        else:
            lines.append(scene+" · Chênh lệch của đối chứng nhỏ hơn chênh lệch khung B0 và B1.")
    md = ["# "+title, *lines]
    html = ['<!doctype html><html lang="vi"><meta charset="utf-8"><title>'+escape(title)+'</title>',
            '<style>'+STYLE+'main{overflow-wrap:anywhere}</style><main><header><h1>'+escape(title)+'</h1>',
            *["<p>"+escape(line)+"</p>" for line in lines], "</header>"]
    sections = [
        ("A · Đối chiếu hai bản", "totals", dict(suite="Suite", matches="Khớp", different_vertices="Đỉnh sai",
          different_indices="Chỉ số sai", matrix_diff="Ma trận", uniform_diff="Uniform", grid_different_pixels="Lưới",
          tex_different_pixels="Compute", final_different_pixels="Cuối", b0="B0 VBO/EBO/tra", b1="B1 VBO/EBO/tra")),
        ("B · Theo lượt", "runs", dict(scene="Cảnh", run_id="Lượt", variant="Bản", q="q", p="p", grid0_ns="Lưới 0 ns",
          frame0_ns="Khung 0 ns", grid_ms="CPU ms/lần", frame_ms="Khung ms", fps="FPS", p99_ms="P99 ms", floor_ns="Sàn ns")),
        ("C · Theo cảnh", "scenes", dict(scene="Cảnh", metric="Chỉ số", pairs="Cặp", median="Trung vị",
          minimum="Min", maximum="Max", status="Trạng thái")),
        ("Chi tiết từng cặp", "comparisons", dict(pair_id="Cặp", order="Thứ tự", S_grid="S grid",
          S_frame="S frame", grid_reason="Lỗi grid", frame_reason="Lỗi frame")),
        ("Đối chứng chi phí đo", "overhead", dict(pair_id="Cặp", variant="Bản", delta_frame_ms="Δ ms", delta_p99_ms="Δ P99 ms")),
        ("Profile riêng · ns", "profile", dict(run_id="Lượt", target="Target", gpu_scope="Phạm vi GPU",
          gpu_queries="Query", grid_ns="CPU generateGrid", draw_grid_ns="CPU drawGrid",
          dispatch_cpu_ns="CPU dispatch", quad_cpu_ns="CPU quad",
          gpu_grid_ns="GPU grid", grid_samples="Mẫu grid", grid_reason="Thiếu grid",
          gpu_compute_ns="GPU compute", compute_samples="Mẫu compute", compute_reason="Thiếu compute",
          gpu_quad_ns="GPU quad", quad_samples="Mẫu quad", quad_reason="Thiếu quad", build_id="Build")),
        ("Chi tiết từng ca", "validation", dict(mode="Suite", case="Ca", status="Kết quả", max_abs_dy_m="Max |Δy| m",
          grid_different_pixels="Lưới", tex_different_pixels="Compute", final_different_pixels="Cuối"))]
    for heading, name, fields in sections:
        md.extend(["## "+heading, markdown(tables[name], fields)])
        html.append("<section><h2>"+heading+"</h2>"+(table(tables[name], fields) or "Chưa có dữ liệu.")+"</section>")
    for name in ("grid", "frame"):
        figure = svg(tables["runs"], tables["comparisons"], name == "grid")
        (out/(name+".svg")).write_text(figure, encoding="utf-8")
        md.append(f"![{name}]({name}.svg)")
        html.append("<section>"+figure+"</section>")
    if data["issues"]:
        html.append("<section><h2>Lượt bị loại và cảnh báo</h2>")
        md.append("## Lượt bị loại và cảnh báo")
        for issue in data["issues"]:
            label = issue.get("run_id", issue.get("pair_id", issue.get("scene", "")))
            message = f'{label} · {issue["scope"]} · {issue["code"]}'
            if issue.get("event_flags") == 8:
                message += f' · Mất focus từ frame {issue["frame"]}.'
            if "available" in issue:
                message += " Số mẫu GPU có dữ liệu " + ", ".join(
                    f"{key} {count}" for key, count in issue["available"].items())
            html.append("<p>"+escape(message)+"</p>")
            md.append("- "+message)
        html.append("</section>")
    for scene, link in summary["reports"].items():
        url = Path(link["path"]).as_uri()
        html.append(f'<p><a href="{escape(url)}">blackhole-evaluation · {scene}</a></p>')
        md.append(f"[blackhole-evaluation · {scene}]({url})")
    (out/"report.md").write_text("\n\n".join(md)+"\n", encoding="utf-8")
    (out/"dashboard.html").write_text("".join(html)+"</main></html>", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=session_path)
    parser.add_argument("--analysis-id", required=True, type=safe_id)
    args = parser.parse_args()
    directory = args.session/"derived"/args.analysis_id
    render(args.session, directory)
    print(directory/"dashboard.html")
