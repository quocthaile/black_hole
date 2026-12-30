"""Temporary reader fixtures only. No renderer data are inferred from these tests."""
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from core import euler, euler_protocol as protocol, provenance
from core.files import ROOT, RAYS, PROTOCOL, read_json, write_json, write_csv, digest
from core.initial_protocol import fp32, seal
from core.reference import reference


class TraceTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "euler.csv"
        self.rs = fp32(protocol.SPEC["SagA_rs"])
        self.h = protocol.SPEC["h"]
        self.rays = [dict(read_json(RAYS)[0], end=1.5 * self.h / self.rs)]
        self.rows = []
        for i in range(3):
            r = 5 * self.rs - i * self.h
            row = dict.fromkeys(protocol.HEADER, 0)
            row.update(
                case_id="radial", step=i, lambda_raw=i * self.h,
                x=r, dx=-1,
                r=r, theta=math.pi / 2, dr=-1,
                E=1,
                h=self.h,
                SagA_rs=self.rs,
                cpu_rs=1.,
                reason="end" if i == 2 else "running",
            )
            self.rows.append(row)

    def payload(self, rows):
        write_csv(self.path, rows)
        return dict(
            protocol.contract(self.rays),
            artifacts={
                "euler.csv": {
                    "bytes": self.path.stat().st_size,
                    "sha256": digest(self.path),
                }
            },
        )

    def test_bracket_and_hash(self):
        meta = self.payload(self.rows)
        rows = protocol.read_payload(self.path, meta)
        self.assertEqual(rows[-1]["lambda"], 2 * self.h / self.rs)
        self.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "EULER_HASH"):
            protocol.read_payload(self.path, meta)

    def test_reject_corrupt_steps_even_with_updated_checksum(self):
        for changes in [
            dict(step=2),
            dict(ray_id=1),
            dict(case_id="circle"),
            dict(lambda_raw=0),
            dict(h=1),
            dict(reason="end"),
            dict(E=0),
            dict(E=2),
            dict(L=2),
            dict(r=self.rs),
            dict(theta=0),
            dict(dphi="nan"),
            dict(SagA_rs=1),
            dict(cpu_rs=0),
            dict(dx=1),
        ]:
            rows = [self.rows[0], dict(self.rows[1], **changes), self.rows[2]]
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                protocol.read_payload(self.path, self.payload(rows))
        for rows in [self.rows[:-1], self.rows[1:], self.rows[::-1], self.rows + self.rows]:
            with self.assertRaises(ValueError):
                protocol.read_payload(self.path, self.payload(rows))

    def test_affine_scaling_and_interpolation(self):
        rows = []
        for i in range(3):
            rows.append({
                "lambda": i * .5,
                "SagA_rs": 10,
                "E": 2,
                "r": 50 + i * 10,
                "theta": 1.,
                "phi": 3. + i,
                "dr": 4,
                "dtheta": .1,
                "dphi": .4,
            })
        q, _, lo, hi, w = euler.interpolate(rows, np.array([0., .25, .75]))
        np.testing.assert_allclose(q[1], [5.5, 1, 3.5, 5.5 / 4.5, 2, .5, 2])
        np.testing.assert_allclose([lo, hi, w], [[0, 0, 1], [0, 1, 2], [0, .5, .5]])
        with self.assertRaisesRegex(ValueError, "EULER_BRACKET"):
            euler.interpolate(rows, np.array([0., 1.1]))

    def test_historical_rhs_angular_term(self):
        y = [1.5, math.pi / 2, 0., 0., 0., 2 / math.sqrt(3)]
        # A Schwarzschild circular orbit is not circular under B0's r*A term.
        self.assertAlmostEqual(euler.historical_rhs(0., y)[3], 4 / 3)
        with self.assertRaisesRegex(ValueError, "HISTORICAL_DOMAIN"):
            euler.historical_rhs(0., [1., *y[1:]])

    def test_two_references_and_no_time_coordinate(self):
        rays, settings = read_json(RAYS), read_json(PROTOCOL)
        points = reference(rays, settings)[1]
        rows = []
        for ray in rays:
            name = ray["case"]
            ref = [p for p in points if p["case"] == name]
            y0 = [ref[0][k] for k in euler.VARIABLES]
            q = euler.historical(y0, np.array([p["lambda"] for p in ref]), settings["tight"])
            for state, p in zip(q, ref):
                row = dict(zip(euler.FIELDS, state))
                row.update(case_id=name, h=1., E=1., cpu_rs=2., SagA_rs=1.)
                row["lambda"] = p["lambda"]
                rows.append(row)
        from core.files import read_csv
        data = {}
        self.assertFalse(euler.evaluate(rows, rays, points, settings, data, self.path.parent))
        details = read_csv(self.path.with_name("euler_errors.csv"))
        self.assertEqual(len(details), 83)
        self.assertNotIn("T", details[0])
        self.assertNotIn("model_error_T", details[0])
        self.assertIn("integration_error_dT", details[0])
        self.assertLess(max(float(p["integration_xyz"]) for p in details), 1e-13)
        self.assertGreater(float(details[65]["model_xyz"]), .1)
        self.assertIsNone(data["euler"]["groups"][2]["max_exact"])


class SourceTest(unittest.TestCase):
    def test_help_has_no_side_effect(self):
        before = set((ROOT / "results").iterdir())
        proc = subprocess.run(
            [sys.executable, ROOT / "blackhole_evaluation.py"],
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(b"usage:", proc.stdout)
        self.assertEqual(before, set((ROOT / "results").iterdir()))

    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT / "inputs")
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.file = base / "batch.json"
        self.session = base / "raw" / "sample"
        raw = self.session / "raw/B0_euler"
        raw.mkdir(parents=True)
        self.meta = dict(
            session_id="sample",
            variant="B0",
            checkout_sha="a" * 40,
            capture_id="b" * 32,
            source="gpu",
            utc="fixture",
            artifacts={},
            run_id="B0_euler",
        )
        write_json(raw / "manifest.json", self.meta)
        write_json(self.session / "index.json", {"manifest_sha256": digest(raw / "manifest.json")})
        self.item = dict(
            session_id="sample",
            analysis_id="first",
            command="euler",
            variant="B0",
            checkout_sha="a" * 40,
            index_sha256=digest(self.session / "index.json"),
        )
        swap = patch.object(provenance, "RAW", self.session.parent)
        swap.start()
        self.addCleanup(swap.stop)

    def select(self, *items):
        write_json(self.file, dict(batch_id="fixture", sessions=items))
        return provenance.select(self.file)

    def test_selection_and_duplicate_analysis(self):
        selected = self.select(self.item)
        with self.assertRaisesRegex(ValueError, "OUTSIDE_BATCH"):
            provenance.check_selection(selected, "euler", self.session, "other", self.meta, {})
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CAPTURE"):
            self.select(self.item, dict(self.item, analysis_id="second"))
        with self.assertRaisesRegex(ValueError, "BATCH_VARIANT"):
            self.select(dict(self.item, variant="B1"))
        with self.assertRaisesRegex(ValueError, "BATCH_INDEX"):
            self.select(dict(self.item, index_sha256="c" * 64))
        with self.assertRaisesRegex(ValueError, "BATCH_IDENTITY"):
            self.select(dict(self.item, checkout_sha="d" * 40))
        with self.assertRaisesRegex(ValueError, "MANIFEST_HASH"):
            raw = self.session / "raw/B0_euler/manifest.json"
            write_json(raw, dict(self.meta, source="fixture"))
            self.select(self.item)
        write_json(self.session / "index.json", {"manifest_sha256": digest(raw)})
        with self.assertRaisesRegex(ValueError, "BATCH_SOURCE"):
            self.select(dict(self.item, index_sha256=digest(self.session / "index.json")))

    def test_duplicate_capture_with_different_session(self):
        other = self.session.parent / "copy"
        raw = other / "raw/B0_euler"
        raw.mkdir(parents=True)
        write_json(raw / "manifest.json", dict(self.meta, session_id="copy", capture_id="f" * 32))
        write_json(other / "index.json", {"manifest_sha256": digest(raw / "manifest.json")})
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CAPTURE"):
            self.select(
                self.item,
                dict(self.item, session_id="copy", index_sha256=digest(other / "index.json")),
            )

    def test_no_legacy_benchmark(self):
        with self.assertRaisesRegex(ValueError, "BENCHMARK_SOURCE"):
            provenance.benchmark(
                self.file,
                read_json(ROOT / "examples/experiment.template.json"),
                {},
                None,
            )

    def test_resealed_copy_does_not_override_raw(self):
        config = ROOT / "inputs" / self.session.name / "first/euler/experiment.json"
        exp = dict(raw=dict(self.meta, h=12), analysis_id="first", euler="euler.csv",
                   raw_manifest="benchmarks/results/sample/raw/B0_euler/manifest.json",
                   manifest_sha256="0" * 64)
        adapter = provenance.collector()[1]
        with (
            patch.object(
                provenance, "read_json", return_value=dict(exp, experiment_sha256=seal(exp))
            ),
            patch.object(adapter, "verify", return_value=(self.meta, self.file)),
            self.assertRaisesRegex(ValueError, "RAW_MANIFEST"),
        ):
            provenance.probe(config, "euler", [], lambda p: p, {}, None, False)
