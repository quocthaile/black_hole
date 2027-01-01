"""Diagnostic B2 precision collector. No renderer, timing campaign or B2 lock.

Requires GLFW, PyOpenGL, NumPy/SciPy and a desktop OpenGL 4.3 driver.
Run from the checkout: python benchmarks/run.py precision-check --session benchmarks/results/p1
"""
import argparse
import ctypes
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import shutil
import time
from uuid import uuid4

import glfw
import numpy as np
from OpenGL.error import GLError
from OpenGL import GL
from OpenGL.GL import shaders
from OpenGL.raw.GL.VERSION.GL_3_3 import glGetQueryObjectui64v

from common.session import ROOT, digest, git, inventory, session_path, write_json
from core import b2, precision
from core.files import PROTOCOL, RAYS, read_json, require, write_csv
from core.reference import reference

SHADER = Path(__file__).with_name("geodesic.comp")
VARIANTS = (("FP32", np.float32), ("Mixed Precision", np.float64))


def layout(program, dtype):
    """Reflect the linked std430 ABI rather than inferring it from the host dtype."""
    size = np.dtype(dtype).itemsize
    expected_type = GL.GL_DOUBLE_VEC4 if size == 8 else GL.GL_FLOAT_VEC4
    props = (ctypes.c_uint * 3)(GL.GL_TYPE, GL.GL_OFFSET, GL.GL_TOP_LEVEL_ARRAY_STRIDE)
    values = (ctypes.c_int * 3)()
    for array in ("initial", "result"):
        for lane, member in enumerate(("q", "dq")):
            name = f"{array}[0].{member}"
            index = GL.glGetProgramResourceIndex(program, GL.GL_BUFFER_VARIABLE, name)
            require(index != GL.GL_INVALID_INDEX, "PRECISION_MEMBER " + name)
            GL.glGetProgramResourceiv(program, GL.GL_BUFFER_VARIABLE, index,
                                      3, props, 3, None, values)
            require(list(values) == [expected_type, lane * 4 * size, 8 * size],
                    "PRECISION_LAYOUT " + name)


def dispatch(program, initial, steps, h, probe, timestamp, *, stamps=None):
    """Return native output and counters; timestamp only the dispatch, never readback."""
    states = np.empty_like(initial)
    work = np.empty((len(steps), 4), np.int32)
    buffers = GL.glGenBuffers(4)
    queries = GL.glGenQueries(2) if timestamp else []
    try:
        for i, data in enumerate((initial, steps, states, work)):
            GL.glBindBuffer(GL.GL_SHADER_STORAGE_BUFFER, buffers[i])
            GL.glBufferData(GL.GL_SHADER_STORAGE_BUFFER, data.nbytes,
                            data if i < 2 else None, GL.GL_STREAM_COPY)
            GL.glBindBufferBase(GL.GL_SHADER_STORAGE_BUFFER, i, buffers[i])
        GL.glUseProgram(program)
        set_h = GL.glUniform1d if initial.dtype == np.float64 else GL.glUniform1f
        set_h(GL.glGetUniformLocation(program, "h"), h)
        GL.glUniform1i(GL.glGetUniformLocation(program, "probe"), probe)
        groups = (len(steps) + 63) // 64
        if timestamp:
            GL.glQueryCounter(queries[0], GL.GL_TIMESTAMP)
        GL.glDispatchCompute(groups, 1, 1)
        if timestamp:
            GL.glQueryCounter(queries[1], GL.GL_TIMESTAMP)
        GL.glMemoryBarrier(GL.GL_BUFFER_UPDATE_BARRIER_BIT)
        for slot, data in ((2, states), (3, work)):
            GL.glBindBuffer(GL.GL_SHADER_STORAGE_BUFFER, buffers[slot])
            GL.glGetBufferSubData(GL.GL_SHADER_STORAGE_BUFFER, 0, data.nbytes,
                                  ctypes.c_void_p(data.ctypes.data))
        valid_timestamp = False
        if timestamp:
            GL.glFlush()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if all(GL.glGetQueryObjectiv(q, GL.GL_QUERY_RESULT_AVAILABLE) for q in queries):
                    ticks = []
                    for q in queries:
                        tick = ctypes.c_uint64()
                        glGetQueryObjectui64v(q, GL.GL_QUERY_RESULT, ctypes.byref(tick))
                        ticks.append(tick.value)
                    valid_timestamp = ticks[1] > ticks[0]
                    if stamps is not None:
                        stamps.extend(ticks)
                    break
                time.sleep(.001)
        return states, work, valid_timestamp
    finally:
        GL.glDeleteBuffers(4, buffers)
        if timestamp:
            GL.glDeleteQueries(2, queries)


def exercise(folder, label, dtype, rays, points, protocol, timer_bits):
    folder.mkdir()
    source = SHADER.read_text(encoding="utf-8")
    if dtype == np.float64:
        source = source.replace("\n", "\n#define MIXED 1\n", 1)
    (folder / "loaded.comp").write_bytes(source.encode("utf-8"))
    shader = shaders.compileShader(source, GL.GL_COMPUTE_SHADER)
    program = shaders.compileProgram(shader, validate=False)
    try:
        layout(program, dtype)
        # Two distinct rows exercise q/dq offsets, array stride and sub-FP32 increments.
        pattern = np.arange(1, 17, dtype=dtype).reshape(2, 8)
        increment = 2.0 ** -30
        returned, work, _ = dispatch(program, pattern, np.zeros(2, np.int32),
                                     increment, True, False)
        require(np.array_equal(returned, pattern + dtype(increment)) and not work.any(),
                "PRECISION_ROUNDTRIP")
        # On the circular orbit dT=3. A sub-ULP step must survive all six
        # stages in Mixed, not merely a copy or an addition in the probe.
        circle = np.array([[1, 1.5, np.pi / 2, 0, 3, 0, 0, 2 / np.sqrt(3)]], dtype=dtype)
        end, counters, _ = dispatch(program, circle, np.ones(1, np.int32),
                                    increment, False, False)
        require(end[0, 0] == dtype(1 + 3 * increment)
                and counters.tolist() == [[1, 6, 0, 7]], "PRECISION_DP5_WIDTH")
        gates = {}
        for level, h in b2.LEVELS.items():
            initial, steps, labels = precision.jobs(rays, h, dtype)
            states, counts, _ = dispatch(program, initial, steps, h, False, False)
            np.save(folder / f"{level}-initial.npy", initial)
            np.save(folder / f"{level}-states.npy", states)
            np.save(folder / f"{level}-counts.npy", counts)
            summary, details = precision.score(label, labels, states, counts, steps,
                                                points, protocol["limits"])
            write_csv(folder / f"{level}-summary.csv", summary)
            write_csv(folder / f"{level}-errors.csv", details)
            gates[level] = all(row["passed"] for row in summary)
        # Independent smoke dispatch, not a sample for the timing campaign.
        initial, steps, _ = precision.jobs(rays, b2.LEVELS["h"], dtype)
        ends = np.cumsum([ray["checkpoints"] for ray in rays]) - 1
        timer_status = "BLOCKED: zero counter bits"
        if timer_bits:
            try:
                timed, work, ok = dispatch(program, initial[ends], steps[ends],
                                           b2.LEVELS["h"], False, True)
            except GLError as error:
                timer_status = "BLOCKED: " + str(error)
            else:
                require(np.array_equal(timed, np.load(folder / "h-states.npy")[ends])
                        and np.array_equal(work, np.load(folder / "h-counts.npy")[ends]),
                        "PRECISION_REPEAT")
                timer_status = "PASS" if ok else "BLOCKED: unavailable or non-increasing timestamps"
        return dict(status="PASS", numerical_gates=gates, timestamp=timer_status,
                    state_dtype=np.dtype(dtype).name, state_stride=8 * np.dtype(dtype).itemsize,
                    trig_dtype="float32", work_group=[64, 1, 1], checkpoints=len(steps),
                    options=["MIXED=1"] if dtype == np.float64 else [])
    finally:
        GL.glDeleteProgram(program)


def preflight_errors(variants):
    """Check every expected cell, including cells absent after a failed exercise."""
    errors = []
    for label, _ in VARIANTS:
        result = variants.get(label) if isinstance(variants, dict) else None
        if not isinstance(result, dict):
            result = {}
        for field in ("status", "timestamp"):
            if result.get(field) != "PASS":
                errors.append(f"{label}/{field}: {result.get(field)!r}")
        gates = result.get("numerical_gates")
        for level in b2.LEVELS:
            if not isinstance(gates, dict):
                errors.append(f"{label}/{level}: missing or invalid numerical_gates object")
            elif level not in gates:
                errors.append(f"{label}/{level}: missing gate")
            elif gates[level] is not True:
                errors.append(f"{label}/{level}: expected true, got {gates[level]!r}")
    return errors


def cli(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=session_path)
    session = parser.parse_args(argv).session
    session.mkdir(parents=True, exist_ok=False)
    folder = session / "raw" / "precision"
    folder.mkdir(parents=True)
    files = [SHADER, Path(__file__), Path(precision.__file__), RAYS, PROTOCOL, b2.SPEC_FILE,
             ROOT / "benchmarks/run.py"]
    files.extend(Path(precision.__file__).parent / name for name in
                 ("reference.py", "compare.py", "files.py", "b2.py"))
    manifest = dict(experiment="b2-precision-preflight-v1", session=session.name,
                    capture_id=uuid4().hex, utc=datetime.now(timezone.utc).isoformat(),
                    commit=git("rev-parse", "HEAD").decode().strip(),
                    dirty_paths=git("status", "--short", "--untracked-files=all").decode().splitlines(),
                    packages={k: version(k) for k in ("PyOpenGL", "glfw", "numpy", "scipy")},
                    inputs={p.relative_to(ROOT).as_posix(): digest(p) for p in files},
                    levels=b2.LEVELS, formal_timing_runs=0, variants={}, status="INCOMPLETE")
    path = session / "manifest.json"
    write_json(path, manifest)
    try:
        for source in files:
            dest = session / "source" / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            require(digest(dest) == manifest["inputs"][source.relative_to(ROOT).as_posix()],
                    "PRECISION_SOURCE_CHANGED")
        rays = read_json(RAYS, strict=True)
        protocol = read_json(PROTOCOL, strict=True)
        control, points = reference(rays, protocol)
        write_csv(folder / "reference.csv", control)
        require(all(row["passed"] for row in control), "PRECISION_REFERENCE")
        require(glfw.init(), "PRECISION_GLFW")
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 4)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        window = glfw.create_window(32, 32, "Precision preflight", None, None)
        require(bool(window), "PRECISION_GL43")
        glfw.make_context_current(window)
        for key in ("VENDOR", "RENDERER", "VERSION", "SHADING_LANGUAGE_VERSION"):
            manifest[key] = GL.glGetString(getattr(GL, "GL_" + key)).decode()
        try:
            bits = int(GL.glGetQueryiv(GL.GL_TIMESTAMP, GL.GL_QUERY_COUNTER_BITS))
        except GLError as error:
            bits = 0
            manifest["timestamp_error"] = str(error)
        manifest["timestamp_bits"] = bits
        for label, dtype in VARIANTS:
            try:
                result = exercise(folder / label, label, dtype, rays, points, protocol, bits)
            except Exception as error:
                result = dict(status="BLOCKED", reason=str(error))
            manifest["variants"][label] = result
            print(label, result)
        if all(v["status"] == "PASS" for v in manifest["variants"].values()):
            for level, h in b2.LEVELS.items():
                _, _, labels = precision.jobs(rays, h, np.float64)
                fp32, mixed = (np.load(folder / name / f"{level}-states.npy")
                               for name, _ in VARIANTS)
                write_csv(folder / f"{level}-paired.csv", precision.paired(labels, fp32, mixed))
        errors = preflight_errors(manifest["variants"])
        manifest["status"] = "BLOCKED" if errors else "PASS"
        if errors:
            manifest["reason"] = "; ".join(errors)
            print("PRECISION_PREFLIGHT", manifest["reason"])
        return 0 if manifest["status"] == "PASS" else 2
    except Exception as error:
        manifest.update(status="BLOCKED", reason=str(error))
        print("PRECISION_PREFLIGHT", error)
        return 2
    finally:
        glfw.terminate()
        manifest["artifacts"] = inventory(folder)
        write_json(path, manifest)
