"""Independent radial/circular checks and a weighted workload regression."""
import unittest
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import blackhole_evaluation as cli

from core import b15, complexity
from core.euler import with_dt
from core.files import RAYS, read_json
from core.reference import spatial_invariants
from core.files import PROTOCOL, read_csv, write_csv, write_json
from core.reference import reference
from merge_complexity import merge


class Controls(unittest.TestCase):
    def test_failed_reference_blocks_scoring(self):
        args = Namespace(command="b15", batch=None, test_only=False)
        stats, points = reference(read_json(RAYS), read_json(PROTOCOL))
        stats[0]["passed"] = False
        unstable = stats, points
        with (
            TemporaryDirectory() as directory,
            patch("core.reference.reference", return_value=unstable),
            patch("builtins.print"),
        ):
            out = Path(directory) / "report"
            code, data = cli.run_report(args, out)
            self.assertEqual(code, 1)
            self.assertTrue(data["issues"])
            self.assertFalse((out / "b15_comparison.csv").exists())

    def test_complete_grids(self):
        rays = read_json(RAYS)
        stats, ref = reference(rays, read_json(PROTOCOL))
        self.assertTrue(all(r["passed"] for r in stats))
        with TemporaryDirectory() as directory:
            out = Path(directory)
            b15.evaluate(rays, ref, {}, out)
            checkpoints = read_csv(out / "b15_checkpoints.csv")
            summaries = read_csv(out / "b15_summary.csv")
            self.assertEqual(len(checkpoints), 498)
            self.assertEqual(len(summaries), 18)
            self.assertEqual(len(read_csv(out / "b15_comparison.csv")), 12)
            self.assertEqual(len({(r["algorithm"], r["h"], r["case"], r["lambda"])
                                  for r in checkpoints}), 498)
            for method in b15.METHODS:
                for h, steps in ((1 / 32, 320), (1 / 64, 640)):
                    rows = [r for r in summaries if r["algorithm"] == method and float(r["h"]) == h]
                    self.assertEqual(sum(int(r["rhs"]) for r in rows),
                                     steps * (6 if method == b15.METHODS[2] else 1))
        with self.assertRaisesRegex(ValueError, "B15_GRID"):
            b15.score(rays[0], ref[1:33], b15.METHODS[0], 1 / 32)

    def test_partial_batch_and_hash(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            folder = out / "capture/frame"
            folder.mkdir(parents=True)
            raw = dict(checkout_sha="test", settings={},
                       machine=dict(adapter_id="test", windows_build="test"))
            child = dict(experiment=dict(raw=raw), startup=dict(gl_version="test"))
            write_json(folder / "manifest.json", child)
            for path in (folder / "metrics.csv", folder / "frames.csv", out / "batch.csv",
                         out / "pairs.csv", out / "speedups.csv"):
                write_csv(path, [dict(test="isolated")])
            run = dict.fromkeys(("build_id", "machine", "gpu", "driver", "camera_path",
                                 "power_source", "power_plan", "path_version", "fov_deg",
                                 "window", "evidence_key", "capture_id"), "test")
            run.update(variant="development", scene="path", mode="profile", eligible=False,
                       configuration="A", compute=[100, 75], report="capture/frame/dashboard.html")
            for field in ("gpu_grid_ns", "gpu_compute_ns", "gpu_quad_ns"):
                run[field] = None
                run[field + "_samples"] = 0
            data = dict(manifest=dict(command="batch", verified=True, test_only=False))
            with self.assertRaisesRegex(ValueError, "COMPLEXITY_CAPTURE"):
                complexity.export(out, [run, run], data)
            with self.assertRaisesRegex(ValueError, "COMPLEXITY_BUILD"):
                complexity.export(out, [run, dict(run, capture_id="other", build_id="other")], data)
            complexity.export(out, [run], data)
            write_json(out / "manifest.json", data["manifest"])
            with patch("builtins.print") as printer:
                merge([out], out / "trend")
                self.assertIn("P3", printer.call_args.args[1])
            summary, = read_csv(out / "trend/complexity_gpu.csv")
            self.assertEqual(summary["gpu_compute_ns"], "")
            self.assertEqual(summary["eligible_timings"], "0")
            self.assertEqual(summary["profile_captures"], "1")
            with self.assertRaisesRegex(ValueError, "COMPLEXITY_LEVEL"):
                merge([out, out], out / "duplicate")
            write_csv(folder / "frames.csv", [dict(test="modified")])
            with self.assertRaisesRegex(ValueError, "COMPLEXITY_HASH"):
                merge([out], out / "changed")

    def test_radial(self):
        ray = read_json(RAYS)[0]
        legacy = with_dt(b15.initial(ray, True)[None, :])
        null = spatial_invariants(legacy)[0, 0]
        self.assertAlmostEqual(abs(null) / (legacy[0, 4]**2 / .8), .2)
        y = b15.initial(ray, False)
        null, energy = spatial_invariants(y[None, 1:])[0, :2]
        self.assertAlmostEqual(null, 0)
        self.assertAlmostEqual(energy, 1)
        expected = y + np.array([1.25, -1, 0, 0, .0625, 0, 0, 0]) / 32
        np.testing.assert_allclose(b15.step(y, 1 / 32, b15.METHODS[1]), expected)

    def test_circle_and_domain(self):
        y = b15.initial(read_json(RAYS)[1], False)
        self.assertAlmostEqual(b15.slope(y)[5], 0)
        for radius in (1, np.nan):
            y[1] = radius
            with self.assertRaises(ValueError):
                b15.step(y, 1 / 32, b15.METHODS[2])

    def test_weighted_counts(self):
        rows = []
        for i in range(360):
            width = 2 if i < 210 else 1
            rows.append(dict.fromkeys(complexity.STOPS, 0) |
                        dict(frame=i, P=width, compute_width=width, compute_height=1,
                             M=2, accepted=1, rejected=2, rhs=3, sphere_tests=4,
                             errors=0, budget=0))
        result = complexity.workload(rows)
        self.assertEqual(result["P_total"], 450)
        self.assertEqual(result["rejected_per_ray"], 600 / 450)
        rows[-1]["P"] = 2
        with self.assertRaises(ValueError):
            complexity.workload(rows)
