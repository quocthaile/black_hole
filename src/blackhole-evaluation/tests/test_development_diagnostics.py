"""FIXTURE protocol tests and optional checks of a real development EXE.

Inputs: tracked configuration files; AF_GL_TESTS=1 also needs a Release build
under AF_TEST_BUILD. Only temporary outputs; these tests never create a session.
Example from src/blackhole-evaluation: python -m unittest tests.test_development_diagnostics -v
"""
from copy import deepcopy
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from core import b2
from core.development import config as af_config, evaluate as af
from core.development import images as af_images, trace as af_trace
from core.files import PROTOCOL, RAYS, ROOT, read_json, write_csv

RAYS_DATA = read_json(RAYS)


class TrialReader(unittest.TestCase):
    def test_cases(self):
        for label in af_config.FLAGS:
            settings = af_config.settings(label)
            lines = af_trace.inputs(RAYS_DATA, settings).splitlines()
            count = 8 if settings["adaptiveEnabled"] else 16
            self.assertEqual(lines, b2.inputs(RAYS_DATA).splitlines()[:count])

    def test_development_trace_step_does_not_fall_back_to_b2(self):
        settings = dict(af_config.settings("A"), h=1 / 64)
        lines = af_trace.inputs(RAYS_DATA, settings).decode().splitlines()
        count = len(b2.cases(RAYS_DATA))
        self.assertEqual([float(line.split()[1]) for line in lines],
                         [1 / 64] * count + [1 / 128] * count)

    def test_object_limit_is_not_the_shader_array_length(self):
        from unittest.mock import patch

        with patch.dict(af_config.SPEC, maxObjects=2):
            self.assertEqual(af_config.settings("A")["maxObjects"], 2)
        with patch.dict(af_config.SPEC, maxObjects=17):
            with self.assertRaisesRegex(ValueError, "AF_OBJECT_LAYOUT"):
                af_config.settings("A")

    def setUp(self):
        # One artificial rejection followed by two accepted half steps.
        # e=(0.9/0.5)^5 gives a factor of 0.5. A retry cannot grow.
        self.settings = af_config.settings("B")
        self.h = 1 / 32
        self.ray = dict(case="FIXTURE", end=self.h, spheres=[])
        retry = self.h / 2
        row = dict.fromkeys(b2.HEADER, "0")
        row.update(case="FIXTURE", target=self.h, h=self.h, r=5, theta=1.5, dT=1,
                   reason="running", event="running", event_lambda="-1", object="-1")
        rejected = dict(row, rhs=7, rejected=1)
        first = dict(rejected, accepted=1, h=retry, rhs=14)
        first["lambda"] = retry
        last = dict(first, accepted=2, rhs=21, reason="end")
        last["lambda"] = self.h
        self.rows = [row, rejected, first, last]
        self.trials = [
            dict(
                case="FIXTURE", attempt=1, h=self.h, error=1.8**5,
                accepted="0", rhs=7, reason="error_too_large",
            ),
            dict(
                case="FIXTURE", attempt=2, h=retry, error=0,
                accepted="1", rhs=7, reason="running",
            ),
            dict(
                case="FIXTURE", attempt=3, h=retry, error=1,
                accepted="1", rhs=7, reason="running",
            ),
        ]

    def validate(self, rows, trials):
        af_trace.check_trace(rows, iter(trials), self.ray, self.h, self.settings)

    def test_rollback_and_counters(self):
        self.validate(self.rows, self.trials)
        for key, value in [
            ("lambda", .1), ("accepted", 1), ("rejected", 0), ("rhs", 6),
            ("r", 4.9), ("T", "nan"), ("dphi", 1), ("event", "disk"), ("alpha", 1),
            ("object", "0"), ("sphere_tests", 1), ("stage", "1"), ("reason", "budget"),
        ]:
            rows = deepcopy(self.rows)
            rows[1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.validate(rows, self.trials)
        for i, key, value in [
            (0, "error", 1), (0, "attempt", 0), (1, "h", self.h), (1, "rhs", 6),
            (1, "accepted", "0"), (2, "error", 1.0000001), (2, "error", "inf"),
        ]:
            trials = deepcopy(self.trials)
            trials[i][key] = value
            with self.subTest(i=i, key=key), self.assertRaises(ValueError):
                self.validate(self.rows, trials)
        for bad in (self.rows[1:], self.rows[:-1], self.rows[::-1], self.rows + self.rows):
            with self.assertRaises(ValueError):
                self.validate(bad, self.trials)

    def test_trial_limits(self):
        self.settings["maxAttempts"] = 2
        with self.assertRaisesRegex(ValueError, "ATTEMPT_BUDGET"):
            self.validate(self.rows, self.trials)
        self.settings.update(maxAttempts=4, h_min=self.h)
        with self.assertRaisesRegex(ValueError, "NO_RETRY"):
            self.validate(self.rows, self.trials)

    def test_partial_failure_and_retry(self):
        rejected = dict(self.rows[1], stage=4, rhs=3)
        trial = dict(self.trials[0], error="", reason="horizon", rhs=3)
        self.assertEqual(
            af_trace.check_trial(rejected, self.rows[0], trial, 1, True, 0), (False, None)
        )
        with self.assertRaisesRegex(ValueError, "PARTIAL_RHS"):
            af_trace.check_trial(rejected, self.rows[0], dict(trial, rhs=7), 1, True, 0)
        with self.assertRaisesRegex(ValueError, "PARTIAL_RHS"):
            af_trace.check_trial(
                dict(rejected, rhs=4), self.rows[0], dict(trial, rhs=4), 1, True, 0
            )
        with self.assertRaisesRegex(ValueError, "AF_NO_PROGRESS"):
            af_trace.check_trial(
                dict(rejected, rhs=0, stage=0),
                self.rows[0],
                dict(trial, reason="no_progress", rhs=0),
                1,
                True,
                0,
            )
        with self.assertRaisesRegex(ValueError, "AF_NO_RETRY"):
            self.validate(
                [self.rows[0], dict(rejected, rhs=0, stage=1), *self.rows[2:]],
                [dict(trial, rhs=0), *self.trials[1:]],
            )
        with self.assertRaisesRegex(ValueError, "REJECT"):
            af_trace.check_trial(rejected, self.rows[0], trial, 1, False, 0)

    def test_frozen_first_contact_not_stop(self):
        left = {("h", "FIXTURE"): self.rows}
        right = {("h", "FIXTURE"): self.rows[:-1]}
        early, diff = af.row_differences(left, right, snapshot=False)
        self.assertFalse(diff)
        self.assertEqual(early[0]["steps_delta"], -1)
        right = deepcopy(left)
        right["h", "FIXTURE"][1]["r"] = "7"
        report, diff = af.row_differences(left, right, snapshot=True)
        self.assertEqual(report[0]["first"], "1:r")
        self.assertEqual(diff[0]["actual"], "7")


class ImageReader(unittest.TestCase):
    def test_no_partial_fixed_rhs_after_a_terminal_hit(self):
        row = dict(frame=0, height=1, width=1)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "0.rgba").write_bytes(bytes(4))
            for event, label in ((1, "A"), (4, "A"), (2, "C"), (3, "E")):
                pixel = np.array([event, 0 if event == 3 else -1, 2, 13], dtype="<i4")
                pixel.tofile(folder / "0.map")
                with (
                    self.subTest(event=event),
                    self.assertRaisesRegex(ValueError, "AF_IMAGE_RHS"),
                ):
                    af_images.read_frame(folder, row, af_config.settings(label))

    def test_filters_and_differences(self):
        rgb = np.array([[[0], [100]]], dtype=np.uint8)
        self.assertEqual(af_images.bilinear(rgb, (4, 1)).ravel().tolist(), [0, 25, 75, 100])
        self.assertEqual(af_images.nearest(rgb, (4, 1)).ravel().tolist(), [0, 0, 100, 100])
        color = np.zeros((150, 200, 4), dtype=np.uint8)
        labels = np.zeros(color.shape, dtype=np.int32)
        edited, changed = color.copy(), labels.copy()
        edited[4, 5, 3] = 255
        changed[0, 0] = [3, 1, -2, -14]
        result = af_images.compare_frame((color, labels), (edited, changed), True)
        self.assertFalse(result["passed"])
        self.assertEqual(
            (result["first_x"], result["first_y"], result["max_delta"]), (5, 4, 255)
        )
        self.assertEqual(result["mae_rgb"], 0)
        self.assertEqual(result["event_fraction"], 1 / 30000)
        self.assertEqual(result["id_fraction"], 1 / 30000)
        self.assertEqual(
            (result["fewer_steps"], result["steps_delta"], result["rhs_delta"]), (1, -2, -14)
        )
        reduced = af_images.compare_frame(
            (color, labels), (color[::2, ::2], labels[::2, ::2]), False
        )
        self.assertIsNone(reduced["passed"])
        self.assertIsNone(reduced["rgba_pixels"])

    def test_scalability_label_sampling(self):
        for w, h in ((100, 75), (48, 36), (160, 120), (80, 60),
                     (200, 150), (320, 240), (400, 300)):
            with self.subTest(grid=(w, h)):
                labels = np.arange(w*h, dtype=np.int32).reshape(h, w)
                actual = af_images.nearest(labels, (800, 600))
                self.assertEqual(actual.shape, (600, 800))
                self.assertEqual(actual.dtype, labels.dtype)
                if 800 % w == 0 and 600 % h == 0:
                    expected = labels.repeat(600//h, axis=0).repeat(800//w, axis=1)
                    np.testing.assert_array_equal(actual, expected)
                else:
                    self.assertEqual(np.unique(actual).size, w*h)
                    for y in (0, 2, 99, 299, 300, 599):
                        for x in (0, 2, 7, 399, 400, 799):
                            self.assertEqual(actual[y, x], labels[int((y+.5)*h/600),
                                                                   int((x+.5)*w/800)])
        for shape in ((0, 1), (1, 0), (601, 1), (1, 801)):
            with self.assertRaisesRegex(ValueError, "AF_DISPLAY_SIZE"):
                af_images.nearest(np.empty(shape), (800, 600))

    def test_path_and_stale_writes(self):
        settings = af_config.settings("F")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rows = []
            for frame in af_config.IMAGE_FRAMES:
                width, height = settings["lod_compute" if af_config.moving(frame) else "compute"]
                values = [frame, *af_config.path_pose(frame), width, height]
                rows.append(dict(zip(af_images.FRAME_COLUMNS, values, strict=True)))
                (folder / f"{frame}.rgba").write_bytes(bytes(width * height * 4))
                (folder / f"{frame}.map").write_bytes(bytes(width * height * 16))
            write_csv(folder / "frames.csv", rows)
            verified = af_images.frames(folder, settings)
            self.assertEqual([r["width"] for r in verified].count(str(settings["lod_compute"][0])), 6)
            with self.assertRaisesRegex(ValueError, "IMAGE_OBJECT"):
                af_images.read_frame(folder, rows[0], settings)
            with self.assertRaisesRegex(ValueError, "IMAGE_LOD"):
                af_images.frames(folder, af_config.settings("D"))
            rows[1]["radius"] = 1
            write_csv(folder / "frames.csv", rows)
            with self.assertRaisesRegex(ValueError, "PATH_POSE"):
                af_images.frames(folder, settings)
            rows[1]["radius"] = af_config.path_pose(89)[2]
            write_csv(folder / "frames.csv", rows)
            (folder / "90.map").write_bytes(bytes(settings["compute"][0] * settings["compute"][1] * 16))
            with self.assertRaisesRegex(ValueError, "IMAGE_LENGTH"):
                af_images.frames(folder, settings)


@unittest.skipUnless(os.getenv("AF_GL_TESTS") == "1", "opt-in development Release + OpenGL 4.3")
class DevelopmentGL(unittest.TestCase):
    def setUp(self):
        build = ROOT.parents[1] / os.getenv("AF_TEST_BUILD", "build/af-release")
        self.exe = build / "bin/Release/BlackHole3D/BlackHole3D.exe"
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def launch(self, label, mode, tolerance="default"):
        settings = af_config.settings(label, tolerance)
        folder = self.base / (label + "-" + tolerance)
        folder.mkdir()
        args = [self.exe, "--config", label]
        if tolerance != "default":
            args += ["--tolerance", tolerance]
        if mode == "trace":
            (folder / "cases.txt").write_bytes(af_trace.inputs(RAYS_DATA, settings))
        proc = subprocess.run(
            [*args, "--" + mode, folder, "test"],
            cwd=self.exe.parent,
            capture_output=True,
            check=False,
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return folder, dict(config=label, settings=settings, tolerance=tolerance)

    def test_trace_and_tolerance_sweep(self):
        cases = [(key, "default") for key in af_config.FLAGS]
        cases.extend([("B", "tight"), ("B", "loose")])
        for label, tolerance in cases:
            with self.subTest(label=label, tolerance=tolerance):
                folder, meta = self.launch(label, "trace", tolerance)
                traces = af_trace.read_traces(folder, RAYS_DATA, meta["settings"])
                data = dict(manifest={}, af={})
                self.assertTrue(
                    af_trace.score(traces, RAYS_DATA, read_json(PROTOCOL), meta, data, folder)
                )
                for level in af_trace.levels(meta["settings"]):
                    self.assertEqual(len(af_trace.checkpoints(traces, level, RAYS_DATA)), 83)
                self.assertFalse((folder / "b2_lock.json").exists())

    def test_cli_validates_matrix_before_launch(self):
        flags = ["--adaptiveEnabled", "1", "--earlyTerminationEnabled", "1", "--lodEnabled", "1"]
        for args in (
            ["--config", "G"],
            ["--config", "A", *flags],
            ["--config", "B", "--config", "C"],
            flags[:4],
            [*flags[:3], "0", *flags[4:]],
            [flags[0], "0", flags[2], "0", *flags[4:]],
            [flags[0], "2", *flags[2:]],
            ["--config", "A", "--manual-frame", "FIXTURE"],
            ["--config", "A", "--tolerance", "tight"],
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [self.exe, *args], cwd=self.exe.parent, timeout=10, capture_output=True
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(b"OpenGL", result.stdout)
        # A small real dispatch checks both default A and the complete flag form.
        for label, args in (("A", []), ("F", flags)):
            folder = self.base / label
            folder.mkdir()
            (folder / "cases.txt").write_text(
                "sample 0.03125 1 5 0 0 1 0 0 0 0 0\n", encoding="ascii"
            )
            result = subprocess.run(
                [self.exe, *args, "--trace", folder, "FIXTURE"],
                cwd=self.exe.parent,
                capture_output=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            startup = (folder / "startup.txt").read_text(encoding="utf-8").splitlines()
            self.assertIn("flags=" + af_config.FLAGS[label], startup)

    def test_image_pairs_and_recovery(self):
        sessions = {label: self.launch(label, "images") for label in af_config.FLAGS}
        for left, right in ("AC", "BD", "CE", "DF"):
            with self.subTest(pair=left + right):
                base_folder, base_meta = sessions[left]
                folder, meta = sessions[right]
                rows = af_images.score(folder, meta, (base_meta, base_folder / "manifest.json"))
                for row in rows:
                    self.assertEqual(row["no_event"], 0, row)
                    if row["P"] == 30000:
                        self.assertTrue(row["passed"], row)
                    else:
                        self.assertIsNone(row["passed"], row)
                        self.assertIsNotNone(row["mae_rgb"], row)
                if right in ("C", "D"):
                    self.assertTrue(any(r["fewer_steps"] > 0 for r in rows))
