"""Start a fresh Black Hole baseline campaign using the pinned research checkout.

Run from research/blackhole-b3-adaptive at b547c0e with this file in a
separate analysis worktree. Example for Windows after the setup stage:
    py -3.12 ../bh-analysis/tools/analysis/start_mx230_baseline.py b0 --tag mx230-01

Stages call the repository CLI. Raw sessions remain under benchmarks/results,
with a separate JSONL command log in build. Failed captures are never reused.
An excluded numerical result (exit 1) can be documented for historical B0.
Invalid evidence, an unexpected renderer or a changed checkout stops execution.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone


REVISION = "b547c0eed6ba3873c8dee88467aa730df4740414"
BRANCH = "research/blackhole-b3-adaptive"
EV = Path("src/blackhole-evaluation")
BUILD = Path("build/msvc-vs2026")
RAW = Path("benchmarks/results")
PY = Path("build/evaluation/Scripts/python.exe").absolute()
RUN = "benchmarks/run.py"
CLI = EV / "blackhole_evaluation.py"
AID = "verify"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check_source():
    require(git("branch", "--show-current") == BRANCH, "Chạy từ checkout " + BRANCH)
    require(git("rev-parse", "HEAD") == REVISION, "Cần đúng revision " + REVISION)
    require(not git("status", "--porcelain"), "Giữ checkout thu dữ liệu sạch")
    spec = read(EV / "configs/development.json")
    require(spec["compute"] == [200, 150] and spec["lod_compute"] == [100, 75], "Cần P3")


def validate_device(meta):
    require(meta["checkout_sha"] == REVISION and meta["machine"]["ac"] == "Online",
            "Sai commit hoặc máy không cắm nguồn AC")
    require(meta["machine"]["power_plan"], "Không xác định power plan")


def device_key(meta):
    validate_device(meta)
    require(meta["status"] == "OK" and meta["source"] == "gpu"
            and meta["build"] == "MSVC-Release" and not meta["dirty_paths"],
            "Kiểm tra trạng thái, build, Git và nguồn dữ liệu")
    require("MX230" in meta["gl_renderer"].upper(), "Sai GPU " + meta["gl_renderer"])
    return meta["machine"], meta["gl_renderer"], meta["gl_version"]


def validate_report(report, meta, code, kind):
    manifest = read(report / "manifest.json")
    dashboard = read(report / "dashboard.json")
    require(manifest["verified"] is True and manifest["test_only"] is False
            and manifest["command"] == kind and manifest["capture_id"] == meta["capture_id"]
            and manifest["checkout_sha"] == REVISION and manifest["session_id"] == meta["session_id"]
            and dashboard["passed"] is (code == 0), "Không xác thực được báo cáo")
    require(code == 0 or (kind in ("initial", "euler") and code == 1),
            "Không đạt điều kiện chấm")
    if kind == "b2":
        lock = read(report / "b2_lock.json")
        require(lock["configuration"] == "A" and lock["capture_id"] == meta["capture_id"]
                and lock["build_id"] == meta["build_id"] and lock["h"] == 1/32
                and lock["control_h"] == 1/64
                and lock["index_sha256"] == sha(RAW / meta["session_id"] / "index.json"),
                "Sai khóa B2")
    else:
        require((report / (kind + "_summary.csv")).is_file(), "Thiếu bảng sai số B0")


def replay_policy(gate, code, driver_supplied, renderer=None, gl_version=None):
    ctx = gate["context"]
    require(gate["equivalent"] is True and "MX230" in ctx["gl_renderer"].upper(),
            "B0/B1 không khớp hoặc không chạy trên MX230")
    if renderer is not None:
        require((ctx["gl_renderer"], ctx["gl_version"]) == (renderer, gl_version),
                "Thiết bị replay khác phiên B0")
    if not gate["timing_allowed"]:
        require(code == 2 and ctx["vsync_status"] == "VSYNC_UNVERIFIED"
                and not gate["frame_valid"], "Kiểm tra lỗi validation_gate")
        return "diagnostic"
    require(code == 0 and driver_supplied and ctx["vsync_status"] == "VERIFIED",
            "Thiếu bằng chứng VSync hoặc validate thất bại")
    if gate["frame_valid"]:
        require(ctx["gl_status"] == "OK", "Không đủ điều kiện frame")
        return "grid_and_frame"
    return "grid_only"


class Campaign:
    def __init__(self, tag):
        self.tag = tag
        self.log_dir = Path("build") / ("baseline-" + tag)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def record(self, **details):
        with (self.log_dir / "events.jsonl").open("a", encoding="utf-8") as stream:
            item = dict(utc=datetime.now(timezone.utc).isoformat(), revision=REVISION, **details)
            stream.write(json.dumps(item, ensure_ascii=False) + "\n")

    def run(self, *args, cwd=None, allow=(0,)):
        argv = [str(x) for x in args]
        print(">", subprocess.list2cmdline(argv), flush=True)
        self.record(command=argv, cwd=str(cwd or "."))
        code = subprocess.run(argv, cwd=cwd).returncode
        self.record(exit_code=code, command=argv)
        require(code in allow, f"Lệnh trả mã {code}. Xem log hoặc dashboard trước khi tiếp tục.")
        return code

    def setup(self):
        if not PY.exists():
            self.run(sys.executable, "-m", "venv", "build/evaluation")
        self.run(PY, "-m", "pip", "install", "-r", EV / "requirements.txt")
        self.check_snapshots()
        self.run("cmake", "--preset", "msvc-vs2026", "-DBLACK_HOLE_B1_BENCHMARK=ON",
                 "-DPython3_EXECUTABLE=" + str(PY))
        self.run("cmake", "--build", "--preset", "MSVC-Release", "--parallel", "4")
        self.run(PY, "-m", "unittest", "discover", "-s", "benchmarks/tests", "-v")
        self.run(PY, "-m", "unittest", "discover", "-s", "tests", "-v", cwd=EV)
        self.run(PY, "benchmarks/tests/test_gpu_scope.py", "--generated", BUILD / "generated/b1")
        print("Xác nhận MX230 trong Windows Graphics và bằng chứng NVIDIA theo §02.3.")
        print("Thư mục EXE", BUILD / "bin/Release")

    def check_snapshots(self):
        self.run(PY, "benchmarks/b0_b1/generate.py", "--check")
        self.run(PY, "benchmarks/b2/check_snapshot.py", "--check")

    def new(self, suffix):
        name = f"{self.tag}-{suffix}"
        for folder in (RAW, EV / "inputs", EV / "results"):
            require(not (folder / name).exists(), "Đã có dữ liệu cho " + name + ". Giữ lại và dùng tag mới.")
        return RAW / name

    def probe(self, kind, expected=None):
        session = self.new(kind)
        self.run(PY, RUN, kind, "--build", BUILD, "--session", session)
        sub = "B2" if kind == "b2" else "B0_" + kind
        meta = read(session / "raw" / sub / "manifest.json")
        device = device_key(meta)
        require(expected is None or device == expected, "Đổi máy hoặc thiết lập giữa các probe")
        code = self.run(PY, RUN, kind + "-analyze", "--session", session, "--analysis-id", AID,
                        allow=(0, 1))
        report = EV / "results" / session.name / AID / kind
        validate_report(report, meta, code, kind)
        self.record(session=session.name, command=kind, passed=code == 0,
                    gl_status=meta.get("gl_status"), report=str(report))
        print(report / "dashboard.html", "ĐẠT" if not code else "B0 TRƯỢT TIÊU CHÍ SỐ HỌC")
        if meta.get("gl_status") == "UBO_UNDERSIZED":
            print("UBO_UNDERSIZED. Ảnh B0 chỉ dùng chẩn đoán.")
        return device

    def b0(self):
        self.new("euler")
        initial = self.probe("initial")
        self.probe("euler", initial)

    def replay(self, driver):
        session = self.new("replay")
        first = read(RAW / (self.tag + "-initial") / "raw/B0_initial/manifest.json")
        machine, renderer, version = device_key(first)
        args = ["--session", session]
        evidence = ["--driver", driver] if driver else []
        self.run(PY, RUN, "prepare", *args, "--build", BUILD, "--with-profile", *evidence)
        plan = read(session / "plan.json")
        validate_device(plan)
        require(plan["machine"] == machine and plan["branch"] == BRANCH, "Replay khác máy hoặc nhánh")
        code = self.run(PY, RUN, "validate", *args, allow=(0, 2))
        gate = read(session / "validation_gate.json")
        policy = replay_policy(gate, code, bool(driver), renderer, version)
        self.record(session=session.name, scope=policy, validation_id=gate["validation_id"])
        print("Phạm vi có thể đánh giá", policy)
        if policy == "diagnostic":
            print("VSync chưa xác nhận. Chỉ chạy profile và phân tích chẩn đoán.")
        elif policy == "grid_only":
            print("Chỉ xét S_grid. Không công bố FPS, P99 hoặc S_frame.")
        profile_code = self.run(PY, RUN, "profile", *args, "--gpu", "if-supported", allow=(0, 2))
        timing_code = None
        if not profile_code and policy != "diagnostic":
            timing_code = self.run(PY, RUN, "timing", *args, allow=(0, 2))
        opts = [*args, "--analysis-id", AID]
        analysis = self.run(PY, "benchmarks/b0_b1/analyze.py", *opts, allow=(0, 1))
        out = session / "derived" / AID
        require((out / "analysis.json").is_file(), "Kiểm tra " + str(out / "issues.json"))
        self.run(PY, "benchmarks/b0_b1/report.py", *opts)
        print("Đọc validation.csv, scenes.csv, issues.json và complexity_cpu.csv tại", out)
        require(not (analysis or profile_code or timing_code), "Có lượt bị loại hoặc lỗi. Đọc báo cáo.")
        print("Kiểm số cặp hợp lệ từng cảnh trước khi kết luận.")

    def b2(self):
        baseline = read(RAW / (self.tag + "-initial") / "raw/B0_initial/manifest.json")
        expected = device_key(baseline)
        self.new("b2")
        self.new("b15")
        for command in ("reference", "b15"):
            name = self.new(command).name
            self.run(PY, CLI, command, "--out", "results/" + name)
        self.probe("b2", expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("check", "setup", "b0", "replay", "b2"))
    parser.add_argument("--tag", default="mx230-b547-01")
    parser.add_argument("--driver", type=Path, help="JSON bằng chứng driver cho 9 EXE replay")
    args = parser.parse_args()
    require(re.fullmatch("[A-Za-z0-9_-]{1,40}", args.tag), "Tag không hợp lệ")
    require(not args.driver or (args.stage == "replay" and args.driver.is_file()),
            "Chỉ truyền --driver cho replay với đúng tệp JSON")
    check_source()
    if args.stage == "check":
        print("Đúng nhánh, revision và P3. Chưa kiểm phần cứng.")
        return
    require(os.name == "nt" and sys.maxsize > 2**32, "Cần Windows x64, MSVC và MX230")
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    task = Campaign(args.tag)
    task.record(stage=args.stage, script_sha256=sha(Path(__file__)))
    if args.stage == "setup":
        task.setup()
        return
    require(PY.is_file(), "Chạy setup trước")
    task.check_snapshots()
    if args.stage == "replay":
        task.replay(args.driver)
    elif args.stage == "b0":
        task.b0()
    else:
        task.b2()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        print("DỪNG", error, file=sys.stderr)
        sys.exit(2)
