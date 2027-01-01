"""FP64 controls and explicitly synthetic CSV round trip. No desktop or GPU is required.
Run python -m unittest discover -s src/blackhole-evaluation -v from the checkout.
"""
from copy import deepcopy
import csv
import math
import shutil
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core import initial, initial_protocol as protocol
from core.files import ROOT, RAYS, digest, read_json, write_json, write_csv
from core.reference import reference
from core.compare import COLUMNS

RAY_LIST = read_json(RAYS)
CAMERA = dict(
    position=[5., 0., 0.],
    right=[0., 0., -1.],
    up=[0., 1., 0.],
    forward=[-1., 0., 0.],
    fov_deg=60,
    aspect=4 / 3,
    tanHalfFov=math.tan(math.pi / 6),
)


def fixture(ray, physical=False, scale=1.):
    """All fixture positions lie on +x and rs = 1 m. Never use for measurements."""
    r, y, z = ray["origin"]
    dx, dy, dz = ray["direction"]
    f = 1 - 1 / r
    transverse = scale / math.sqrt(f) if physical else scale
    dt = scale / f if physical else scale * math.sqrt(dx * dx / f + dy * dy + dz * dz)
    return dict(
        x=r, y=y, z=z,
        dx=dx, dy=dy, dz=dz,
        r=r, theta=math.pi / 2, phi=0.,
        dr=scale * dx,
        dtheta=-transverse * dz / r,
        dphi=transverse * dy / r,
        E=f * dt,
        L=r * transverse * dy,
        dt_dL=dt,
        SagA_rs=1.,
        cpu_rs=1.,
        status="OK",
        reason="",
    )


class Physics(unittest.TestCase):
    def test_controls(self):
        for ray, s in zip(RAY_LIST, (1.25, 1., 1.16)):
            with self.subTest(case=ray["case"]):
                actual = initial.compare_ray(fixture(ray), ray)
                r = ray["origin"][0]
                self.assertAlmostEqual(actual["N0"], s / r)
                self.assertAlmostEqual(actual["eta"], 1 / r)
                self.assertAlmostEqual(actual["epsilon"], 1 - math.sqrt(1 - 1 / r))
                self.assertTrue(actual["reproduced"])
                self.assertFalse(actual["physical_pass"])
        circle = initial.compare_ray(fixture(RAY_LIST[1]), RAY_LIST[1])
        self.assertAlmostEqual(circle["dT_null"], math.sqrt(3))
        self.assertAlmostEqual(circle["dT_ref"], 3)
        self.assertNotAlmostEqual(circle["L"], circle["L_ref"])

    def test_camera(self):
        rs = 1.269e10
        camera = dict(CAMERA, position=[6.34194e10, 0., 0.])
        ray = initial.camera_ray(camera, 0, 0, rs)
        self.assertLess(ray["direction"][1], 0)
        self.assertGreater(ray["direction"][2], 0)
        actual = initial.compare_ray(fixture(ray), ray)
        self.assertAlmostEqual(actual["eta"], rs / 6.34194e10)
        self.assertAlmostEqual(actual["epsilon"], 1 - math.sqrt(1 - rs / 6.34194e10))

    def test_affine_and_phi(self):
        for ray in RAY_LIST:
            row = fixture(ray, physical=True, scale=3.)
            row["phi"] += 2 * math.pi
            actual = initial.compare_ray(row, ray)
            self.assertTrue(actual["physical_pass"])
            self.assertAlmostEqual(actual["N0"], 0.)
            self.assertAlmostEqual(actual["state_error"], 0.)
            self.assertGreater(actual["dT_error"], 0.)
            self.assertFalse(actual["reproduced"])

    def test_mapping_and_angular_units(self):
        ray = RAY_LIST[2]
        original = fixture(ray, physical=True)
        row = dict(original, dx=-original["dx"])
        result = initial.compare_ray(row, ray)
        self.assertTrue(result["null_pass"])
        self.assertFalse(result["mapping_pass"])
        row = dict(original, dphi=original["dphi"] * 10)
        self.assertFalse(initial.compare_ray(row, ray)["state_pass"])
        row = dict(original, dr=-original["dr"])
        self.assertFalse(initial.compare_ray(row, ray)["state_pass"])
        row = dict(
            original,
            SagA_rs=10.,
            x=50.,
            r=50.,
            dphi=original["dphi"] / 10,
            dtheta=original["dtheta"] / 10,
        )
        self.assertTrue(initial.compare_ray(row, ray)["physical_pass"])

    def test_domain(self):
        ray = RAY_LIST[0]
        for change in (
            dict(r=1.),
            dict(r=.9),
            dict(r=1 + protocol.LIMITS["domain"] / 2),
            dict(theta=0.),
            dict(x=0., z=5.),
            dict(dx=0.),
            dict(dr=0.),
            dict(E=0.),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                initial.compare_ray(dict(fixture(ray), **change), ray)

    def test_thresholds(self):
        ray = RAY_LIST[0]
        for factor in (.9999, 1.0001):
            row = fixture(ray, physical=True)
            row["phi"] = factor * protocol.LIMITS["state"]
            row["dy"] = factor * protocol.LIMITS["fp32"]
            row["dt_dL"] *= math.sqrt(1 - factor * protocol.LIMITS["eta"])
            result = initial.compare_ray(row, ray)
            for key in ("mapping_pass", "state_pass", "null_pass"):
                self.assertEqual(result[key], factor < 1, key)
            row = fixture(ray)
            row["E"] += factor * protocol.LIMITS["fp32"] * (1 - 1 / row["r"]) * 1.25
            self.assertEqual(initial.compare_ray(row, ray)["reproduced"], factor < 1)

    def test_reference_failure(self):
        row = dict(
            fixture(RAY_LIST[0]),
            case_id="radial",
            ray_id="0",
            input="directed",
            pixel_x="",
            pixel_y="",
            step="0",
            **{"lambda": "0"},
        )
        data = {"manifest": {"experiment": {"raw": {"expected": 1, "camera": CAMERA}}}}
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "NOT RUN"):
            initial.evaluate([row], RAY_LIST[:1], False, data, Path(tmp))
        self.assertIsNone(data["initial"]["checks"]["physics"])
        self.assertIsNone(data["initial"]["groups"][0]["dT_ref"])


def cli(*args):
    return subprocess.run(
        [sys.executable, ROOT / "blackhole_evaluation.py", *args],
        cwd=ROOT.parents[1],
        capture_output=True,
        encoding="utf-8",
    )


class EntryPoints(unittest.TestCase):
    def test_cpu_and_isolation(self):
        with (
            TemporaryDirectory(dir=ROOT / "inputs") as folder,
            TemporaryDirectory(dir=ROOT / "results") as output,
        ):
            out = str(Path(output).relative_to(ROOT) / "cpu")
            self.assertEqual(cli("cpu", "--out", out).returncode, 0)
            self.assertEqual(cli("cpu", "--out", out).returncode, 2)
            self.assertEqual(cli("cpu", "--out", "../escape").returncode, 2)
            self.assertEqual(cli("compare", "--variant", "B0", "--csv", "x").returncode, 2)
            self.assertEqual(cli("initial", "--variant", "B3", "--experiment", "x").returncode, 2)
            points = reference(RAY_LIST, read_json(ROOT / "configs/protocol.json"))[1]
            rows = []
            for name in ("radial", "circle", "inclined"):
                group = [p for p in points if p["case"] == name]
                for i, point in enumerate(group):
                    row = {k: point.get(k) for k in COLUMNS}
                    row.update(
                        accepted=i,
                        rejected=0,
                        rhs=6 * i,
                        reason="end" if i + 1 == len(group) else "running",
                        object=-1,
                    )
                    rows.append(row)
            path = Path(folder) / "fixture.csv"
            write_csv(path, rows)
            relative = path.relative_to(ROOT).as_posix()
            out = Path(output).relative_to(ROOT) / "compare"
            result = cli("compare", "--variant", "B2", "--csv", relative, "--out", out)
            self.assertEqual(result.returncode, 2)
            (ROOT / "results/fixtures").mkdir(exist_ok=True)
            with TemporaryDirectory(dir=ROOT / "results/fixtures") as tmp:
                out = Path(tmp).relative_to(ROOT) / "compare"
                result = cli(
                    "compare", "--test-only",
                    "--variant", "B2",
                    "--csv", relative,
                    "--out", out,
                )
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertTrue(read_json(ROOT / out / "manifest.json")["test_only"])


def write_fixture(path):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=protocol.HEADER)
        writer.writeheader()
        for i in range(protocol.WIDTH * protocol.HEIGHT + len(RAY_LIST)):
            j = i - protocol.WIDTH * protocol.HEIGHT
            if j < 0:
                x, y = i % protocol.WIDTH, i // protocol.WIDTH
                ray = initial.camera_ray(CAMERA, x, y, 1.)
                keys = ["camera", i, "camera", x, y]
            else:
                ray = RAY_LIST[j]
                keys = [ray["case"], j, "directed", "", ""]
            row = dict(zip(protocol.SPEC["keys"], keys + [0, 0]))
            row.update(fixture(ray))
            for k in protocol.SPEC["fp32"]:
                row[k] = format(row[k], ".9g")
            writer.writerow(row)


class Protocol(unittest.TestCase):
    def test_reject_payload(self):
        meta = dict(
            protocol.contract(RAY_LIST),
            source="fixture",
            run_id="fixture",
            session_id="fixture",
            camera=CAMERA,
            status="OK",
            exit_code=0,
        )
        with self.assertRaisesRegex(ValueError, "INITIAL_SOURCE"):
            protocol.validate(meta, RAY_LIST)
        protocol.validate(meta, RAY_LIST, test_only=True)
        for key, value in [("schema", "old"), ("units", {"r": "km"}), ("expected", 1)]:
            with self.assertRaises(ValueError):
                protocol.validate(dict(meta, **{key: value}), RAY_LIST)
        with TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "duplicate.json"
            bad_json.write_text('{"schema":0,"schema":1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                read_json(bad_json, strict=True)
            path = Path(tmp) / "initial.csv"
            path.write_bytes(b"test")
            meta["artifacts"] = {"initial.csv": dict(bytes=4, sha256=digest(path))}
            row = dict.fromkeys(protocol.HEADER, "1")
            row.update(zip(protocol.SPEC["keys"], ["camera", "0", "camera", "0", "0", "0", "0"]))
            row.update(status="OK", reason="")
            second = dict(row, ray_id="1", pixel_x="1")
            # Patch only disk decoding; retain the real hash, key, count and numeric validators.
            for rows in (
                [row],
                [row, row],
                [row, dict(second, step="1")],
                [row, dict(second, pixel_x="0")],
                [row, dict(second, dx="nan")],
                [row, dict(second, r="inf")],
                [row, dict(second, E="")],
                [dict(row, extra="1"), second],
                [dict(reversed(list(row.items()))), second],
            ):
                with (
                    patch.object(protocol, "read_csv", return_value=deepcopy(rows)),
                    self.assertRaises(ValueError),
                ):
                    protocol.read_payload(path, dict(meta, expected=2))
            path.write_bytes(b"edit")
            with self.assertRaisesRegex(ValueError, "INITIAL_HASH"):
                protocol.read_payload(path, meta)

    def test_offline_round_trip(self):
        # Exercise the same adapter and subprocess as GPU data, with a fixture-only manifest.
        sys.path.insert(0, str(ROOT.parents[1] / "benchmarks"))
        self.addCleanup(sys.path.pop, 0)
        from b0 import capture as adapter
        from common.session import inventory
        with (
            TemporaryDirectory(dir=ROOT / "inputs", prefix="fixture_") as inputs,
            TemporaryDirectory() as tmp,
        ):
            session = Path(tmp) / Path(inputs).name
            folder = session / "raw" / adapter.RUN
            folder.mkdir(parents=True)
            write_fixture(folder / "initial.csv")
            meta = dict(
                protocol.contract(RAY_LIST),
                session_id=session.name,
                run_id=adapter.RUN,
                source="fixture",
                status="OK",
                exit_code=0,
                camera=CAMERA,
                artifacts=inventory(folder),
            )
            write_json(folder / "manifest.json", meta)
            write_json(
                session / "index.json",
                dict(manifest_sha256=digest(folder / "manifest.json")),
            )
            dest = ROOT / "results/fixtures" / session.name
            dest.mkdir(parents=True)
            self.addCleanup(shutil.rmtree, dest)
            with patch("builtins.print"):
                self.assertEqual(adapter.analyze(session, "test", test_only=True), 1)
            report = dest / "test/initial"
            dashboard = read_json(report / "dashboard.json")
            self.assertEqual(
                dashboard["initial"]["checks"],
                dict(integrity=True, reference=True, reproduction=True, physics=False),
            )
            self.assertIn("FIXTURE", (report / "dashboard.html").read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                adapter.analyze(session, "test", test_only=True)
            exp = Path(inputs) / "test/initial/experiment.json"
            obj = read_json(exp)
            obj.pop("experiment_sha256")
            obj["initial"] = "../initial.csv"
            obj["experiment_sha256"] = protocol.seal(obj)
            write_json(exp, obj)
            self.assertEqual(
                cli(
                    "initial",
                    "--variant", "B0",
                    "--experiment", exp.relative_to(ROOT),
                    "--test-only",
                    "--out", dest.relative_to(ROOT) / "bad",
                ).returncode,
                2,
            )
            self.assertIn("EXPERIMENT_PATH", read_json(dest / "bad/dashboard.json")["issues"])
            with (folder / "initial.csv").open("ab") as stream:
                stream.write(b"x")
            with self.assertRaisesRegex(ValueError, "ARTIFACT_HASH"):
                adapter.verify(session, test_only=True)
