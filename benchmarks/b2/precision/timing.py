"""Measure paired FP32/Mixed fixed-step kernels on the selected discrete GPU.

Inputs: a passing precision session and a B2 lock from the same GPU/driver.
Output: a fresh session with per-dispatch timestamps and paired summaries.
Usage: python benchmarks/run.py precision-timing --help
"""
import argparse
import os
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from b2.precision import capture
from common.session import ROOT, digest, git, inventory, session_path, write_json
from core.files import PROTOCOL, RAYS, read_json, require, write_csv

import glfw
import numpy as np
from OpenGL import GL
from OpenGL.GL import shaders


def measure(program, data, h, chunk, record):
    initial, steps, expected, counters = data
    for start in range(0, len(steps), chunk):
        part = slice(start, start + chunk)
        stamps = []
        states, actual, valid = capture.dispatch(
            program, initial[part], steps[part], h, False, True, stamps=stamps)
        row = dict(start=start, rays=len(actual), steps=int(actual[:, 0].sum()),
                   rhs=int(actual[:, 1].sum()), timestamps=stamps)
        record["dispatches"].append(row)
        require(valid, "PRECISION_TIMESTAMP")
        require(np.array_equal(actual, counters[part]) and
                np.array_equal(states, expected[part]), "PRECISION_TIMED_OUTPUT")
    record["ns"] = sum(r["timestamps"][1] - r["timestamps"][0] for r in record["dispatches"])
    record["status"] = "PASS"


def campaign(folder, pre, meta, chunk, manifest):
    rays = read_json(RAYS, strict=True)
    ends = np.cumsum([ray["checkpoints"] for ray in rays]) - 1
    raw = pre / "raw/precision"
    programs = {}
    for label, dtype in capture.VARIANTS:
        code = (raw / label / "loaded.comp").read_bytes()
        expected = capture.SHADER.read_text(encoding="utf-8")
        if dtype == np.float64:
            expected = expected.replace("\n", "\n#define MIXED 1\n", 1)
        require(code == expected.encode(), "PRECISION_SHADER_CHANGED")
        shader = shaders.compileShader(code, GL.GL_COMPUTE_SHADER)
        programs[label] = shaders.compileProgram(shader, validate=False)
        capture.layout(programs[label], dtype)

    summary = []
    pairs = []
    for level, h in meta["levels"].items():
        batches = {}
        durations = {label: [] for label in programs}
        for label, dtype in capture.VARIANTS:
            initial, steps, _ = capture.precision.jobs(rays, h, dtype)
            source = raw / label
            require(np.array_equal(initial, np.load(source / f"{level}-initial.npy")),
                    "PRECISION_INPUT_CHANGED")
            states = np.load(source / f"{level}-states.npy")[ends]
            counts = np.load(source / f"{level}-counts.npy")[ends]
            n = steps[ends]
            require(np.array_equal(counts, np.column_stack((n, 6*n, 0*n, 0*n+7))),
                    "PRECISION_BASELINE_WORK")
            # Repeat the same ordered radial/circle/inclined triple 10,000 times.
            batches[label] = (np.tile(initial[ends], (10000, 1)), np.tile(n, 10000),
                              np.tile(states, (10000, 1)), np.tile(counts, (10000, 1)))
        for pair in range(7):
            # Pair zero warms both programs and is never included in the ratios.
            order = list(programs)
            if pair and pair % 2 == 0:
                order.reverse()
            for pos, label in enumerate(order, 1):
                record = dict(level=level, h=h, pair=pair, order=pos, precision=label,
                              warmup=pair == 0, status="INCOMPLETE", dispatches=[])
                try:
                    measure(programs[label], batches[label], h, chunk, record)
                finally:
                    write_json(folder / f"{level}-{pair}-{pos}.json", record)
                if pair:
                    durations[label].append(record["ns"])
                    manifest["formal_timing_runs"] += 1
            if pair:
                ratio = durations["Mixed Precision"][-1] / durations["FP32"][-1]
                pairs.append(dict(level=level, pair=pair, first=order[0], cost_ratio=ratio))
        ratios = [p["cost_ratio"] for p in pairs if p["level"] == level]
        for label, ns in durations.items():
            summary.append(dict(level=level, precision=label, valid_pairs=len(ns),
                                median_ms=median(ns)/1e6, min_ms=min(ns)/1e6, max_ms=max(ns)/1e6,
                                median_rays_s=median(30000e9/x for x in ns),
                                cost_ratio_median=median(ratios),
                                cost_ratio_min=min(ratios), cost_ratio_max=max(ratios)))
    write_csv(folder / "pairs.csv", pairs)
    write_csv(folder / "summary.csv", summary)


def cli(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=session_path, required=True)
    parser.add_argument("--precision-session", type=session_path, required=True)
    parser.add_argument("--b2-session", type=session_path, required=True)
    parser.add_argument("--b2-lock", type=Path, required=True)
    parser.add_argument("--chunk-rays", type=int, default=3000,
                        help="Same dispatch partition in both variants (default: 3000)")
    args = parser.parse_args(argv)
    require(1 <= args.chunk_rays <= 30000, "PRECISION_CHUNK")
    pre, baseline = args.precision_session, args.b2_session
    meta = read_json(pre / "manifest.json", strict=True)
    require(isinstance(meta, dict), "PRECISION_PREFLIGHT: expected manifest object")
    errors = capture.preflight_errors(meta.get("variants"))
    require(not errors, "PRECISION_PREFLIGHT: " + "; ".join(errors))
    require(meta["experiment"] == "b2-precision-preflight-v1" and meta["status"] == "PASS"
            and meta["levels"] == capture.b2.LEVELS and meta.get("RENDERER")
            and meta["RENDERER"] == os.environ.get("BH_DGPU_RENDERER"),
            "PRECISION_PREFLIGHT: verify selected dGPU and BH_DGPU_RENDERER")
    require(inventory(pre / "raw/precision") == meta["artifacts"], "PRECISION_PREFLIGHT_FILES")
    for file in (capture.SHADER, capture.b2.SPEC_FILE, RAYS, PROTOCOL):
        require(meta["inputs"][file.relative_to(ROOT).as_posix()] == digest(file),
                "PRECISION_CONFIG_CHANGED " + file.name)
    lock = read_json(args.b2_lock, strict=True)
    bpath = baseline / "raw/B2/manifest.json"
    bmeta = read_json(bpath, strict=True)
    require(lock["capture_id"] == bmeta["capture_id"] and lock["build_id"] == bmeta["build_id"]
            and lock["index_sha256"] == digest(baseline / "index.json")
            and read_json(baseline / "index.json")["manifest_sha256"] == digest(bpath)
            and bmeta["status"] == "OK" and bmeta["gl_renderer"] == meta["RENDERER"]
            and bmeta["gl_version"] == meta["VERSION"] and lock["h"] == meta["levels"]["h"]
            and lock["control_h"] == meta["levels"]["half"], "PRECISION_B2_LOCK")
    args.session.mkdir(exist_ok=False)
    folder = args.session / "raw/precision-timing"
    folder.mkdir(parents=True)
    manifest = dict(experiment="b2-precision-timing-v1", session=args.session.name,
                    utc=datetime.now(timezone.utc).isoformat(), commit=git("rev-parse","HEAD").decode().strip(),
                    precision_session=pre.name, precision_manifest_sha256=digest(pre/"manifest.json"),
                    b2_session=baseline.name, b2_lock_sha256=digest(args.b2_lock),
                    inputs={p.relative_to(ROOT).as_posix(): digest(p) for p in
                            (Path(__file__), Path(capture.__file__), capture.SHADER)},
                    chunk_rays=args.chunk_rays, copies_per_ray=10000, formal_timing_runs=0,
                    status="INCOMPLETE")
    path = args.session / "manifest.json"
    write_json(path, manifest)
    try:
        require(glfw.init(), "PRECISION_GLFW")
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 4)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        window = glfw.create_window(32, 32, "Precision timing", None, None)
        require(bool(window), "PRECISION_GL43")
        glfw.make_context_current(window)
        for key in ("VENDOR", "RENDERER", "VERSION", "SHADING_LANGUAGE_VERSION"):
            manifest[key] = GL.glGetString(getattr(GL, "GL_" + key)).decode()
            require(manifest[key] == meta[key], "PRECISION_CONTEXT " + key)
        manifest["timestamp_bits"] = int(GL.glGetQueryiv(GL.GL_TIMESTAMP, GL.GL_QUERY_COUNTER_BITS))
        require(manifest["timestamp_bits"] > 0, "PRECISION_TIMESTAMP")
        campaign(folder, pre, meta, args.chunk_rays, manifest)
        manifest["status"] = "PASS"
        print(folder / "summary.csv")
    except Exception as error:
        manifest.update(status="BLOCKED", reason=str(error))
        raise
    finally:
        glfw.terminate()
        manifest["artifacts"] = inventory(folder)
        write_json(path, manifest)
