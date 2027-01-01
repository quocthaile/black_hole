"""B2 offline contract tests and opt-in tests of the actual OpenGL program."""
from itertools import groupby
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core import b2, provenance
from core.files import PROTOCOL, ROOT, RAYS, digest, read_csv, read_json, write_csv, write_json
from core.initial_protocol import seal
from core.reference import reference
from core.targets import B2_TARGET


RAYS_DATA = read_json(RAYS)
P = read_json(PROTOCOL)


class B2Protocol(unittest.TestCase):
    def test_cases_and_configuration(self):
        cases = b2.inputs(RAYS_DATA).decode().splitlines()
        self.assertEqual(len(cases), 16)
        for i, h in enumerate([1 / 32, 1 / 64]):
            self.assertEqual(
                [r.split()[0] for r in cases[i * 8 : i * 8 + 3]], ["radial", "circle", "inclined"]
            )
            self.assertTrue(all(float(r.split()[1]) == h for r in cases[i * 8 : i * 8 + 8]))
        for flag in b2.FLAGS:
            with (
                patch.dict(b2.SPEC, {flag: True}),
                self.assertRaisesRegex(ValueError, "B2_FLAGS"),
            ):
                b2.inputs(RAYS_DATA)

    def test_event_answers(self):
        capture, escape, hit, miss, disk = [
            b2.event_reference(ray, P) for ray in b2.SPEC["events"]
        ]
        self.assertEqual(capture, ("capture", -1, 3.9375))
        self.assertEqual(escape, ("escape", -1, 1.))
        self.assertEqual(hit[:2], ("object", 1))
        self.assertAlmostEqual(hit[2], .505)
        self.assertEqual(miss, ("miss", -1, None))
        self.assertEqual(disk[:2], ("disk", -1))
        self.assertTrue(.1 < disk[2] < .11)

    def test_damage_and_freeze(self):
        # A short, synthetic step stream exercises the reader only.
        ray = dict(case="fixture", end=.0625, spheres=[[5, 0, 0, 1]])
        rows = []
        for i in range(3):
            row = dict.fromkeys(b2.HEADER, "0")
            row.update(
                case="fixture",
                h=1 / 32,
                target=ray["end"],
                r=5,
                theta=1.5,
                dT=1.25,
                accepted=i,
                rhs=6 * i,
                sphere_tests=i + 1,
                event="object",
                alpha=1,
                reason="end" if i == 2 else "running",
            )
            row["lambda"] = i / 32
            rows.append(row)
        with (
            TemporaryDirectory() as d,
            patch.object(b2, "cases", return_value=[ray]),
            patch.object(b2, "LEVELS", {"h": 1 / 32}),
        ):
            path = Path(d) / "steps.csv"
            write_csv(path, rows)
            b2.read_steps(path, [])
            for key, value in [
                ("accepted", 2), ("rejected", 1), ("rhs", 7), ("lambda", .1),
                ("h", 1 / 64), ("r", "nan"), ("event_lambda", .01), ("red", .2),
                ("reason", "end"), ("reason", "budget"), ("object", 1), ("sphere_tests", 0),
            ]:
                with self.subTest(key=key), self.assertRaises(ValueError):
                    write_csv(path, [rows[0], dict(rows[1], **{key: value}), rows[2]])
                    b2.read_steps(path, [])
            for bad in (rows[1:], rows[:-1], rows[::-1], rows + rows):
                with self.assertRaises(ValueError):
                    write_csv(path, bad)
                    b2.read_steps(path, [])

    def test_reject_changed_raw_and_fixture(self):
        provenance.collector()
        from b2 import capture as b2_capture
        with TemporaryDirectory() as d:
            session = Path(d).resolve() / "sample"
            folder = session / "raw/B2"
            folder.mkdir(parents=True)
            path = folder / "manifest.json"
            write_json(path, {"source": "fixture"})
            write_json(session / "index.json", dict(manifest_sha256=digest(path)))
            with self.assertRaisesRegex(ValueError, "B2_SOURCE"):
                b2_capture.verify(session)
            write_json(path, {"source": "gpu"})
            with self.assertRaisesRegex(ValueError, "MANIFEST_HASH"):
                b2_capture.verify(session)

    def test_reject_replaced_copy(self):
        provenance.collector()
        from b2 import capture as b2_capture
        with TemporaryDirectory(dir=ROOT / "inputs") as d:
            base = Path(d).resolve()
            session = provenance.RAW / base.name
            path = session / "raw/B2/manifest.json"
            config = base / "test/b2/experiment.json"
            config.parent.mkdir(parents=True)
            meta = dict(session_id=session.name, artifacts={"steps.csv": dict(sha256="b" * 64)})
            exp = dict(
                raw=meta,
                raw_manifest=path.relative_to(provenance.REPO).as_posix(),
                manifest_sha256="a" * 64,
                analysis_id="test",
                adapter_sha256=digest(b2_capture.ADAPTER),
            )
            write_json(config, dict(exp, experiment_sha256=seal(exp)))
            config.with_name("steps.csv").write_text("changed")
            with (
                patch.object(b2_capture, "verify", return_value=(meta, path)),
                patch.object(
                    provenance,
                    "digest",
                    side_effect=lambda p: "a" * 64 if p == path else digest(p),
                ),
                self.assertRaisesRegex(ValueError, "B2_STEPS_HASH"),
            ):
                provenance.b2_trace(config, RAYS_DATA, lambda p: p, {}, None)


@unittest.skipUnless(os.getenv("B2_GL_TESTS") == "1", "opt-in Release + OpenGL 4.3")
class B2OpenGL(unittest.TestCase):
    def setUp(self):
        build = ROOT.parents[1] / os.getenv("B2_TEST_BUILD", "build/msvc-vs2026")
        self.exe = build / "bin/Release" / B2_TARGET / (B2_TARGET + ".exe")
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def launch(self, *args, success=True):
        result = subprocess.run(
            [self.exe, *args], cwd=self.exe.parent, capture_output=True, timeout=60
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_live_trace_and_lock(self):
        (self.folder / "cases.txt").write_bytes(b2.inputs(RAYS_DATA))
        self.launch("--trace", self.folder, "test")
        traces = b2.read_steps(self.folder / "steps.csv", RAYS_DATA)
        _, points = reference(RAYS_DATA, P)
        data = dict(manifest=dict(capture_id="test", index_sha256="test",
                                  experiment=dict(raw=dict(build_id="test"))))
        self.assertTrue(b2.evaluate(traces, RAYS_DATA, points, P, data, self.folder))
        for level in b2.LEVELS:
            self.assertEqual(len(read_csv(self.folder / f"checkpoints_{level}.csv")), 83)
        self.assertEqual(len(read_csv(self.folder / "errors.csv")), 166)
        self.assertEqual(len(read_csv(self.folder / "events.csv")), 10)
        self.assertEqual(read_json(self.folder / "b2_lock.json")["h"], 1 / 32)
        # Wrong ID is a measured failure. The other event data must survive.
        traces["h", "sphere_hit"][-1]["object"] = "0"
        failed = self.folder / "fail"
        failed.mkdir()
        self.assertFalse(b2.evaluate(traces, RAYS_DATA, points, P, data, failed))
        self.assertFalse((failed / "b2_lock.json").exists())
        self.assertIsNone(data["b2"]["events"][2]["lambda_error"])

    def test_origin_last_slot_tie_and_singularities(self):
        body = ("inside 0.03125 0.125 5 0 0 1 0 0 0 0 1 5 0 0 0.01\n"
                "last 0.03125 0.125 5 0 0 1 0 0 0 0 16" + " 8 0 0 0.1" * 15 + " 5.05 0 0 0.01\n"
                "tie 0.03125 0.125 5 0 0 1 0 0 0 0 2 5.05 0 0 0.01 5.05 0 0 0.01\n"
                "capture 0.03125 1 1.0625 0 0 -1 0 0 0 0 0\n"
                "pole 0.03125 1 0 0 5 1 0 0 0 0 0\n"
                "bad 0.03125 1 5 0 0 0 0 0 0 0 0\n"
                "failed 0.25 1 1.1 0 0 -1 0 0 0 0 0\n")
        (self.folder / "cases.txt").write_text(body)
        self.launch("--trace", self.folder, "test")
        rows = read_csv(self.folder / "steps.csv")
        cases = {k: list(g) for k, g in groupby(rows, lambda r: r["case"])}
        self.assertEqual([r["event_lambda"] for r in cases["inside"]], ["0"] * 5)
        self.assertEqual(cases["inside"][-1]["reason"], "end")
        self.assertEqual(cases["last"][-1]["object"], "15")
        self.assertEqual(cases["tie"][-1]["object"], "0")
        for name, stop in (("capture", "capture"), ("pole", "pole"), ("bad", "bad_direction")):
            self.assertEqual(cases[name][0]["reason"], stop)
            self.assertEqual(cases[name][0]["rhs"], "0")
        start, failed = cases["failed"]
        self.assertEqual(failed["reason"], "horizon")
        self.assertGreater(int(failed["rhs"]), 0)
        for k in [*b2.STATE, "lambda", "accepted", "rejected"]:
            self.assertEqual(start[k], failed[k])

    def test_object_limit_and_flags(self):
        (self.folder / "cases.txt").write_text(
            "bad 0.03125 1 5 0 0 1 0 0 0 0 17" + " 6 0 0 1" * 17
        )
        self.launch("--trace", self.folder, "test", success=False)
        for flag in b2.FLAGS:
            self.launch("--" + flag, "1", "--snapshot", self.folder / "bad.ppm", success=False)

    def test_default_frame(self):
        frame = self.folder / "frame.ppm"
        self.launch("--snapshot", frame)
        header, size, maximum, pixels = frame.read_bytes().split(b"\n", 3)
        self.assertEqual(
            (header, size, maximum, len(pixels)), (b"P6", b"800 600", b"255", 800 * 600 * 3)
        )
        self.assertGreater(max(pixels[::3]), 200)
        # The original default view has no blue geometry. Solid blue/magenta
        # diagnostics would indicate budget exhaustion or a failed ray.
        self.assertLess(max(pixels[2::3]), 180)
