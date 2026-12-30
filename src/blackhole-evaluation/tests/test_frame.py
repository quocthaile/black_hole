"""Isolated reader tests. No renderer, raw session or published experiment."""
import argparse
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import blackhole_evaluation as cli
from core import frame, provenance
from core.files import ROOT, digest, read_csv, read_json, write_csv, write_json
from core.targets import B2_TARGET, FRAME_SCHEMA, GPU_SCOPE

FIELDS = dict(
    azimuth="0",
    elevation="1.57",
    radius="10",
    changed_frames="0",
    gl_renderer="unit test",
    swap_requested="0",
    swap_error="0",
    swap_first="0",
    swap_last="0",
    glfw_error="0",
)
META = dict(
    session_id="isolated",
    capture_id="unit",
    variant="B2",
    mode="timing",
    scene="static",
    settings=dict(
        configuration="A",
        solver="DP5",
        h=1 / 32,
        maxSteps=8192,
        atol=None,
        rtol=None,
        h_min=None,
        h_max=None,
        adaptiveEnabled=False,
        earlyTerminationEnabled=False,
        lodEnabled=False,
    ),
    capture_mode="manual",
    source="renderer",
    schema=FRAME_SCHEMA,
    target=B2_TARGET,
    gpu_scope="none",
    driver_override={"vrr": "off"},
    machine={"machine_id": "unit"},
    build_id="unit",
    checkout_sha="unit",
    runtime_hash={},
    shader_sha256="unit",
    utc="1970-01-01T00:00:00+00:00",
)


def samples():
    # Deliberately huge warmup to detect leakage into every timing metric.
    return [
        dict(
            frame=i,
            warmup=int(i < 60),
            width=800, height=600,
            fb_width=800, fb_height=600,
            compute_width=200, compute_height=150,
            azimuth=0, elevation=1.57, radius=10,
            horizontal_moves=0, gravity=0, event_flags=0,
            frame_ns=10**12 if i < 60 else (i - 59) * 1000,
        )
        for i in range(360)
    ]


def actions():
    return [dict(event=name, utc_ms=i, frame_count=0 if i < 2 else 360)
            for i, name in enumerate(("READY", "F8", "READY_TO_SAVE", "F9", "END"))]


class ManualReader(unittest.TestCase):
    def test_no_fixture_replay_trace_or_relabel(self):
        frame.check_source(META)
        frame.check_source(dict(META, mode="profile", gpu_scope=GPU_SCOPE))
        for change in (
            dict(variant="B3"),
            dict(capture_mode="replay"),
            dict(source="fixture"),
            dict(schema="manual-frame-v1"),
            dict(target="BlackHole3D"),
            dict(mode="profile"),
            dict(gpu_scope=GPU_SCOPE),
            dict(source="gpu"),
            dict(mode="trace"),
            dict(settings={"configuration": "B"}),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                frame.check_source(dict(META, **change))

    def test_cli_distinguishes_solver_from_target(self):
        for command in ("frame", "b2", "af", "compare"):
            args = ["blackhole_evaluation.py", command, "--variant", "B3"]
            args += ["--csv", "x"] if command == "compare" else ["--experiment", "x"]
            with (
                patch("sys.argv", args),
                redirect_stderr(StringIO()),
                self.assertRaises(SystemExit) as error,
            ):
                cli.parse_args()
            self.assertEqual(error.exception.code, 2)
        with patch("sys.argv", ["blackhole_evaluation.py", "compare", "--variant", "B3",
                                "--csv", "x.csv", "--test-only"]):
            self.assertTrue(cli.parse_args().test_only)

    def test_startup_uses_archived_fixed_host_target_and_scope(self):
        meta = dict(META, mode="profile", gpu_scope=GPU_SCOPE,
                    build_files={"source/src/fixed_step_dp5/black_hole.cpp": {"sha256": "fixed"},
                                 "source/src/black_hole.cpp": {"sha256": "development"}})
        fields = dict(capture_id="unit", mode="profile", scene="static", build_id="unit",
                      target=B2_TARGET, gpu_scope=GPU_SCOPE, host_sha256="fixed",
                      image=f"{FRAME_SCHEMA}/{B2_TARGET}/Release/unit")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for key, replacement in (
                ("target", "BlackHole3D"),
                ("gpu_scope", "whole_function"),
                ("image", "manual-frame-v1/Release/unit"),
                ("host_sha256", "development"),
            ):
                changed = dict(fields, **{key: replacement})
                (folder / "startup.txt").write_text(
                    "".join(f"{k}={v}\n" for k, v in changed.items())
                )
                with self.assertRaisesRegex(ValueError, "FRAME_STARTUP " + key):
                    frame.startup(folder, meta)

    def test_edges_and_order(self):
        events = actions()
        frame.check_events(events, META["utc"])
        for bad in (
            events[:-2] + events[-1:],
            events[:1] + events[2:],
            events[::-1],
            events + events,
        ):
            with self.assertRaisesRegex(ValueError, "FRAME_F8_F9"):
                frame.check_events(bad, META["utc"])

    def test_window_camera_sequence_and_count(self):
        rows = samples()
        frame.validate(rows, "timing", "static", FIELDS)
        for key, value in (("frame", 2), ("warmup", 1), ("event_flags", 8), ("gravity", 1),
                           ("fb_height", 599), ("azimuth", 1), ("frame_ns", -1)):
            bad = deepcopy(rows)
            bad[60][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                frame.validate(bad, "timing", "static", FIELDS)
        with self.assertRaisesRegex(ValueError, "FRAME_COUNT"):
            frame.validate(rows[:-1], "timing", "static", FIELDS)
        with self.assertRaisesRegex(ValueError, "FRAME_MOTION"):
            frame.validate(rows, "timing", "camera", FIELDS)
        rows[-1].update(azimuth=1, horizontal_moves=1)
        self.assertEqual(
            frame.validate(rows, "timing", "camera", dict(FIELDS, changed_frames=1)),
            1,
        )

    def test_warmup_rank_and_ratio_of_totals(self):
        run, _ = frame.summarize(samples(), META, FIELDS, 1, 0)
        self.assertEqual(run["p99_ms"], .297)
        self.assertEqual(run["frame_ms"], .1505)
        self.assertAlmostEqual(run["fps"], 300 * 10**9 / (1000 * sum(range(1, 301))))
        self.assertTrue(run["eligible"])
        for fields, driver in (
            (dict(FIELDS, swap_last="-1"), META["driver_override"]),
            (FIELDS, None),
        ):
            diagnostic, _ = frame.summarize(
                samples(), dict(META, driver_override=driver), fields, 1, 0,
            )
            self.assertFalse(diagnostic["eligible"])
            self.assertIn("VSYNC_UNVERIFIED", diagnostic["reason"])
        below, _ = frame.summarize(samples(), META, FIELDS, 10**9, 0)
        self.assertIn("CLOCK_RESOLUTION", below["reason"])
        self.assertEqual(below["frame_ms"], run["frame_ms"])

    def test_workload_partial_step_and_real_pixels(self):
        row = dict(P=30000, M=2, accepted=30000, rejected=0, rhs=180003, errors=1, budget=0,
                   sphere_tests=120000, compute_width=200, compute_height=150)
        frame.workload(row)
        self.assertGreater(row["rhs_per_ray"], 6)
        for change in (
            dict(P=33280),
            dict(M=3),
            dict(rejected=1),
            dict(errors=0),
            dict(rhs=180007),
        ):
            with self.assertRaises(ValueError):
                frame.workload(dict(row, **change))
        run, _ = frame.summarize([row] * 360, dict(META, mode="workload"), FIELDS, 1, 0)
        self.assertFalse(frame.METRICS.keys() & run.keys())

    def test_missing_gpu_queries_are_not_zero(self):
        rows = [dict.fromkeys([*frame.CPU, "rebuilt"], 0) for _ in range(360)]
        queries = [dict(frame=i, stage=stage, available="0", elapsed_ns="", reason="GPU_PENDING")
                   for i in range(360) for stage in ("grid", "compute", "quad")]
        queries[-1].update(
            available="1",
            elapsed_ns="123",
            start_ns="10",
            read_frame="360",
            reason="",
        )
        frame.attach_gpu(rows, queries)
        run, metrics = frame.summarize(
            rows, dict(META, mode="profile", gpu_scope=GPU_SCOPE), FIELDS, 1, 0,
        )
        self.assertNotIn("fps", run)
        self.assertEqual(run["gpu_quad_ns_samples"], 1)
        self.assertEqual(run["gpu_compute_ns_reason"], "GPU_PENDING")
        gpu = {m["metric"]: m for m in metrics}
        self.assertIsNone(gpu["gpu_compute_ns"]["value"])
        self.assertEqual(gpu["gpu_compute_ns"]["reason"], "GPU_PENDING")
        self.assertEqual(gpu["gpu_quad_ns"]["samples"], 1)
        self.assertEqual(gpu["gpu_quad_ns"]["value"], 123)

    def test_batch_slow_run_and_duplicate_capture(self):
        base, _ = frame.summarize(samples(), META, FIELDS, 1, 0)
        runs = [dict(base, capture_id=str(i), frame_ms=i) for i in (1, 2, 3, 4, 999)]
        few = frame.groups(runs[:4])[0]
        self.assertEqual(few["status"], "CHƯA ĐỦ LƯỢT")
        self.assertIsNone(few["median"])
        runs.append(dict(base, capture_id="other", conditions="other"))
        runs.append(dict(base, capture_id="diagnostic", eligible=False))
        first = frame.groups(runs)[0]
        self.assertEqual((first["runs"], first["median"], first["maximum"]), (5, 3, 999))
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CAPTURE"):
            frame.groups([base, dict(base, analysis_id="another")])
        for change in (dict(schema="manual-frame-v1"), dict(target="BlackHole3D"),
                       dict(gpu_scope=GPU_SCOPE), dict(variant="B3")):
            with self.assertRaises(ValueError):
                frame.groups([base, dict(base, capture_id="other", **change)])

    def test_batch_rechecks_index_and_rejects_duplicate_session(self):
        adapter = provenance.frame_adapter()
        with (
            TemporaryDirectory() as tmp,
            patch.object(provenance, "ROOT", Path(tmp)),
            patch.object(provenance, "RAW", Path(tmp) / "raw"),
            patch.object(adapter, "verify", return_value=(dict(META, artifacts={}), None)),
        ):
            index = Path(tmp) / "raw/isolated/index.json"
            index.parent.mkdir(parents=True)
            write_json(index, {})
            batch = Path(tmp) / "inputs/batch.json"
            batch.parent.mkdir()
            entry = dict(command="frame", variant="B2", session_id="isolated", analysis_id="a",
                         checkout_sha="unit", index_sha256=digest(index))
            write_json(
                batch,
                dict(batch_id="unit", sessions=[entry, dict(entry, analysis_id="b")]),
            )
            with self.assertRaisesRegex(ValueError, "DUPLICATE_CAPTURE"):
                provenance.select(batch)
            write_json(index, {"changed": True})
            with self.assertRaisesRegex(ValueError, "BATCH_INDEX"):
                provenance.select(batch)

    def test_temporary_report_and_invalid_copy(self):
        # Stub the provenance boundary only inside this temporary test.
        def isolated(config, track, manifest, batch):
            manifest.update(
                verified=True,
                variant="B2",
                session_id="isolated",
                analysis_id="a",
                checkout_sha="unit",
                index_sha256="unit",
                experiment={"raw_manifest": "test-only"},
            )
            return META

        with (
            TemporaryDirectory(dir=ROOT / "inputs", prefix="test_") as tmp,
            patch.object(provenance, "manual_frame", side_effect=isolated),
            patch.object(frame, "startup", return_value=FIELDS),
        ):
            folder = Path(tmp)
            write_json(folder / "experiment.json", {})
            write_csv(folder / "frames.csv", samples())
            write_csv(folder / "clock.csv", [dict(before=1, after=1)] * 10000)
            write_csv(folder / "events.csv", actions())
            args = argparse.Namespace(command="frame", variant="B2", test_only=False, batch=None,
                                      experiment=str(folder / "experiment.json"))
            out = folder / "report"
            self.assertEqual(cli.run_report(args, out)[0], 0)
            self.assertEqual(read_csv(out / "summary.csv")[0]["samples"], "300")
            for filename in ("frames.csv", "summary.csv", "metrics.csv"):
                row = read_csv(out / filename)[0]
                self.assertEqual((row["target"], row["gpu_scope"]), (B2_TARGET, "none"))
            self.assertIn(B2_TARGET, (out / "dashboard.html").read_text(encoding="utf-8"))
            self.assertEqual(
                set(read_json(out / "batch_entry.json")),
                {
                    "command", "variant", "session_id",
                    "analysis_id", "checkout_sha", "index_sha256",
                },
            )
            write_csv(folder / "frames.csv", samples()[:-1])
            self.assertEqual(cli.run_report(args, folder / "bad")[0], 2)
            self.assertFalse((folder / "bad/batch_entry.json").exists())

    def test_profile_report_counts_only_scored_available_intervals(self):
        """Use the real query reader and exporter, without creating any raw evidence."""
        meta = dict(META, mode="profile", gpu_scope=GPU_SCOPE)
        fields = dict(FIELDS, gpu_scope=GPU_SCOPE, counter_bits="64")
        rows = samples()
        for row in rows:
            del row["frame_ns"]
            row.update(dict.fromkeys(frame.CPU, 20), rebuilt=0)
        pairs = [dict(frame=i, stage=stage, start_ns=100, stop_ns=102, elapsed_ns=2,
                      available=1, read_frame=min(i + 8, 360), reason="")
                 for i in range(360) for stage in ("grid", "compute", "quad")]
        for i in (0, 60):
            pairs[3 * i].update(
                start_ns="", stop_ns="", elapsed_ns="", available=0,
                read_frame="", reason="GPU_PENDING",
            )
        with (
            TemporaryDirectory() as tmp,
            patch.object(provenance, "manual_frame", return_value=meta),
            patch.object(frame, "startup", return_value=fields),
        ):
            folder = Path(tmp)
            write_csv(folder / "frames.csv", rows)
            write_csv(folder / "events.csv", actions())
            write_csv(folder / "queries.csv", pairs)
            write_csv(folder / "clock.csv", [dict(before=1, after=1)] * 10000)
            manifest = dict(
                command="frame",
                variant="B2",
                session_id="isolated",
                analysis_id="unit",
                checkout_sha="unit",
                index_sha256="unit",
                experiment={"raw_manifest": "test-only"},
                scope="test",
                protocol="test",
                python="",
                platform="",
            )
            data = dict(manifest=manifest, issues=[], status="test")
            output = folder / "report"
            output.mkdir()
            frame.evaluate(folder / "experiment.json", None, data, output, None)
            self.assertIn(GPU_SCOPE, cli.report.html(data))
            stats = read_csv(output / "summary.csv")[0]
            self.assertEqual(stats["gpu_grid_ns_samples"], "299")
            self.assertEqual(stats["gpu_grid_ns_reason"], "GPU_PENDING")
            self.assertNotIn("fps", stats)
            self.assertEqual(read_csv(output / "frames.csv")[60]["gpu_grid_ns"], "")
            self.assertTrue(
                all(m["gpu_scope"] == GPU_SCOPE for m in read_csv(output / "metrics.csv"))
            )

    def test_batch_report_separates_five_timings_and_workload(self):
        """Exercise common CSV/HTML output without creating any renderer evidence."""
        run, metrics = frame.summarize(samples(), META, FIELDS, 1, 0)
        entries = [dict(command="frame", variant="B2", session_id=f"test{i}", analysis_id="unit",
                        checkout_sha="unit", index_sha256="unit") for i in range(6)]
        batch = dict(batch_id="test", sessions=entries)

        def child(args, target):
            name = target.parent.name
            current = dict(run, session_id=name, capture_id=name)
            values = metrics
            if name == "test5":
                current.update(mode="workload", eligible=False, P=30000)
                for key in frame.METRICS:
                    del current[key]
                values = [dict(metric="P", unit="rays", value=30000, samples=300, reason="")]
            manifest = dict(
                verified=True,
                experiment={"raw": current, "raw_manifest": "test-only"},
            )
            return 0, dict(
                manifest=manifest,
                frame_runs=[current],
                frame_metrics=values,
                issues=[],
            )

        with (
            TemporaryDirectory(dir=ROOT / "inputs", prefix="test_") as tmp,
            patch.object(cli, "run_report", side_effect=child),
        ):
            folder = Path(tmp)
            relative = (folder / "test.json").relative_to(ROOT).as_posix()
            data = dict(manifest=dict(inputs={relative: "unit"}))
            self.assertTrue(
                cli.evaluate_batch(argparse.Namespace(batch=relative), batch, folder, data),
            )
            rows = read_csv(folder / "summary.csv")
            self.assertEqual(len(rows), 6)
            self.assertEqual(rows[-1]["fps"], "")
            self.assertEqual(rows[-1]["P"], "30000")
            self.assertEqual([r["runs"] for r in read_csv(folder / "groups.csv")], ["5"] * 3)
            data["manifest"].update(
                command="batch", scope="test", protocol="test",
                python="", platform="",
            )
            data.update(status="test", issues=[])
            html = cli.report.html(data)
            self.assertIn("ĐỦ LƯỢT", html)
            self.assertIn("test5/frame/dashboard.html", html)
