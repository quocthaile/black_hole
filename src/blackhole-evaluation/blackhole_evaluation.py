"""blackhole-evaluation • Chạy python blackhole_evaluation.py demo để tạo dashboard trong results/."""
import argparse
import csv
from datetime import datetime, timezone
import platform
import sys

from core import grid, report, timing
from core.files import (ROOT, RAYS, ARCHIVE, PROTOCOL, digest, local, read_csv,
                        read_json, require, write_csv, write_json)

SCOPES = {
    "demo": "Dữ liệu lưới lịch sử và ba tia tính trên CPU. Chưa chạy renderer.",
    "cpu": "Kiểm tra lại hồ sơ B0/B1 lưu trữ từ Mesa tại 2c2a34b.",
    "reference": "Nghiệm số độc lập, hai ca giải tích và phép thử hội tụ CPU.",
    "initial": "B0 · λ = 0 sau initRay, trước Euler. Không đo sai số tích lũy hay tốc độ.",
    "benchmark": "Dữ liệu B0/B1 nhập từ một thí nghiệm riêng.",
    "compare": "Kiểm tra ba đoạn quỹ đạo cơ sở từ CSV. Chưa đánh giá giao điểm hoặc toàn ảnh."
}


def parse_args():
    parser = argparse.ArgumentParser(prog="blackhole-evaluation", description=__doc__)
    parser.add_argument("command", nargs="?", default="demo", choices=SCOPES)
    parser.add_argument("--experiment", help="benchmark, initial • đường dẫn tới experiment.json")
    parser.add_argument("--variant", choices=("B0", "B2", "B3"), help="initial: B0; compare: B2 hoặc B3")
    parser.add_argument("--csv", help="compare • tệp mốc chung")
    parser.add_argument("--out", help="Thư mục mới trong results/, ví dụ results/lan-01")
    a = parser.parse_args()
    if (a.command in ("benchmark", "initial")) != bool(a.experiment):
        parser.error("Chỉ benchmark và initial dùng và cần --experiment")
    if a.command == "initial":
        if a.variant != "B0" or a.csv:
            parser.error("initial cần --variant B0 và không dùng --csv")
    elif a.command == "compare":
        if a.variant not in ("B2", "B3") or not a.csv:
            parser.error("compare cần --variant B2 hoặc B3 và --csv")
    elif a.variant or a.csv:
        parser.error("Chỉ initial và compare dùng --variant; chỉ compare dùng --csv")
    return a


def execute(a, out, data):
    m = data["manifest"]
    def input_path(name, base=None):
        return local(name, base)

    def track(path):
        m["inputs"][path.relative_to(ROOT).as_posix()] = digest(path)
        return path
    protocol = read_json(track(PROTOCOL))
    m["protocol"] = protocol["version"]
    passed = True
    if a.command in ("cpu", "demo", "benchmark"):
        if a.command == "benchmark":
            config = track(input_path(a.experiment))
            experiment = read_json(config)
            m["experiment"] = experiment
            timing.validate_manifest(experiment, protocol)
            def source(key):
                path = input_path(experiment[key], config.parent)
                require(path.is_relative_to(config.parent), "Tệp thí nghiệm phải nằm cùng cây với JSON")
                if "collector" in experiment:
                    template = ROOT/"examples"/(key+".template.csv")
                    with path.open(encoding="utf-8-sig", newline="") as file:
                        header = next(csv.reader(file), [])
                    require(header == template.read_text(encoding="utf-8-sig").splitlines()[0].split(","),
                            f"Sai header {key}")
                    require(digest(path) == experiment["csv_sha256"][key], f"Sai SHA-256 {key}")
                return track(path)
            g = grid.fresh([source("diagnostic"), source("original")], experiment)
        else:
            track(ARCHIVE)
            g = grid.archive()
        data["grid"] = g
        passed &= g["passed"]
        data["issues"].extend(g["issues"])
        write_csv(out/"grid_cases.csv", g["cases"])
        write_csv(out/"grid_totals.csv", g["totals"])
        if a.command == "benchmark" and experiment.get("frames"):
            rows = read_csv(source("frames"), timing.COLUMNS)
            t = timing.analyze(rows, experiment, protocol, g["passed"])
            data["timing"] = t
            data["issues"].extend(t["issues"])
            for key in ("runs", "ratios", "comparisons", "pairs", "metrics"):
                write_csv(out/(key+".csv"), t.get(key))
            passed &= t["passed"]
    if a.command in ("demo", "reference", "compare", "initial"):
        import numpy as np
        import scipy
        from core.reference import reference
        from core.convergence import sweep
        from core.compare import compare, COLUMNS
        m.update(numpy=np.__version__, scipy=scipy.__version__)
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            rays = read_json(track(RAYS))
            m["reference_config"] = {k: protocol[k] for k in ("tight", "control", "limits")}
            if a.command == "initial":
                from core import initial, initial_protocol
                m.update(variant=a.variant, protocol=initial_protocol.SPEC["version"])
                track(initial_protocol.SPEC_FILE)
                config = track(input_path(a.experiment))
                rows = initial.load(config, ROOT, track, data, rays)
            summary, points = reference(rays, protocol)
            data["reference"] = summary
            write_csv(out/"reference.csv", summary)
            write_csv(out/"checkpoints.csv", points)
            stable = all(r["passed"] for r in summary)
            if a.command == "initial":
                return initial.evaluate(rows, rays, stable, data, out)
            if not stable:
                data["issues"].append("Nghiệm tham chiếu vượt ngưỡng. Dừng chấm solver và thử hội tụ.")
                return False
            if a.command == "compare":
                rows = read_csv(track(input_path(a.csv)), COLUMNS)
                m["variant"] = a.variant
                solvers, errors = compare(a.variant, rows, points, protocol["limits"])
                data["solvers"] = solvers
                passed &= all(r["passed"] for r in solvers)
                write_csv(out/"solvers.csv", solvers)
                write_csv(out/"errors.csv", errors)
            else:
                data["sweep"] = sweep(points, protocol["limits"])
                write_csv(out/"convergence.csv", data["sweep"])
    return bool(passed)


def main():
    a = parse_args()
    now = datetime.now(timezone.utc)
    out = local(a.out or f"results/{a.command}-{now:%Y%m%d-%H%M%S-%f}")
    require(out != ROOT/"results" and out.is_relative_to(ROOT/"results"), "Dùng --out results/tên-mới")
    out.mkdir(parents=True, exist_ok=False)
    m = dict(tool="blackhole-evaluation", tool_version="1.0", data_root=ROOT.name,
             command=a.command, scope=SCOPES[a.command], utc=now.isoformat(),
             python=platform.python_version(), platform=platform.system()+" "+platform.machine(),
             protocol="?", inputs={}, code={p.relative_to(ROOT).as_posix(): digest(p)
             for p in [ROOT/"blackhole_evaluation.py", *sorted((ROOT/"core").glob("*.py"))]})
    data = dict(manifest=m, issues=[])
    try:
        data["passed"] = execute(a, out, data)
        code = 0 if data["passed"] else 1
    except (ValueError, TypeError, KeyError, IndexError, OSError, ArithmeticError, ImportError, AttributeError, csv.Error) as exc:
        msg = str(exc)
        if isinstance(exc, ImportError):
            msg += " • Cài requirements.txt bằng trình thông dịch đang dùng."
        data["issues"].append(msg)
        data["passed"] = False
        code = 2
    write_json(out/"manifest.json", m)
    write_json(out/"dashboard.json", data)
    (out/"dashboard.html").write_text(report.html(data), encoding="utf-8")
    print(["PASS", "FAIL", "INVALID"][code], "|", m["tool"], a.command, "|", out/"dashboard.html")
    for issue in data["issues"]:
        print(issue)
    return code


def cli():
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
