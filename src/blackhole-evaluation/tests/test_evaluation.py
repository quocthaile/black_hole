"""Dữ liệu timing dưới đây chỉ dùng để thử hàm, không phải phép đo."""
from copy import deepcopy
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core import grid, timing
from core.files import (ARCHIVE, ROOT, PROTOCOL, RAYS, read_csv, read_json,
                        local, write_csv)
from core.reference import reference
from core.compare import COLUMNS, compare
from core.convergence import sweep

P = read_json(PROTOCOL)


class GridTest(unittest.TestCase):
    def test_archive(self):
        check = grid.archive()
        self.assertTrue(check["passed"])
        self.assertEqual(len(check["cases"]), 22)
        self.assertEqual(check["totals"][1], dict(variant="B1", vbo=9, ebo=1, lookups=1))

    def test_damaged_output(self):
        for case, col, value in [
            ("x_only", "different_vertices", "1"),
            ("repeat_x", "grid_different_pixels", "1"),
            ("initial", "final_different_pixels", ""),
            ("static", "same_matrix", "0"),
            ("restore", "max_abs_dy_m", "nan"),
        ]:
            with self.subTest(case=case, col=col):
                rows = read_csv(ARCHIVE)
                rows[grid.DIAG.index(case)][col] = value
                self.assertFalse(grid.evaluate(rows, True)["passed"])

    def test_out_of_order(self):
        with self.assertRaises(ValueError):
            grid.evaluate(read_csv(ARCHIVE)[::-1], True)

    def test_new_schema(self):
        # Chỉ ghi dữ liệu kiểm thử trong thư mục tạm dành cho kiểm thử, không làm đầu vào timing.
        with TemporaryDirectory(dir=ROOT / "results") as d:
            paths = []
            manifest = {"B0": {"config": "A"}, "B1": {"config": "B"}, "shader_sha256": "f" * 64}
            for mode in ("diagnostic", "original"):
                rows = [r for r in read_csv(ARCHIVE) if r["mode"] == mode]
                for r in rows:
                    del r["check"]
                    r.update(
                        b0_state_sha256="a" * 64,
                        b1_state_sha256="a" * 64,
                        b0_config="A",
                        b1_config="B",
                        shader_sha256="f" * 64,
                    )
                    r.update(
                        b0_vertices=676,
                        b1_vertices=676,
                        b0_indices=2500,
                        b1_indices=2500,
                        status="MATCH",
                    )
                path = Path(d) / (mode + ".csv")
                write_csv(path, rows)
                paths.append(path)
            self.assertTrue(grid.fresh(paths, manifest)["passed"])
            rows[-1]["b1_vertices"] = 675
            write_csv(path, rows)
            self.assertFalse(grid.fresh(paths, manifest)["passed"])
            rows[-1]["b0_state_sha256"] = "d" * 64
            write_csv(path, rows)
            with self.assertRaises(ValueError):
                grid.fresh(paths, manifest)

    def test_outside(self):
        with self.assertRaises(ValueError):
            local("../src/out.csv")


class PhysicsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.pts = reference(read_json(RAYS), P)

    def rows(self):
        rows = []
        for name in ("radial", "circle", "inclined"):
            points = [x for x in self.pts if x["case"] == name]
            for i, p in enumerate(points):
                r = {k: str(p[k]) for k in COLUMNS if k in p}
                r.update(
                    accepted=str(i),
                    rejected="0",
                    rhs=str(i * 6),
                    object="-1",
                    reason="end" if i == len(points) - 1 else "running",
                )
                rows.append(r)
        return rows

    def test_reference(self):
        self.assertEqual(len(self.pts), 83)
        self.assertEqual([s["samples"] for s in self.summary], [33, 33, 4097])
        self.assertTrue(all(s["passed"] for s in self.summary))
        self.assertLess(max(s["max_exact"] for s in self.summary[:2]), 1e-11)
        self.assertAlmostEqual(self.pts[32]["r"], 4., places=12)

    def test_dp5_control(self):
        seq = sweep(self.pts, P["limits"])
        self.assertEqual(len(seq), 9)
        self.assertLess(seq[3]["max_xyz"], seq[0]["max_xyz"] / 1000)
        self.assertEqual(seq[-1]["rhs"], 4096 * 6)

    def test_wrap_phi(self):
        rows = self.rows()
        rows[47]["phi"] = str(float(rows[47]["phi"]) + 2 * pi)
        s, _ = compare("B2", rows, self.pts, P["limits"])
        self.assertTrue(all(r["passed"] for r in s))

    def test_wrong_lambda_or_stop(self):
        for i, key, value in [
            (5, "lambda", "0.162"),
            (32, "reason", "budget"),
            (6, "rhs", "0"),
            (5, "theta", "nan"),
            (62, "object", "1"),
        ]:
            rows = self.rows()
            rows[i][key] = value
            with self.assertRaises(ValueError):
                compare("B3", rows, self.pts, P["limits"])

    def test_wrong_state(self):
        rows = self.rows()
        rows[20]["dT"] = "1.0"
        rows[78]["phi"] = "0.01"
        s, _ = compare("B3", rows, self.pts, P["limits"])
        self.assertEqual([r["passed"] for r in s], [False, True, False])


def synthetic():
    m = dict(
        protocol=P["version"],
        scene="test",
        os="mock",
        cpu="mock",
        gpu="mock",
        driver="mock",
        build="mock",
        replay="mock",
        frame_scope="mock",
        clock="mock",
        vsync=False,
        compute=[200, 150],
        input_sha256="a" * 64,
        shader_sha256="b" * 64,
        grid_floor_ns=10,
    )
    for var, target in timing.TARGETS.items():
        m[var] = dict(config="test" + var, target=target, commit="c" * 40)
    rows = []
    for pid in range(5):
        for v in (["B0", "B1"] if pid % 2 == 0 else ["B1", "B0"]):
            for i in range(360):
                rows.append(
                    dict(
                        pair_id=str(pid),
                        run_id=f"{pid}-{v}",
                        variant=v,
                        scene="test",
                        config=m[v]["config"],
                        input_sha256=m["input_sha256"],
                        shader_sha256=m["shader_sha256"],
                        frame=str(i),
                        mode="timing",
                        trace="0",
                        frame_ms=str(i - 59 if i >= 60 else 9999),
                        cpu_grid_ns="200" if v == "B0" else "100",
                        gpu_ms="",
                        grid_rebuilt="1" if v == "B0" else "0",
                    )
                )
    return rows, m


class TimingTest(unittest.TestCase):
    def test_stats(self):
        rows, m = synthetic()
        t = timing.analyze(rows, m, P, True)
        self.assertTrue(t["passed"])
        self.assertEqual(t["runs"][0]["p99_ms"], 297)
        self.assertAlmostEqual(t["runs"][0]["fps"], 1000 / 150.5)
        self.assertEqual([x["median"] for x in t["comparisons"]], [2., 1., None])

    def test_incomplete(self):
        rows, m = synthetic()
        for r in [rows[:-1], rows[:-360], rows[:30] + rows[29:], rows[:720] + rows[1440:]]:
            with self.assertRaises(ValueError):
                timing.analyze(r, m, P, True)
        for key, value in [("trace", "1"), ("config", "bad"), ("shader_sha256", "bad")]:
            r = deepcopy(rows)
            r[101][key] = value
            with self.assertRaises(ValueError):
                timing.analyze(r, m, P, True)

    def test_block_speedup(self):
        rows, m = synthetic()
        for r, passed in [(rows, False), (rows[:-720], True)]:
            self.assertEqual(timing.analyze(r, m, P, passed)["ratios"], [])

    def test_noisy_grid(self):
        rows, m = synthetic()
        m["grid_floor_ns"] = 101
        t = timing.analyze(rows, m, P, True)
        self.assertEqual([s["median"] for s in t["comparisons"]], [None, 1., None])


if __name__ == "__main__":
    unittest.main()
