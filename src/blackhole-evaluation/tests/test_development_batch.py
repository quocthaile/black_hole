"""FIXTURE: exercise A-F block pairing and report generation without signing raw data.

No external inputs. Writes CSV/HTML only in a temporary directory.
Example (from src/blackhole-evaluation): python -m unittest tests.test_development_batch -v
"""
import argparse
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import blackhole_evaluation as cli
from core import frame, provenance
from core.development import batch as af_batch, config as af_config
from core.files import ROOT, digest, read_csv, write_json


def fixture(count):
    """Use deliberately unequal times, with a valid slow outlier at the end."""
    runs, blocks = [], []
    for i in range(count):
        order = "ABCDEF"[i:] + "ABCDEF"[:i]
        members = []
        for label in order:
            name = f"FIXTURE-{i}-{label}"
            members.append(name)
            duration = dict(A=12, B=6, C=8, D=4, E=3, F=2)[label]
            if label == "B" and i == 4:
                duration = 120
            runs.append(
                dict(
                    source="FIXTURE",
                    session_id=name,
                    capture_id=name,
                    scene="path",
                    schema=af_config.FRAME_SCHEMA,
                    target=af_config.TARGET,
                    variant=af_config.VARIANT,
                    gpu_scope="none",
                    machine="FIXTURE",
                    build_id="FIXTURE",
                    mode="timing",
                    conditions=label,
                    pair_conditions="FIXTURE",
                    camera_path="path-v1",
                    f8_utc_ms=10 * len(runs),
                    f9_utc_ms=10 * len(runs) + 5,
                    eligible=True,
                    reason="",
                    frame_ms=duration,
                    fps=1000 / duration,
                    p99_ms=duration + 1,
                    changed_frames=120,
                    status="FIXTURE",
                    samples=300,
                    **af_config.settings(label),
                )
            )
        blocks.append(members)
    return runs, blocks


class AfBatch(unittest.TestCase):
    def test_accuracy_and_image_evidence_remain_separate(self):
        device = dict.fromkeys(
            ("machine_id", "gpu", "adapter_id", "driver", "windows_build"), "FIXTURE"
        )
        meta = dict(
            session_id="FIXTURE",
            capture_id="FIXTURE",
            build_id="FIXTURE",
            config="F",
            flags="111",
            solver="B3",
            tolerance="default",
            target="BlackHole3D",
            machine=device,
            runtime_hash={},
            gl_renderer="FIXTURE",
            gl_version="FIXTURE",
            settings=af_config.settings("F"),
        )
        key = af_batch.evidence_key(meta)
        for changed in (
            dict(machine=dict(device, driver="other")),
            dict(build_id="other"),
            dict(settings=af_config.settings("F", "tight")),
        ):
            self.assertNotEqual(key, af_batch.evidence_key(dict(meta, **changed)))
        trial = dict(level="adaptive", accepted=2, rejected=1, rhs=18, passed=True)
        ray = dict(trial, checkpoints=17, max_xyz=.0001, max_angle=.0002)
        event = dict(trial, lambda_error=None, passed=False)
        summary = af_batch.accuracy_rows(meta, "FIXTURE", dict(groups=[ray], events=[event]))[0]
        self.assertEqual(
            (summary["rhs"], summary["max_event_error"], summary["passed"]), (36, None, False)
        )
        motion = dict(
            phase="moving",
            pair="DF",
            P=7500,
            rgba_pixels=None,
            passed=None,
            fewer_steps=None,
            steps_delta=-5,
            rhs_delta=-7,
            mae_rgb=3.0,
            event_fraction=.02,
            id_fraction=.01,
        )
        recovery = dict(
            motion,
            phase="recovery",
            P=30000,
            rgba_pixels=0,
            passed=True,
            fewer_steps=0,
            steps_delta=0,
            rhs_delta=0,
            mae_rgb=0,
            event_fraction=0,
            id_fraction=0,
        )
        images = af_batch.image_rows(meta, "FIXTURE", dict(images=[motion, recovery, motion]))
        self.assertEqual([r["status"] for r in images], ["CHƯA CHỐT NGƯỠNG", "KHỚP"])
        self.assertEqual((images[0]["steps_delta"], images[0]["fewer_steps"]), (-10, None))

    def test_rotated_blocks_and_slow_run(self):
        runs, blocks = fixture(5)
        pairs = af_batch.pair_blocks(runs[::-1], blocks)
        self.assertEqual(len(pairs), 40)
        groups = {row["pair"]: row for row in af_batch.speedups(pairs)}
        self.assertEqual(set(groups), {"AB", "AC", "BD", "CD", "EF", "CE", "DF", "AF"})
        self.assertEqual(groups["AB"]["median"], 2)
        self.assertEqual(groups["AB"]["minimum"], .1)
        self.assertEqual(groups["AF"]["median"], 6)
        self.assertEqual(groups["BD"]["maximum"], 30)
        stats = frame.groups(runs)
        self.assertEqual({row["configuration"] for row in stats}, set("ABCDEF"))
        self.assertEqual(len(stats), 18)
        self.assertEqual(
            next(
                r["maximum"]
                for r in stats
                if r["configuration"] == "B" and r["metric"] == "p99_ms"
            ),
            121,
        )

    def test_exclusions_never_change_direction_or_pool_conditions(self):
        runs, blocks = fixture(5)
        for changes in (dict(eligible=False, reason="CLOCK_RESOLUTION"),
                        dict(camera_path="manual"), dict(pair_conditions="another GPU")):
            altered = deepcopy(runs)
            altered[1].update(changes)
            pairs = af_batch.pair_blocks(altered, blocks)
            self.assertTrue(pairs[0]["reason"])
            self.assertIsNone(pairs[0]["speedup"])
            ab = af_batch.speedups(pairs)[0]
            self.assertEqual((ab["pairs"], ab["excluded"], ab["median"]), (4, 1, None))
            self.assertEqual(ab["status"], "CHƯA ĐỦ CẶP")

    def test_reject_wrong_target_reuse_nonrotation_or_fake_order(self):
        runs, blocks = fixture(2)
        bad = [
            blocks[:1] * 2,
            [blocks[0][:-1]],
            [blocks[0][::-1]],
            [blocks[0], blocks[1][-1:] + blocks[1][:-1]],
        ]
        for selection in bad:
            with self.assertRaises(ValueError):
                af_batch.pair_blocks(runs, selection)
        for changes in (dict(target="BlackHole3D_fixed_step_dp5"), dict(mode="profile"),
                        dict(capture_id=runs[1]["capture_id"]), dict(f9_utc_ms=100000)):
            with self.assertRaises(ValueError):
                af_batch.pair_blocks([dict(runs[0], **changes), *runs[1:]], blocks)

    def test_fixture_is_not_a_capture(self):
        runs, _ = fixture(1)
        run = runs[0]
        adapter = provenance.frame_adapter()
        with (
            TemporaryDirectory() as tmp,
            patch.object(provenance, "ROOT", Path(tmp)),
            patch.object(provenance, "RAW", Path(tmp) / "raw"),
            patch.object(adapter, "verify", return_value=(run, None)),
        ):
            path = Path(tmp) / "inputs/FIXTURE.json"
            path.parent.mkdir()
            index = Path(tmp) / "raw" / run["session_id"] / "index.json"
            index.parent.mkdir(parents=True)
            write_json(index, {})
            entry = dict(
                command="frame",
                variant="development",
                session_id=run["session_id"],
                analysis_id="verify",
                checkout_sha="FIXTURE",
                index_sha256=digest(index),
            )
            write_json(path, dict(batch_id="FIXTURE", sessions=[entry]))
            with self.assertRaisesRegex(ValueError, "BATCH_SOURCE"):
                provenance.select(path)

    def test_report_retains_individual_ids_and_all_labels(self):
        runs, blocks = fixture(1)
        by_name = {r["session_id"]: r for r in runs}
        entries = [
            dict(
                command="frame",
                variant="development",
                session_id=name,
                analysis_id="check",
                checkout_sha="FIXTURE",
                index_sha256="FIXTURE",
            )
            for name in by_name
        ]
        selection = dict(batch_id="FIXTURE", sessions=entries, blocks=blocks)

        def child(args, target):
            run = by_name[target.parent.name]
            device = dict.fromkeys(
                ("machine_id", "gpu", "adapter_id", "driver", "windows_build"), "FIXTURE"
            )
            raw = dict(
                run,
                settings=af_config.settings(run["configuration"]),
                machine=device,
                runtime_hash={},
            )
            manifest = dict(
                verified=True,
                experiment=dict(raw=raw, raw_manifest="FIXTURE"),
                startup=dict(gl_renderer="FIXTURE", gl_version="FIXTURE"),
            )
            metrics = [
                dict(metric="frame_ms", value=run["frame_ms"], samples=300, unit="ms", reason="")
            ]
            return 0, dict(manifest=manifest, frame_runs=[run], frame_metrics=metrics, issues=[])

        with (
            TemporaryDirectory(dir=ROOT / "inputs") as tmp,
            patch.object(cli, "run_report", side_effect=child),
        ):
            folder = Path(tmp)
            name = (folder / "selection.json").relative_to(ROOT).as_posix()
            manifest = dict(
                command="batch",
                inputs={name: "FIXTURE"},
                scope="FIXTURE",
                python="",
                platform="",
                protocol="FIXTURE",
            )
            data = dict(manifest=manifest, issues=[], status="FIXTURE")
            self.assertTrue(
                cli.evaluate_batch(argparse.Namespace(batch=name), selection, folder, data)
            )
            self.assertEqual(len(read_csv(folder / "pairs.csv")), 8)
            self.assertEqual(
                {r["flags"] for r in read_csv(folder / "batch.csv")}, set(af_config.FLAGS.values())
            )
            self.assertTrue(all(r["median"] == "" for r in read_csv(folder / "speedups.csv")))
            html = cli.report.html(data)
            self.assertIn("CHƯA ĐỦ CẶP", html)
            self.assertIn("FIXTURE-0-F/frame/dashboard.html", html)
