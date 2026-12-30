"""Check DP5(4) weights against SciPy and exercise the development GPU solver.

Run from src/blackhole-evaluation: python -m unittest tests.test_dp54 -v
The offline tests read shaders/geodesic.comp. Set AF_GL_TESTS=1 and point
AF_TEST_BUILD to a Release build for the optional EXE tests. Synthetic rays
and their CSVs live only in temporary FIXTURE directories, never in a batch.
"""
import os
import re
import subprocess
import unittest
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from core.b2 import CONTACT, STATE
from core.files import ROOT, read_csv
from core.targets import AF_TARGET
from scipy.integrate import RK45

REPO = ROOT.parents[1]


def shader_weights():
    """Read rational GLSL coefficients, not a second hardcoded tableau."""
    shader = (REPO / "shaders/geodesic.comp").read_text(encoding="utf-8")
    # Locate the final sum by its consumer, not by a comment or line number.
    code = re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", shader))
    fifth_order = code.split("nextState=offsetState(", 1)[0].rsplit("sum=zero;", 1)[-1]
    weights = [Fraction(0)] * 6
    difference = [Fraction(0)] * 7
    for body, function, values in ((fifth_order, "addSlope", weights),
                                   (code, "addDifference", difference)):
        pattern = rf"{function}\(\w+,(-?\d+)\.0/(\d+)\.0,k(\d)(?:,k7)?\);"
        rows = re.findall(pattern, body)
        if len(rows) != 5:
            raise AssertionError(f"Expected five nonzero explicit weights for {function}")
        for numerator, denominator, index in rows:
            values[int(index) - 1] = Fraction(int(numerator), int(denominator))
    # Each explicit term multiplies (ki - k7), so k7 has the opposite sum.
    difference[-1] = -sum(difference)
    return np.array(weights, dtype=float), np.array(difference, dtype=float)


class DormandPrince(unittest.TestCase):
    def test_fifth_order_and_embedded_difference(self):
        weights, difference = shader_weights()
        np.testing.assert_array_equal(weights, RK45.B)
        np.testing.assert_array_equal(difference, -RK45.E)

    def test_fp32_cancellation(self):
        # The two endpoint states round to the same float at this scale.
        # Taking the difference of the slopes first keeps the error visible.
        b5, difference = shader_weights()
        b5 = np.append(b5, 0.0)
        b4 = b5 - difference
        slopes = np.linspace(1.0, 1.01, 7, dtype=np.float32)
        h = np.float32(0.125)
        y0 = np.float32(1e4)
        fifth = y0 + h * np.dot(b5.astype(np.float32), slopes)
        fourth = y0 + h * np.dot(b4.astype(np.float32), slopes)
        self.assertEqual(fifth, fourth)
        direct = h * np.dot(difference.astype(np.float32), slopes - slopes[-1])
        expected = -h * np.dot(RK45.E, slopes)
        self.assertNotEqual(direct, 0)
        np.testing.assert_allclose(direct, expected, rtol=1e-5, atol=0)


@unittest.skipUnless(os.getenv("AF_GL_TESTS") == "1", "opt-in development Release + OpenGL 4.3")
class AdaptiveEdges(unittest.TestCase):
    def launch(self, config, cases):
        build = REPO / os.getenv("AF_TEST_BUILD", "build/af-release")
        exe = build / "bin/Release" / AF_TARGET / (AF_TARGET + ".exe")
        with TemporaryDirectory(prefix="FIXTURE-") as directory:
            folder = Path(directory)
            (folder / "cases.txt").write_text(cases, encoding="ascii")
            result = subprocess.run(
                [exe, "--config", config, "--trace", folder, "FIXTURE"],
                cwd=exe.parent,
                capture_output=True,
                timeout=90,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            steps = read_csv(folder / "steps.csv")
            trials = read_csv(folder / "attempts.csv")
        return (self.by_case(steps), self.by_case(trials))

    @staticmethod
    def by_case(stream):
        return {key: list(rows) for key, rows in groupby(stream, lambda row: row["case"])}

    def test_first_event_at_origin_tangent_tie_and_same_step_escape(self):
        # The final sphere is hit at lambda .004, before escape at .01.
        # Both events are in one accepted step for each solver.
        for normal, early, h in (("A", "C", 1 / 32), ("B", "D", 1 / 4)):
            cases = (f"inside {h} 1 5 0 0 1 0 0 0 0 1 5 0 0 .01\n"
                     f"tangent {h} 1 5 0 0 1 0 0 0 0 1 5.045 .01 0 .01\n"
                     f"tie {h} 1 5 0 0 1 0 0 0 0 2 5.05 0 0 .01 5.05 0 0 .01\n"
                     f"before {h} 1 39.99 0 0 1 0 0 0 0 1 39.995 0 0 .001\n")
            full, _ = self.launch(normal, cases)
            stopped, _ = self.launch(early, cases)
            self.assertEqual(len(stopped["inside"]), 1)
            self.assertEqual(stopped["inside"][0]["rhs"], "0")
            self.assertEqual(full["before"][-1]["reason"], "escape")
            for name, event_at in (
                ("inside", 0),
                ("tangent", .045),
                ("tie", .04),
                ("before", .004),
            ):
                with self.subTest(config=early, case=name):
                    last = stopped[name][-1]
                    self.assertEqual((last["event"], last["reason"], last["object"]),
                                     ("object", "object", "0"))
                    self.assertAlmostEqual(float(last["event_lambda"]), event_at, delta=5e-4)
                    for key in CONTACT:
                        self.assertEqual(last[key], full[name][-1][key])
                    self.assertLessEqual(len(stopped[name]), len(full[name]))

    def test_retries_do_not_commit_a_false_hit(self):
        # h=.25 crosses the horizon on the first trial. One sphere is
        # reachable after a retry; the other lies behind the capture surface.
        steps, trials = self.launch("D", (
            "reachable .25 1 1.1 0 0 -1 0 0 0 0 1 1.08 0 0 .001\n"
            "hidden .25 1 1.1 0 0 -1 0 0 0 0 1 1.01 0 0 .001\n"))
        for name, expected in (("reachable", "object"), ("hidden", "capture")):
            self.assertEqual(steps[name][-1]["event"], expected)
            self.assertEqual(trials[name][0]["reason"], "horizon")
            self.assertTrue(0 < int(trials[name][0]["rhs"]) < 7)
            for previous, current, trial in zip(
                steps[name][:-1], steps[name][1:], trials[name], strict=True
            ):
                self.assertEqual(int(current["rhs"]), int(previous["rhs"]) + int(trial["rhs"]))
                if trial["accepted"] == "0":
                    for key in ["lambda", *STATE, "accepted", "sphere_tests", *CONTACT]:
                        self.assertEqual(current[key], previous[key])
                    self.assertEqual(int(current["rejected"]), int(previous["rejected"]) + 1)

        # With ET off, later rejections must also preserve a *nonempty* hit.
        stored, _ = self.launch("B", "inside .25 1 1.1 0 0 -1 0 0 0 0 1 1.1 0 0 .001\n")
        rows = stored["inside"]
        self.assertEqual(rows[0]["event"], "object")
        self.assertEqual(rows[-1]["reason"], "capture")
        self.assertGreater(int(rows[-1]["rejected"]), 0)
        for row in rows[1:]:
            for key in CONTACT:
                self.assertEqual(row[key], rows[0][key])

    def test_error_threshold_zero_and_short_final_step(self):
        # Two radial trials straddle the acceptance threshold at h=1/4.
        # The third ray has constant FP32 slopes; growth is bounded even at e=0.
        steps, trials = self.launch("B", (
            "above .25 .25 1.806 0 0 -1 0 0 0 0 0\n"
            "below .25 .25 1.812 0 0 -1 0 0 0 0 0\n"
            "constant .03125 1 1e10 0 0 -1 0 0 0 0 0\n"
            "short .25 .250003 5 0 0 1 0 0 0 0 0\n"))
        for name, decision in (("above", "0"), ("below", "1")):
            trial = trials[name][0]
            self.assertEqual(trial["accepted"], decision)
            self.assertLess(abs(float(trial["error"]) - 1), .05)
            self.assertEqual(float(trial["error"]) <= 1, decision == "1")
        self.assertEqual(float(trials["constant"][0]["error"]), 0)
        self.assertEqual(float(trials["constant"][1]["h"]), .125)
        last = steps["short"][-1]
        self.assertTrue(0 < float(last["h"]) < 1 / 65536)
        self.assertEqual((last["lambda"], last["reason"]), (last["target"], "end"))

    def test_terminal_errors_and_budget(self):
        # The distant, nearly axial ray reaches the pole at lambda ~600.
        # A trial below half a FP32 ulp can no longer advance lambda.
        steps, trials = self.launch("B", (
            "overflow .25 1 1e30 0 0 -1 0 0 0 0 0\n"
            "minimum .25 1 .00051 0 5 -1 0 0 0 0 0\n"
            "stagnant .25 1500 600 0 20 -1 0 0 0 0 0\n"
            "budget .25 5000 3000 0 0 -1 0 0 0 0 0\n"))
        self.assertEqual(steps["overflow"][0]["reason"], "nonfinite")
        self.assertEqual(steps["minimum"][-1]["reason"], "step_underflow")
        self.assertEqual(float(steps["minimum"][-1]["h"]), 1 / 65536)
        self.assertEqual(trials["minimum"][-1]["accepted"], "0")
        self.assertEqual(steps["stagnant"][-1]["reason"], "no_progress")
        self.assertEqual(trials["stagnant"][-1]["rhs"], "0")
        self.assertEqual(steps["stagnant"][-1]["lambda"], steps["stagnant"][-2]["lambda"])
        last = steps["budget"][-1]
        self.assertEqual((last["reason"], last["accepted"]), ("budget", "8192"))
        self.assertLess(float(last["lambda"]), float(last["target"]))
