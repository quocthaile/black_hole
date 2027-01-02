"""blackhole-evaluation • Chọn phép kiểm tra hoặc dùng batch với danh sách phiên đã khóa."""
import argparse
import csv
from datetime import datetime, timezone
import platform
import subprocess
import sys

from core import grid, provenance, report, timing
from core.files import (
    ROOT,
    RAYS,
    ARCHIVE,
    PROTOCOL,
    digest,
    local,
    read_csv,
    read_json,
    require,
    write_csv,
    write_json,
)

SCOPES = {
    "b15": "CPU FP64 · Euler lịch sử, Corrected Euler và fixed DP5; không đo GPU.",
    "demo": "Dữ liệu lưới lịch sử và ba tia tính trên CPU. Chưa chạy renderer.",
    "cpu": "Kiểm tra lại hồ sơ B0/B1 lưu trữ từ Mesa tại 2c2a34b.",
    "reference": "Nghiệm số độc lập, hai ca giải tích và phép thử hội tụ CPU.",
    "initial": "B0 · λ = 0 sau initRay, trước Euler. Không đo sai số tích lũy hay tốc độ.",
    "euler": "B0 · Forward Euler trên ba tia chỉ định. Tách sai lệch tích phân và sai lệch so với R0.",
    "b2": "B2 · Corrected Fixed-step DP5 trên GPU. Cấu hình A (000), hai mức h, ba tia chuẩn và năm ca sự kiện.",
    "af": "BlackHole3D · Kiểm số học hoặc ảnh A–F. Không dùng thời gian của lượt chẩn đoán.",
    "frame": "B2 snapshot hoặc A–F · Một lượt toàn khung thủ công. Chỉ xếp hạng timing đủ điều kiện.",
    "batch": "Đợt đo đã chọn. Mỗi phiên chỉ dùng một lần, kiểm lại từ raw.",
    "benchmark": "Dữ liệu B0/B1 nhập từ một thí nghiệm riêng.",
    "compare": "Kiểm tra ba đoạn quỹ đạo cơ sở từ CSV. Chưa đánh giá giao điểm hoặc toàn ảnh.",
}


def parse_args():
    """Validate command-specific inputs before creating a report."""
    parser = argparse.ArgumentParser(prog="blackhole-evaluation", description=__doc__)
    parser.add_argument("command", nargs="?", choices=SCOPES)
    parser.add_argument(
        "--experiment",
        help="benchmark, initial, euler, b2, af, frame • đường dẫn tới experiment.json",
    )
    parser.add_argument("--batch", help="Danh sách phiên và SHA-256 của index.json trong inputs/")
    parser.add_argument(
        "--test-only",
        action="store_true",
        help="Chỉ thử bộ đọc, loại khỏi đợt đo",
    )
    parser.add_argument(
        "--variant",
        choices=("B0", "B2", "B3", "development"),
        help="initial/euler: B0; b2: B2; af: development; frame: B2/development; compare: B2/B3",
    )
    parser.add_argument("--csv", help="compare • tệp mốc chung")
    parser.add_argument("--out", help="Thư mục mới trong results/, ví dụ results/lan-01")
    a = parser.parse_args()
    if not a.command:
        parser.print_help()
        parser.exit()
    if (a.command in provenance.VARIANTS) != bool(a.experiment):
        parser.error("Chỉ benchmark, initial, euler, b2, af và frame dùng và cần --experiment")
    if a.command == "batch" and not a.batch:
        parser.error("batch cần --batch inputs/<tệp>.json")
    if a.batch and (a.test_only or a.command not in (*provenance.VARIANTS, "batch")):
        parser.error("Đợt đo chỉ dùng dữ liệu có hồ sơ gốc")
    if a.test_only and a.command not in ("initial", "compare", "benchmark"):
        parser.error("Không có đường đọc fixture cho lệnh này")
    if a.command in ("initial", "euler", "b2", "af", "frame"):
        variants = provenance.VARIANTS[a.command]
        if a.variant not in variants or a.csv:
            parser.error(f"{a.command} cần --variant {'/'.join(variants)} và không dùng --csv")
    elif a.command == "compare":
        if a.variant not in ("B2", "B3") or not a.csv or not a.test_only:
            parser.error("CSV rời chỉ dùng cho compare --test-only --variant B2|B3 --csv <tệp>")
    elif a.variant or a.csv:
        parser.error(
            "Chỉ initial, euler, b2, af, frame và compare dùng --variant. Chỉ compare dùng --csv"
        )
    return a


def execute(a, out, data):
    """Run the selected checks and record their inputs and results."""
    m = data["manifest"]

    def input_path(name, base=None):
        if a.command in ("af", "frame", "batch"):
            provenance.frame_adapter().safe_path((base or ROOT) / name)
        return local(name, base)

    def track(path):
        m["inputs"][path.relative_to(ROOT).as_posix()] = digest(path)
        return path

    protocol = read_json(track(PROTOCOL), strict=True)
    m["protocol"] = protocol["version"]
    batch = None
    if a.batch:
        path = track(input_path(a.batch))
        if hasattr(a, "selection"):
            require(digest(path) == a.selection_hash, "BATCH_CHANGED")
            batch = a.selection
        else:
            batch = provenance.select(path)
    if a.command == "batch":
        passed = evaluate_batch(a, batch, out, data)
        if batch.get("blocks"):
            from core.complexity import export

            export(out, data.get("frame_runs", []), data)
        return passed
    if a.command == "af":
        from core.development import evaluate as af

        return af.evaluate(track(input_path(a.experiment)), track, data, out, batch)
    if a.command == "frame":
        from core import frame
        from core.development import config as af_config

        track(frame.b2.SPEC_FILE)
        if a.variant == af_config.VARIANT:
            track(af_config.SPEC_FILE)
        config = track(input_path(a.experiment))
        m["requested_variant"] = a.variant
        return frame.evaluate(config, track, data, out, batch)
    passed = True
    if a.command in ("cpu", "demo", "benchmark"):
        if a.command == "benchmark":
            config = track(input_path(a.experiment))
            experiment = read_json(config, strict=True)
            if not a.test_only:
                provenance.benchmark(config, experiment, m, batch)
            m["experiment"] = experiment
            timing.validate_manifest(experiment, protocol)

            def source(key):
                path = input_path(experiment[key], config.parent)
                require(
                    path.is_relative_to(config.parent),
                    "Tệp thí nghiệm phải nằm cùng cây với JSON",
                )
                if "collector" in experiment:
                    template = ROOT / "examples" / (key + ".template.csv")
                    with path.open(encoding="utf-8-sig", newline="") as file:
                        header = next(csv.reader(file), [])
                    require(
                        header
                        == template.read_text(encoding="utf-8-sig").splitlines()[0].split(","),
                        f"Sai header {key}",
                    )
                    require(digest(path) == experiment["csv_sha256"][key], f"Sai SHA-256 {key}")
                return track(path)

            g = grid.fresh([source("diagnostic"), source("original")], experiment)
        else:
            track(ARCHIVE)
            g = grid.archive()
        data["grid"] = g
        passed &= g["passed"]
        data["issues"].extend(g["issues"])
        write_csv(out / "grid_cases.csv", g["cases"])
        write_csv(out / "grid_totals.csv", g["totals"])
        if a.command == "benchmark" and experiment.get("frames"):
            rows = read_csv(source("frames"), timing.COLUMNS)
            t = timing.analyze(rows, experiment, protocol, g["passed"])
            data["timing"] = t
            data["issues"].extend(t["issues"])
            for key in ("runs", "ratios", "comparisons", "pairs", "metrics"):
                write_csv(out / (key + ".csv"), t.get(key))
            passed &= t["passed"]
    if a.command in ("demo", "reference", "compare", "initial", "euler", "b2", "b15"):
        import numpy as np
        import scipy
        from core.reference import reference
        from core.convergence import sweep
        from core.compare import compare, COLUMNS

        m.update(numpy=np.__version__, scipy=scipy.__version__)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            rays = read_json(track(RAYS), strict=True)
            m["reference_config"] = {k: protocol[k] for k in ("tight", "control", "limits")}
            if a.command in ("initial", "euler"):
                from core import initial, euler

                config = track(input_path(a.experiment))
                rows = provenance.probe(config, a.command, rays, track, m, batch, a.test_only)
            if a.command == "b2":
                from core import b2

                traces = provenance.b2_trace(
                    track(input_path(a.experiment)),
                    rays,
                    track,
                    m,
                    batch,
                )
            summary, points = reference(rays, protocol)
            data["reference"] = summary
            write_csv(out / "reference.csv", summary)
            write_csv(out / "checkpoints.csv", points)
            stable = all(r["passed"] for r in summary)
            if a.command == "initial":
                return initial.evaluate(rows, rays, stable, data, out)
            if a.command == "euler":
                require(stable, "R0_CONTROL")
                return euler.evaluate(rows, rays, points, protocol, data, out)
            if a.command == "b2":
                require(stable, "R0_CONTROL")
                return b2.evaluate(traces, rays, points, protocol, data, out)
            if not stable:
                data["issues"].append(
                    "Nghiệm tham chiếu vượt ngưỡng. Dừng chấm solver và thử hội tụ."
                )
                return False
            if a.command == "b15":
                from core import b15

                m["checkout_sha"] = subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
                ).strip()
                m["shader_sha256"] = {
                    variant: digest(ROOT.parent / variant / "geodesic.comp")
                    for variant in ("baseline", "cpu_hotpath", "fixed_step_dp5")
                }
                require(m["shader_sha256"]["baseline"] == m["shader_sha256"]["cpu_hotpath"],
                        "B15_LEGACY_SHADER_REVIEW")
                return b15.evaluate(rays, points, data, out)
            if a.command == "compare":
                rows = read_csv(track(input_path(a.csv)), COLUMNS)
                m["variant"] = a.variant
                solvers, errors = compare(a.variant, rows, points, protocol["limits"])
                data["solvers"] = solvers
                passed &= all(r["passed"] for r in solvers)
                write_csv(out / "solvers.csv", solvers)
                write_csv(out / "errors.csv", errors)
            else:
                data["sweep"] = sweep(points, protocol["limits"])
                write_csv(out / "convergence.csv", data["sweep"])
    return bool(passed)


def evaluate_batch(args, batch, out, data):
    """Recheck each pinned session before aggregating its metrics."""
    from core.development import batch as af_batch, config as af_config

    records = []
    frame_runs = []
    accuracy = []
    images = []
    evidence = {}
    passed = True
    for entry in batch["sessions"]:
        kind, session, analysis = (entry[k] for k in ("command", "session_id", "analysis_id"))
        scenes = provenance.collector()[0].SCENES if kind == "benchmark" else [kind]
        for scene in scenes:
            child = argparse.Namespace(**vars(args))
            child.selection = batch
            child.selection_hash = data["manifest"]["inputs"][
                local(args.batch).relative_to(ROOT).as_posix()
            ]
            child.command = kind
            child.variant = entry["variant"]
            child.experiment = f"inputs/{session}/{analysis}/{scene}/experiment.json"
            target = out / session / scene
            code, report_data = run_report(child, target)
            require(
                code != 2
                and report_data["manifest"]["verified"],
                f"INVALID {session}/{scene} " + " ".join(report_data["issues"]),
            )
            # A valid FAIL still contributes evidence to the batch.
            # INVALID or unverified children were rejected above.
            passed &= code == 0
            source = report_data["manifest"]["experiment"]
            raw = source.get("raw", {})
            controls = raw.get("settings", {})
            info = dict(
                batch_id=batch["batch_id"],
                **entry,
                scene=scene,
                configuration=controls.get("configuration"),
                flags=controls.get("flags"),
                solver=controls.get("solver"),
                mode=raw.get("mode"),
                raw=source.get("raw_manifest", source.get("raw_session")),
                target=raw.get("target", raw.get("run_id")),
                gpu_scope=raw.get("gpu_scope"),
                capture_id=raw.get("capture_id", source.get("validation_id")),
                config_sha256=raw.get("build_id", source.get("config_sha256")),
                report=(target / "dashboard.html").relative_to(out).as_posix(),
                reason="",
            )
            if kind == "af":
                if batch.get("design") == provenance.AB_DESIGN:
                    require(
                        raw["config"] in ("A", "B") and raw["tolerance"] == "default",
                        "AB_DIAGNOSTIC",
                    )
                info["scene"] = raw["scene"]
                records.extend(af_batch.diagnostics(info, report_data["af"]))
                accuracy.extend(af_batch.accuracy_rows(raw, info["report"], report_data["af"]))
                images.extend(af_batch.image_rows(raw, info["report"], report_data["af"]))
                key = af_batch.evidence_key(raw)
                evidence.setdefault(key, []).append(
                    f'{session}/{analysis} ({report_data["status"]})'
                )
            elif kind == "frame":
                run = dict(report_data["frame_runs"][0], report=info["report"])
                if run["variant"] == af_config.VARIANT:
                    startup = report_data["manifest"]["startup"]
                    run["evidence_key"] = af_batch.evidence_key(
                        dict(
                            raw,
                            gl_renderer=startup["gl_renderer"],
                            gl_version=startup["gl_version"],
                        )
                    )
                frame_runs.append(run)
                for metric in report_data["frame_metrics"]:
                    records.append(
                        dict(
                            info,
                            scene=run["scene"],
                            case=run["mode"],
                            samples=metric["samples"],
                            metric=metric["metric"] + " (" + metric["unit"] + ")",
                            value=metric["value"],
                            reason=metric["reason"] or run["reason"],
                            passed=None,
                            status=run["status"],
                        )
                    )
            elif kind == "b2":
                for group in report_data["b2"]["groups"]:
                    records.append(
                        dict(
                            info,
                            case=group["case"],
                            samples=group["checkpoints"],
                            metric=f"max_xyz (h={group['h']})",
                            value=group["max_xyz"],
                            passed=group["passed"],
                        )
                    )
                for event in report_data["b2"]["events"]:
                    records.append(
                        dict(
                            info,
                            case=event["case"],
                            samples=1,
                            metric=f"event (h={event['h']})",
                            value=event["event"],
                            passed=event["passed"],
                        )
                    )
            elif kind == "euler":
                for group in report_data["euler"]["groups"]:
                    records.append(
                        dict(
                            info,
                            case=group["case"],
                            samples=group["checkpoints"],
                            metric="max_integration_xyz",
                            value=group["max_integration_xyz"],
                            passed=None,
                            reason="Chưa quy định ngưỡng tích phân riêng",
                        )
                    )
                    records.append(
                        dict(
                            info,
                            case=group["case"],
                            samples=group["checkpoints"],
                            metric="max_model_xyz",
                            value=group["max_model_xyz"],
                            passed=group["physics_pass"],
                        )
                    )
            elif kind == "initial":
                for group in report_data["initial"]["groups"]:
                    records.append(
                        dict(
                            info,
                            case=group["case"],
                            samples=group["valid"],
                            metric="eta_max",
                            value=group["eta_max"],
                            passed=group["physical_pass"],
                        )
                    )
            else:
                if scene == "static":
                    cases = report_data["grid"]["cases"]
                    records.append(
                        dict(
                            info,
                            case="validation",
                            samples=len(cases),
                            metric="matches",
                            value=sum(r["output"] == "PASS" for r in cases),
                            passed=report_data["grid"]["passed"],
                        )
                    )
                if "timing" not in report_data:
                    reason = (
                        source["vsync_status"] if not source["grid_valid"] else "Thiếu lượt timing"
                    )
                    records.append(
                        dict(
                            info,
                            case=scene,
                            samples=None,
                            metric="timing",
                            value=None,
                            passed=None,
                            reason=reason,
                        )
                    )
                for metric in report_data.get("timing", {}).get("metrics", []):
                    records.append(
                        dict(
                            info,
                            case=scene,
                            samples=metric["pairs"],
                            metric=metric["metric"],
                            value=metric["median"],
                            passed=metric["median"] is not None,
                            reason="" if metric["median"] is not None else metric["status"],
                        )
                    )
    for row in records:
        if row["command"] == "frame":
            continue
        if row["passed"] is None:
            row["status"] = "CHƯA ĐO" if row["value"] is None else "—"
        else:
            row["status"] = "ĐẠT" if row["passed"] else "KHÔNG ĐẠT"
    if batch.get("blocks"):
        # Validate every block before publishing aggregate CSVs.
        design = batch.get("design")
        if design == provenance.AB_DESIGN:
            data["manifest"]["design"] = design
            keys = {r["evidence_key"] for r in frame_runs}
            require(set(evidence).issubset(keys), "AB_DIAGNOSTIC_BUILD")
        pairs = af_batch.pair_blocks(frame_runs, batch["blocks"], design=design)
        data.update(af_pairs=pairs, speedups=af_batch.speedups(pairs))
    if accuracy:
        data["af_accuracy"] = accuracy
        write_csv(out / "accuracy.csv", accuracy)
    if images:
        data["af_images"] = images
        write_csv(out / "image_summary.csv", images)
    for run in frame_runs:
        if "evidence_key" in run:
            matches = evidence.get(run["evidence_key"], [])
            run["diagnostics"] = (
                "; ".join(matches) or "Chưa chọn hồ sơ cùng build, máy và cấu hình"
            )
    if "af_pairs" in data:
        write_csv(out / "pairs.csv", data["af_pairs"])
        write_csv(out / "speedups.csv", data["speedups"])
    elif any(r["variant"] == af_config.VARIANT and r["mode"] == "timing" for r in frame_runs):
        data["issues"].append("Chưa chỉ định blocks A–F. Không tự ghép hoặc xếp hạng tốc độ.")
    if frame_runs:
        from core import frame

        data.update(frame_runs=frame_runs, frame_groups=frame.groups(frame_runs))
        # Non-timing rows lack frame statistics in mixed batches.
        columns = dict.fromkeys(key for run in frame_runs for key in run)
        write_csv(out / "summary.csv", [columns | run for run in frame_runs])
        write_csv(out / "groups.csv", data["frame_groups"])
    data["manifest"].update(batch_id=batch["batch_id"], verified=True)
    data["batch"] = records
    write_csv(out / "batch.csv", records)
    return passed


def run_report(a, out):
    """Write a new report and return its exit code and data."""
    now = datetime.now(timezone.utc)
    out.mkdir(parents=True, exist_ok=False)
    # Hash actual source bytes, including comments and docstrings.
    # A matching numerical report need not have the same code hashes.
    m = dict(
        tool="blackhole-evaluation",
        tool_version="1.2",
        data_root=ROOT.name,
        test_only=a.test_only,
        verified=False,
        argv=sys.argv,
        command=a.command,
        scope=SCOPES[a.command],
        utc=now.isoformat(),
        python=platform.python_version(),
        platform=platform.system() + " " + platform.machine(),
        protocol="?",
        inputs={},
        code={
            p.relative_to(ROOT).as_posix(): digest(p)
            for p in [ROOT / "blackhole_evaluation.py", *sorted((ROOT / "core").rglob("*.py"))]
        },
    )
    data = dict(manifest=m, issues=[])
    if a.test_only:
        m["scope"] = "FIXTURE · Chỉ kiểm thử bộ đọc. " + m["scope"]
    try:
        data["passed"] = execute(a, out, data)
        code = 0 if data["passed"] else 1
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        ArithmeticError,
        ImportError,
        AttributeError,
        csv.Error,
        subprocess.SubprocessError,
    ) as exc:
        m["verified"] = False
        msg = str(exc)
        if isinstance(exc, ImportError):
            msg += " • Cài requirements.txt bằng trình thông dịch đang dùng."
        data["issues"].append(msg)
        data["passed"] = False
        code = 2
    data["status"] = ["ĐẠT", "KHÔNG ĐẠT", "KHÔNG HỢP LỆ"][code]
    if a.command == "frame":
        if code == 0:
            data["status"] = data["frame_runs"][0]["status"]
        elif code == 2:
            write_csv(
                out / "summary.csv",
                [dict(status=data["status"], reason=" · ".join(data["issues"]))],
            )
    if a.command == "af" and code == 0 and m["mode"] == "images":
        if not m["experiment"]["against"]:
            data["status"] = "HỒ SƠ ẢNH HỢP LỆ · CHƯA SO SÁNH"
        elif m["experiment"]["raw"]["settings"]["lodEnabled"]:
            data["status"] = "ĐÚNG MỨC VÀ PHỤC HỒI · CHƯA CHỐT NGƯỠNG ẢNH GIẢM"
    if (
        a.command == "batch"
        and code == 0
        and (data.get("frame_runs") or any(row["command"] == "af" for row in data["batch"]))
    ):
        data["status"] = "HỒ SƠ HỢP LỆ"
    write_json(out / "manifest.json", m)
    write_json(out / "dashboard.json", data)
    (out / "dashboard.html").write_text(report.html(data), encoding="utf-8")
    print(
        "FIXTURE" if a.test_only else m["tool"],
        "|",
        a.command,
        "|",
        ["PASS", "FAIL", "INVALID"][code],
        "|",
        out / "dashboard.html",
    )
    for issue in data["issues"]:
        print(issue)
    return code, data


def main():
    """Resolve the output directory and enforce fixture isolation."""
    a = parse_args()
    now = datetime.now(timezone.utc)
    if a.test_only:
        category = "fixtures/"
    elif a.command in ("demo", "cpu"):
        category = "examples/"
    else:
        category = ""
    destination = a.out or f"results/{category}{a.command}-{now:%Y%m%d-%H%M%S-%f}"
    if a.command in ("af", "frame", "batch"):
        provenance.frame_adapter().safe_path(ROOT / destination)
    out = local(destination)
    require(
        out != ROOT / "results"
        and out.is_relative_to(ROOT / "results"),
        "Dùng --out results/tên-mới",
    )
    require(
        out.is_relative_to(ROOT / "results/fixtures") == a.test_only,
        "Dùng results/fixtures/<tên-mới> riêng cho --test-only",
    )
    return run_report(a, out)[0]


def cli():
    """Print CLI diagnostics in UTF-8 and exit with the report code."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        print(f"INVALID | {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
