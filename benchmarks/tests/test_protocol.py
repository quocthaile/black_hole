"""Temporary fixtures only. Run python -m unittest discover -s benchmarks/tests -v.
No archive rows or renderer measurements are used to synthesize passing data.
Set B1_GL_TESTS=1 after a Release build for a real C++ replay round trip.
"""
import copy
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from b0_b1 import analyze
from common import evidence
from b0_b1 import generate
from b0 import generate as initial_generate
from b0_b1 import replay
from b0_b1 import report as b1_report
from b0_b1 import validation
from common.session import (B1, P, EVALUATION, ROOT, SCENES, SOURCES, STAGES, SUITES, digest, grid,
                    inventory, read_csv, read_json, timing, write_csv, write_json)
from core.files import local


def replay_index(scene):
    data = list(replay.records(scene))
    raw = struct.pack("<4sI", b"B1V1", len(data)) + b"".join(row[1] for row in data)
    return raw, replay.decode(raw, scene)


class Sources(unittest.TestCase):
    def test_euler_snapshot_and_layout(self):
        from core import euler_protocol
        files, meta = initial_generate.products("euler")
        original = (SOURCES["B0"]/"geodesic.comp").read_text(encoding="utf-8")
        shader = files["geodesic.comp"].decode()
        self.assertTrue(shader.startswith(original.partition("void main() {")[0]))
        self.assertEqual(shader.count("rk4Step(ray, D_LAMBDA);"), 1)
        self.assertLess(shader.index("recordEuler(id, 0"), shader.index("rk4Step(ray, D_LAMBDA);"))
        self.assertGreater(shader.index("recordEuler(id, i,"), shader.index("rk4Step(ray, D_LAMBDA);"))
        self.assertIn(",".join(euler_protocol.HEADER).encode(), files["euler.cpp"])
        self.assertIn("benchmarks/targets.cmake", meta["inputs"])
        self.assertIn("benchmarks/b0/initial/probe.hpp", meta["inputs"])
        self.assertEqual(len(meta["snapshots"]), 11)
        for anchor in ("void main() {", "rk4Step(ray, D_LAMBDA);", "geodesicRHS(ray, k1a, k1b);"):
            with self.assertRaises(ValueError):
                initial_generate.euler_shader(original.replace(anchor, ""), [], euler_protocol.SPEC)

    def test_initial_layout_and_anchors(self):
        from core.initial_protocol import HEADER
        files, meta = initial_generate.products()
        self.assertEqual((EVALUATION/"examples/initial.template.csv").read_text().strip().split(","), HEADER)
        self.assertIn(",".join(HEADER).encode(), files["initial.cpp"])
        self.assertEqual(meta["generated"]["geodesic.comp"], evidence.hash_bytes(files["geodesic.comp"]))
        text = (SOURCES["B0"]/"geodesic.comp").read_text(encoding="utf-8")
        source = files["geodesic.comp"].decode()
        self.assertLess(source.index("recordInitial(pix.y"), source.index("rk4Step(ray, D_LAMBDA);"))
        for anchor in ("Ray initRay(vec3 pos, vec3 dir) {", "ray.E = f * dt_dL;",
                       "Ray ray = initRay(cam.camPos, dir);"):
            for bad in ("", anchor+anchor):
                with self.assertRaises(ValueError):
                    initial_generate.shader(text.replace(anchor, bad), read_json(initial_generate.RAYS))

    def test_integrity_and_reversible_edits(self):
        snapshots = generate.verify()
        self.assertEqual(len(snapshots), 11)
        for variant, folder in SOURCES.items():
            code, diff, meta = generate.products(variant, snapshots)
            self.assertEqual(code.count("engine.generateGrid(objects);"), 1)
            self.assertIn("glfwPollEvents();", code)
            self.assertEqual("#ifndef B1_NEGATIVE_X" in diff, variant == "B1")
            self.assertNotIn("glFinish(", code)
            self.assertEqual(evidence.hash_bytes(code.encode()), meta["generated_sha256"])

    def test_anchors(self):
        original = (SOURCES["B1"]/"black_hole.cpp").read_text(encoding="utf-8")
        anchor = "engine.generateGrid(objects);"
        for replacement in ("", anchor+anchor):
            with self.assertRaises(ValueError):
                generate.transform(original.replace(anchor, replacement), "B1")

    def test_shader_stage(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            expected = generate.shaders(SOURCES["B0"])
            for stage in STAGES:
                (path/stage).write_bytes(expected[stage])
            evidence.check_loaded(path, expected)
            (path/"grid.frag").write_bytes(expected["grid.vert"])
            with self.assertRaisesRegex(ValueError, "SHADER_MISMATCH"):
                evidence.check_loaded(path, expected)

    def test_driver_settings_require_evidence(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            config = folder/"fixture.json"
            write_json(config, {"global": "application", "fps_limit": True, "vrr": "off"})
            with self.assertRaisesRegex(ValueError, "Driver settings"):
                evidence.driver_evidence(config, ["B0_validation"], folder)
            self.assertIsNone(evidence.driver_evidence(None, [], folder))

    def test_no_control_can_enter_main(self):
        rows, m = fixture(5)
        for field, value in (("role", "profile"), ("role", "negative"), ("trace", 1),
                             ("mode", "validation"), ("target", "B1_negative_x"),
                             ("gpu_queries", "on"), ("gpu_scope", evidence.GPU_SCOPE)):
            changed = copy.deepcopy(m)
            changed["runs"][0][field] = value
            with self.assertRaises(ValueError):
                timing.analyze(rows, changed, P, True)

    def test_protocol(self):
        self.assertEqual([P[k] for k in ("version", "frames", "warmup", "min_pairs")],
                         ["R0-sketch-1", 360, 60, 5])
        self.assertEqual(B1["schema_version"], "b1-v1")
        self.assertEqual(timing.COLUMNS, (EVALUATION/"examples/frames.template.csv").read_text().strip().split(","))
        self.assertEqual((EVALUATION/"examples/diagnostic.template.csv").read_bytes(),
                         (EVALUATION/"examples/original.template.csv").read_bytes())
        self.assertEqual(read_json(EVALUATION/"examples/experiment.template.json")["protocol"], P["version"])
        with self.assertRaises(ValueError):
            local("../invalid")
        with self.assertRaises(ValueError):
            validation.write_template(ROOT/"build", "frames", [{"frame": 1}])

    def test_plan(self):
        jobs = evidence.schedule(True)
        self.assertEqual(len({j["run_id"] for j in jobs}), len(jobs))
        self.assertEqual(len({j["target"] for j in jobs}), 9)
        for role, n in [("main", 60), ("overhead", 40), ("profile", 20)]:
            self.assertEqual(sum(j["role"] == role for j in jobs), n)
        pair = [j for j in jobs if j["pair_id"] == "static-2"]
        self.assertEqual([j["variant"] for j in evidence.replacement(pair)], ["B1", "B0"])
        for job in jobs:
            expected = "gl_command_v1" if job["mode"] == "profile" else None
            self.assertEqual(job.get("gpu_scope"), expected)

    def test_replay_branch_is_not_relaxed_on_b2(self):
        with patch.object(evidence, "git", return_value=b"research/blackhole-b2-dp5\n"), \
                self.assertRaisesRegex(ValueError, "Unexpected branch"):
            evidence.fingerprint(None, [])
        with TemporaryDirectory() as tmp, patch.object(evidence, "check_identity"):
            session = Path(tmp)
            plan = dict(session_id=session.name, schema_version="b1-v1", schedule=[],
                        branch="research/blackhole-b2-dp5")
            write_json(session/"plan.json", plan)
            write_json(session/"index.json", dict(plan_sha256=digest(session/"plan.json")))
            with self.assertRaisesRegex(ValueError, "PLAN_MISMATCH"):
                evidence.load_plan(session)

    def test_primary_and_frame_only_stay_separate(self):
        _, index = replay_index("mass10")
        job = evidence.job("mass10", "B1", "overhead", instrument="frame_only")
        samples = []
        for state in index:
            i = str(state["frame"])
            samples.append(dict(frame=i, record_id=i, state_sha256=state["state_sha256"],
                                event_flags="0", frame_ns="110", grid_ns="", rebuilt=""))
        evidence.validate_samples(samples, job, index)
        samples[59]["rebuilt"] = "0"
        with self.assertRaisesRegex(ValueError, "FRAME_ONLY"):
            evidence.validate_samples(samples, job, index)
        self.assertTrue(analyze.sensitive(
            [{"variant": var, "delta_frame_ms": .05} for var in SOURCES for _ in range(2)],
            [{"frame_valid": True, "delta_frame_ms": -.05} for _ in range(5)]))


class Replay(unittest.TestCase):
    def test_ordered_changes(self):
        self.assertEqual(list(SCENES), ["static", "camera", "mass10", "mass50", "mass100"])
        for scene, expected in zip(SCENES, [0, 0, 30, 150, 300]):
            _, index = replay_index(scene)
            self.assertEqual(sum(r["changed"] for r in index[60:]), expected)
            self.assertEqual(index[60]["changed"], expected > 0)
        for suite, names in SUITES.items():
            _, index = replay_index(suite)
            self.assertEqual([r["case_id"] for r in index], names)
            self.assertEqual([r["frame"] for r in index if r["changed"] or r["frame"] == 0],
                             [0, 8, 10, 11, 12, 13, 14, 15, 17] if suite == "diagnostic" else [0, 2])
        rows = list(replay.records("diagnostic"))
        self.assertEqual(rows[0][1][4:], rows[17][1][4:])
        self.assertEqual(rows[8][1][4:], rows[9][1][4:])
        self.assertNotEqual(rows[8][1][4:], list(replay.records("original"))[2][1][4:])

    def corrupt(self, raw):
        yield raw[:-1]
        yield raw+b"x"
        for offset, data in [(0, b"xxxx"), (4, b"\0"), (8, b"\1"), (12, struct.pack("<f", float("nan"))),
                             (36, b"\2"), (40, b"\x11"), (44, struct.pack("<f", float("inf")))]:
            yield raw[:offset]+data+raw[offset+len(data):]

    def test_reject_damage(self):
        raw, _ = replay_index("original")
        for bad in self.corrupt(raw):
            with self.assertRaises(ValueError):
                replay.decode(bad, "original")

    @unittest.skipUnless(os.getenv("B1_GL_TESTS") == "1", "opt-in MSVC Release + visible OpenGL desktop")
    def test_cpp_roundtrip(self):
        build = ROOT/os.getenv("B1_TEST_BUILD", "build/msvc-vs2026")
        exe = build/"bin/Release/B1_validation/B1_validation.exe"
        raw, index = replay_index("original")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for i, data in enumerate([raw, *self.corrupt(raw)]):
                path = folder/"original.bin"
                path.write_bytes(data)
                out = folder/str(i)
                proc = subprocess.run([exe, "--input", path, "--out", out, "--run-id", "fixture",
                                       "--scene", "original"], cwd=exe.parent, capture_output=True)
                if i:
                    self.assertNotEqual(proc.returncode, 0)
                else:
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    for state in index:
                        self.assertEqual(digest(out/"original"/str(state["frame"])/"state.bin"),
                                         state["state_sha256"])
                    self.assertIn("lookup_startup=1", (out/"startup.txt").read_text())
                    rows = read_csv(out/"samples.csv")
                    self.assertEqual([r["rebuilt"] for r in rows], ["1", "0", "1"])


def fixture(pairs=5):
    """Label all synthetic metadata and keep outputs under temporary paths."""
    _, states = replay_index("static")
    binaries = {v+"_"+mode: dict(exe_sha256="d"*64) for v in SOURCES for mode in ("timing", "validation")}
    plan = dict(machine=dict(windows_build="fixture", cpu="fixture", driver="fixture"), preset="fixture",
                session_id="test_fixture", snapshot_sha=B1["snapshot_sha"], checkout_sha="c"*40,
                binaries=binaries, sources={v: dict(generated_sha256="a"*64) for v in SOURCES},
                inputs={"static.bin": dict(sha256="b"*64)})
    gate = dict(context=dict(gl_renderer="fixture", gl_status="OK", vsync_status="VERIFIED",
                             shader_sha256="e"*64), configs={"B0": "fixtureA", "B1": "fixtureB"},
                plan_sha256="1"*64, validation_id="2"*64, frame_valid=True, timing_allowed=True)
    m = analyze.experiment(plan, gate, "static", states)
    m["frames"] = "frames.csv"
    rows = []
    for job in evidence.schedule(False):
        if job["role"] != "main" or job["scene"] != "static" or job["round"] > pairs:
            continue
        a = job["variant"] == "B0"
        samples = [dict(frame=str(i), frame_ns=(max(i-59, 1)*1_000_000 + 1),
                        grid_ns=100 if a else 200, rebuilt=str(int(a or not i))) for i in range(360)]
        rows.extend(analyze.convert_run(m, job, samples, {"floor_ns": 10}))
    return [{k: str(v) for k, v in r.items()} for r in rows], m


class Timing(unittest.TestCase):
    def test_replacement_and_figures(self):
        rows, m = fixture()
        for meta in m["runs"][-2:]:
            meta["replaces_pair_id"] = meta["pair_id"]
            meta["pair_id"] += "-retry"
        for row in rows[-720:]:
            row["pair_id"] += "-retry"
        t = timing.analyze(rows, m, P, True)
        self.assertEqual(t["comparisons"][0]["pairs"], 5)
        # Use the same CSV reader as report.py. This also checks the common
        # header when a replacement follows the regular pairs.
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for table in ("runs", "pairs"):
                write_csv(path/table, t[table])
            for grid_plot in (False, True):
                chart = b1_report.svg(read_csv(path/"runs"), read_csv(path/"pairs"), grid_plot)
                self.assertIn("n=5", chart)
                self.assertIn("<circle", chart)

    def test_p99_and_slowdown(self):
        rows, m = fixture()
        self.assertEqual(rows[0]["frame_ms"], "1.000001")
        t = timing.analyze(rows, m, P, True)
        self.assertEqual(t["runs"][0]["p99_ms"], 297.000001)
        self.assertAlmostEqual(t["runs"][0]["fps"], 1000/150.500001)
        self.assertEqual(t["comparisons"][0]["median"], .5)
        self.assertTrue(all(row["gpu_ms"] is None for row in t["runs"]))

    def test_order_and_invalid_data(self):
        rows, m = fixture()
        for invalid in (rows[1:], rows[:2]+rows[1:], rows[360:], rows[360:720]+rows[:360]+rows[720:],
                        [rows[1], rows[0]]+rows[2:]):
            with self.assertRaises(ValueError):
                timing.analyze(invalid, m, P, True)
        for key, value in (("trace", "1"), ("input_sha256", "X"), ("shader_sha256", "Y"),
                           ("frame_ms", "-1"), ("cpu_grid_ns", "1000002"), ("grid_rebuilt", "0"),
                           ("gpu_ms", "0"), ("cpu_grid_ns", "-1")):
            bad = [dict(rows[0], **{key:value})] + rows[1:]
            with self.assertRaises(ValueError):
                timing.analyze(bad, m, P, True)
        for key, value in (("role", "overhead"), ("direction", "BA"), ("order", 1),
                           ("session_id", "wrong"), ("instrumentation", "frame_only")):
            other = copy.deepcopy(m)
            other["runs"][0][key] = value
            with self.assertRaises(ValueError):
                timing.analyze(rows, other, P, True)
        del m["runs"][0]["floor_ns"]
        with self.assertRaises((ValueError, KeyError)):
            timing.analyze(rows, m, P, True)

    def test_independent_scopes(self):
        rows, m = fixture(6)
        m["runs"][0]["floor_ns"] = 100
        t = timing.analyze(rows, m, P, True)
        self.assertEqual([c["pairs"] for c in t["comparisons"]], [5, 6])
        self.assertIsNone(t["pairs"][0]["S_grid"])
        m.update(gl_status="UBO_UNDERSIZED", frame_valid=False)
        t = timing.analyze(rows, m, P, True)
        self.assertEqual([c["median"] for c in t["comparisons"]], [.5, None])
        self.assertIsNotNone(t["runs"][0]["fps"])
        m.update(vsync_status="VSYNC_UNVERIFIED", vsync=None, grid_valid=False)
        t = timing.analyze(rows, m, P, True)
        self.assertFalse(t["ratios"])
        self.assertTrue(all(r["S_grid"] is None and r["S_frame"] is None for r in t["pairs"]))

    def test_frame_only_invalid(self):
        rows, m = fixture()
        m["runs"][0].update(frame_valid=False, reasons=["TEST_FRAME"])
        t = timing.analyze(rows, m, P, True)
        self.assertEqual([c["median"] for c in t["comparisons"]], [.5, None])
        self.assertFalse(timing.analyze(rows, m, P, False)["ratios"])

    def test_insufficient(self):
        rows, m = fixture(4)
        t = timing.analyze(rows, m, P, True)
        self.assertFalse(t["ratios"])
        self.assertIn("INSUFFICIENT_PAIRS", str(t["issues"]))
        self.assertTrue(all(r["median"] is None for r in t["metrics"]))

    def test_clock(self):
        self.assertEqual(timing.clock_floor([0, 1, 2], [0, 4, 0])["floor_ns"], 4)
        self.assertIsNone(timing.clock_floor([0], [1])["floor_ns"])
        with self.assertRaises(ValueError):
            timing.clock_floor([1], [-1])
        rows, m = fixture()
        rows[60]["cpu_grid_ns"] = "0"
        self.assertEqual(timing.analyze(rows, m, P, True)["runs"][0]["grid_zero_fraction"], 1/300)

    def test_missing_gpu(self):
        job = evidence.job("static", "B1", "profile", gpu="on")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"startup.txt").write_text("target=B1_profile\ngpu=on\ngpu_scope=gl_command_v1\ncounter_bits=64\n")
            rows = [dict(frame=i, stage=stage, start_ns="", stop_ns="", elapsed_ns="",
                         available=0, read_frame="", reason="GPU_PENDING")
                    for i in range(360) for stage in ("grid", "compute", "quad")]
            write_csv(path/"queries.csv", rows)
            gpu = evidence.gpu_rows(path, job, replay_index("static")[1])
            self.assertEqual(gpu[-1]["status"], "MISSING")
            rows[1]["elapsed_ns"] = 0
            write_csv(path/"queries.csv", rows)
            with self.assertRaises(ValueError):
                evidence.gpu_rows(path, job, replay_index("static")[1])


def validation_fixture(path, suite, variant):
    """Build a minimal deterministic readback fixture, independent of Mesa."""
    path.mkdir(parents=True)
    write_json(path/"startup.json", dict(stride=12, lookup_startup=int(variant == "B1")))
    rows = []
    b1 = variant == "B1"
    for i, (name, raw) in enumerate(replay.records(suite)):
        folder = path/suite/str(i)
        folder.mkdir(parents=True)
        (folder/"state.bin").write_bytes(raw)
        for file, (count, width) in validation.FILES.items():
            if file == "grid.rgba" and suite == "original":
                continue
            if file in ("compute.rgba", "final.rgba") and suite == "diagnostic" and i not in (0, 2, 11):
                continue
            data = bytes(count*width)
            if file == "indices.bin":
                data = validation.topology()
            if file == "vertices.bin" and name in ("x_only", "repeat_x"):
                data = struct.pack("<f", 1.0)+data[4:]
            (folder/file).write_bytes(data)
        rebuild = int(not b1 or name in grid.UPLOAD)
        ebo = int(not b1 or not i)
        rows.append(dict(variant=variant, scene=suite, suite=suite, frame=i, record_id=i, case_id=name,
                         artifact_index=f"{suite}/{i}", state_sha256=digest(folder/"state.bin"),
                         rebuilt=rebuild, rebuild=rebuild, init_calls=int(b1 and not i),
                         changed_calls=int(b1 and i > 0), early_return=1-rebuild, vbo_calls=rebuild,
                         ebo_calls=ebo, vbo_bytes=8112*rebuild, ebo_bytes=10000*ebo, uniform_updates=1,
                         lookup_delta=int(not b1), lookup_cumulative=1 if b1 else i+1))
    write_csv(path/"validation.csv", rows)


class Adapter(unittest.TestCase):
    def test_wrong_order_with_identical_geometry(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"B1"
            validation_fixture(folder, "diagnostic", "B1")
            rows = read_csv(folder/"validation.csv")
            rows[8], rows[9] = rows[9], rows[8]
            write_csv(folder/"validation.csv", rows)
            with self.assertRaisesRegex(ValueError, "FRAME_ORDER"):
                validation.ordered(folder, "diagnostic")

    def test_alpha_and_signed_zero(self):
        self.assertEqual(validation.differences(b"\1\2\3\0", b"\1\2\3\1", 4)["count"], 1)
        self.assertEqual(validation.differences(struct.pack("<f", -0.), struct.pack("<f", 0.), 4)["count"], 1)

    def test_real_cli(self):
        frames, m = fixture()
        m.update(gl_status="UBO_UNDERSIZED", frame_valid=False)
        template = read_json(EVALUATION/"examples/collector.template.json")
        self.assertEqual(set(m) | {"diagnostic", "original"}, set(template) | {"frames"})
        cases = {}
        with TemporaryDirectory() as tmp, TemporaryDirectory(dir=EVALUATION/"inputs", prefix="fixture_") as inputs:
            (EVALUATION/"results/fixtures").mkdir(exist_ok=True)
            with TemporaryDirectory(dir=EVALUATION/"results/fixtures", prefix="fixture_") as output:
                report_relative = Path("fixtures")/Path(output).name/"static"
                relative = Path(Path(inputs).name)/"static"
                root = Path(tmp)
                configs = {v: m[v]["config"] for v in SOURCES}
                for suite in SUITES:
                    folders = [root/suite/v for v in SOURCES]
                    for folder in folders:
                        validation_fixture(folder, suite, folder.name)
                    rows, _ = validation.compare(suite, folders, configs, m["shader_sha256"])
                    self.assertTrue(all(r["status"] == "MATCH" for r in rows))
                    self.assertEqual(sum(r["tex_different_pixels"] != "" for r in rows), 3)
                    cases[suite] = rows
                    file = folders[0]/suite/"1"/"final.rgba"
                    if suite == "diagnostic":
                        file = folders[0]/suite/"11"/"compute.rgba"
                    file.unlink()
                    with self.assertRaisesRegex(ValueError, "MISSING"):
                        validation.compare(suite, folders, configs, m["shader_sha256"])
                data, status = analyze.invoke(relative, m, cases, frames, root, report_relative, test_only=True)
                self.assertEqual(status, 0)
                self.assertTrue(data["grid"]["passed"])
                self.assertEqual(data["timing"]["comparisons"][0]["median"], .5)
                self.assertIsNone(data["timing"]["comparisons"][1]["median"])
                html = (EVALUATION/"results"/report_relative/"dashboard.html").read_text(encoding="utf-8")
                self.assertIn("UBO_UNDERSIZED", html)
                self.assertIn("INSUFFICIENT_PAIRS", html)
                self.assertEqual(read_csv(EVALUATION/"inputs"/relative/"frames.csv")[0]["gpu_ms"], "")

    def test_tampering(self):
        with TemporaryDirectory() as tmp:
            session = Path(tmp)
            item = evidence.job("original", "B1", "validation")
            folder = evidence.directory(session, item)
            folder.mkdir(parents=True)
            file = folder/"sample.bin"
            file.write_bytes(b"old")
            before = inventory(folder)
            file.write_bytes(b"new")
            self.assertNotEqual(inventory(folder), before)
            manifest = folder/"manifest.json"
            write_json(manifest, dict(artifacts=before, exit_code=0, status="OK"))
            index = {"manifests": {item["run_id"]: digest(manifest)}}
            with patch.object(evidence, "metadata", return_value={}):
                with self.assertRaisesRegex(ValueError, "ARTIFACT_HASH"):
                    evidence.verify_manifest(session, {}, item, index)
            with self.assertRaisesRegex(ValueError, "MANIFEST_HASH"):
                evidence.verify_manifest(session, {}, item, {"manifests": {item["run_id"]: "0"*64}})


if __name__ == "__main__":
    unittest.main()
