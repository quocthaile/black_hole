"""Offline tests of selection and comparison logic. Fixtures are never measurements."""
import argparse
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import blackhole_evaluation as cli
from core import provenance, report
from core.development import batch, config
from core.files import read_csv

planner = runpy.run_path(str(Path(__file__).resolve().parents[3] / "tools/b3/plan_ab_scalability.py"))
DESIGN = provenance.AB_DESIGN


def fake_entry(sid, aid, kind):
    return dict(session_id=sid, analysis_id=aid, command=kind, variant="development",
                checkout_sha="test-only")


def series(orders, grid=(160, 120)):
    runs, blocks = [], []
    for order in orders:
        ids = []
        for label in order:
            i = len(runs)
            sid = f"fixture-{i}-{label}"
            ids.append(sid)
            runs.append(dict(session_id=sid, capture_id=sid, schema=config.FRAME_SCHEMA,
                             variant=config.VARIANT, target=config.TARGET, configuration=label,
                             mode="timing", gpu_scope="none", changed_frames=120,
                             flags=config.FLAGS[label], camera_path="path-v1",
                             scene="path", power_source="Online", preset="default", samples=300,
                             compute=list(grid), machine="m", gpu="test", build_id="b",
                             f8_utc_ms=i * 10, f9_utc_ms=i * 10 + 4, eligible=True, reason="",
                             pair_conditions="same", conditions=label,
                             solver="B2" if label == "A" else "B3",
                             frame_ms=2 if label == "A" else 1, fps=1, p99_ms=2, status="fixture"))
        blocks.append(ids)
    return runs, blocks


class Reduced(unittest.TestCase):
    def test_ab_ba_orientation_and_dashboard(self):
        for grid in ((100, 75), (160, 120), (320, 240), (400, 300)):
            runs, blocks = series(["AB", "BA", "AB", "BA", "AB"], grid)
            pairs = batch.pair_blocks(runs, blocks, design=DESIGN)
            self.assertEqual([p["speedup"] for p in pairs], [2] * 5)
            self.assertTrue(all(p["pair"] == "AB" and p["control"].endswith("A") for p in pairs))
            summary = batch.speedups(pairs)
            self.assertEqual(len(summary), 1)
            self.assertEqual((summary[0]["median"], summary[0]["pairs"]), (2, 5))
            titles = []
            report.frame_sections(
                dict(manifest={"design": DESIGN}, frame_runs=runs, speedups=summary),
                lambda title, body: titles.append(title),
            )
            self.assertIn("Scalability theo P · A/B", titles)

    def test_cli_reduced_summary_csv(self):
        # Replace child captures only. Use actual aggregation, group checks and CSV/HTML output.
        runs, blocks = series(["AB", "BA", "AB", "BA", "AB"])
        indexed = {r["session_id"]: r for r in runs}
        entries = [fake_entry(k, "verify", "frame") for k in indexed]
        plan = dict(batch_id="fixture", sessions=entries, design=DESIGN, blocks=blocks)

        def child(args, target):
            r = indexed[target.parent.name]
            settings = dict(config.settings(r["configuration"]), compute=r["compute"])
            full = dict(settings, **r)
            device = dict.fromkeys(
                ("machine_id", "gpu", "adapter_id", "driver", "windows_build"), "fixture"
            )
            meta = dict(full, settings=settings, runtime_hash={}, machine=device)
            manifest = dict(
                verified=True, experiment=dict(raw=meta, raw_manifest="fixture"),
                startup=dict(gl_renderer="fixture", gl_version="fixture"),
            )
            metrics = [dict(metric="frame_ms", value=r["frame_ms"], samples=300,
                            unit="ms", reason="")]
            return 0, dict(manifest=manifest, frame_runs=[full], frame_metrics=metrics, issues=[])

        name = "inputs/fixture.json"
        manifest = dict(command="batch", inputs={name: "fixture"}, scope="fixture",
                        python="", platform="", protocol="fixture")
        data = dict(manifest=manifest, issues=[], status="fixture")
        with TemporaryDirectory() as tmp, patch.object(cli, "run_report", side_effect=child):
            folder = Path(tmp)
            self.assertTrue(cli.evaluate_batch(argparse.Namespace(batch=name), plan, folder, data))
            self.assertEqual(len(read_csv(folder / "groups.csv")), 6)
            self.assertEqual(len(read_csv(folder / "pairs.csv")), 5)
            result, = read_csv(folder / "speedups.csv")
            self.assertEqual((result["pair"], result["pairs"]), ("AB", "5"))
            self.assertIn("Scalability theo P · A/B", cli.report.html(data))

    def test_median_of_ratios(self):
        runs, blocks = series(["AB", "BA", "AB", "BA", "AB"])
        for i, (x, y) in enumerate([(2, 2),(8, 4),(9, 3),(40, 10),(50, 10)]):
            for r in runs[2*i:2*i+2]:
                r["frame_ms"] = x if r["configuration"]=="A" else y
        result = batch.speedups(batch.pair_blocks(runs, blocks, design=DESIGN))[0]
        self.assertEqual((result["minimum"], result["median"], result["maximum"]), (1, 3, 5))

    def test_exclusion_and_recovery(self):
        runs, blocks = series(["AB", "BA", "AB", "BA", "AB", "BA"])
        runs[0].update(eligible=False, reason="VSYNC_UNVERIFIED")
        rows = batch.pair_blocks(runs[:10], blocks[:5], design=DESIGN)
        self.assertIn("VSYNC_UNVERIFIED", rows[0]["reason"])
        self.assertIsNone(rows[0]["speedup"])
        r = batch.speedups(rows)[0]
        self.assertEqual((r["pairs"], r["excluded"], r["median"]), (4, 1, None))
        r = batch.speedups(batch.pair_blocks(runs, blocks, design=DESIGN))[0]
        self.assertEqual((r["pairs"], r["excluded"], r["median"]), (5, 1, 2))

    def test_reject_invalid_blocks(self):
        for orders in (["BA"], ["AA"], ["A"], ["AB", "AB"], ["AC"], ["ABCDEF"]):
            with self.subTest(orders=orders), self.assertRaises(ValueError):
                batch.pair_blocks(*series(orders), design=DESIGN)

    def test_reject_bad_conditions_and_chronology(self):
        for key, value in (("machine", "other"), ("gpu", "other"), ("compute",[100, 75]),
                           ("build_id", "other"), ("camera_path", "manual"), ("preset", "tight"),
                           ("samples", 299), ("mode", "profile"), ("mode", "workload"),
                           ("flags", "111"),
                           ("power_source", "Offline"), ("pair_conditions", "other"),
                           ("capture_id", "fixture-0-A"), ("f8_utc_ms", 3)):
            runs, blocks = series(["AB", "BA"])
            runs[1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                batch.pair_blocks(runs, blocks, design=DESIGN)

    def test_no_reuse_or_unpaired_timing(self):
        runs, blocks = series(["AB", "BA", "AB"])
        for bad in (blocks[:2], [blocks[0], blocks[1], blocks[0]]):
            with self.assertRaises(ValueError):
                batch.pair_blocks(runs, bad, design=DESIGN)

    def test_p3_and_default_af(self):
        with self.assertRaises(ValueError):
            batch.pair_blocks(*series(["AB"], (200, 150)), design=DESIGN)
        with self.assertRaises(ValueError):
            batch.pair_blocks(*series(["AB"]))
        orders = ["ABCDEF", "BCDEFA", "CDEFAB", "DEFABC", "EFABCD"]
        rows = batch.pair_blocks(*series(orders, (200, 150)))
        self.assertEqual(len(rows), 40)
        self.assertEqual(len(batch.speedups(rows)), 8)
        self.assertTrue(all(r["pairs"] == 5 for r in batch.speedups(rows)))

    def test_schema_is_explicit(self):
        b = {"batch_id":"test", "sessions":[]}
        provenance.check_batch_schema(b)
        provenance.check_batch_schema(dict(b, blocks=[]))
        for extra in (dict(design=DESIGN), dict(design=DESIGN, blocks=[]),
                      dict(design="unknown", blocks=[[]]), dict(extra=1)):
            with self.assertRaises(ValueError):
                provenance.check_batch_schema(dict(b, **extra))

    def test_schedule_and_batch(self):
        for n in [5, 6]:
            rows = planner["schedule"]("fixture", n)
            self.assertEqual(len(rows), 2*n+4)
            plan = planner["selection"]("fixture", rows, "fixture-check", fake_entry)
            provenance.check_batch_schema(plan)
            self.assertEqual(plan["design"], DESIGN)
            self.assertEqual(len(plan["sessions"]), 2*n+8)
            self.assertEqual(["".join(s[-1] for s in ids) for ids in plan["blocks"]],
                             ["AB", "BA", "AB", "BA", "AB", "BA"][:n])
            rows[2], rows[3] = rows[3], rows[2]
            with self.assertRaises(ValueError):
                planner["selection"]("fixture", rows, "fixture-check", fake_entry)


if __name__ == "__main__":
    unittest.main()
