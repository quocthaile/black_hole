"""FIXTURE: verify the A–F frame reader, not renderer timing or GPU correctness.

No input files or published reports. The tests write startup text in a temporary
directory only. From src/blackhole-evaluation: python -m unittest tests.test_frame_development
"""
from copy import deepcopy
from math import prod
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core import frame, provenance
from core.development import config as af_config
from core.files import read_csv, write_csv
from core.targets import B2_TARGET, FRAME_SCHEMA


def fixture(label="F", mode="timing"):
    return dict(
        schema=af_config.FRAME_SCHEMA,
        variant=af_config.VARIANT,
        target=af_config.TARGET,
        executable="BlackHole3D.exe",
        settings=af_config.settings(label),
        session_id="FIXTURE-" + label,
        capture_id="FIXTURE-" + label,
        source="FIXTURE",
        capture_mode="manual",
        scene="path",
        camera_path="path-v1",
        mode=mode,
        build_id="FIXTURE",
        gpu_scope="none",
        machine={
            "machine_id": "FIXTURE",
            "ac": "Online",
            "driver": "FIXTURE",
            "power_plan": "FIXTURE",
        },
        runtime_hash={},
        checkout_sha="FIXTURE",
        shader_sha256="FIXTURE",
        driver_override=None,
        build_files={"source/src/black_hole.cpp": {"sha256": "FIXTURE"}},
    )


def startup(meta):
    """Serialize the same FP32 UBO rows that the C++ preflight would read."""
    controls = meta["settings"]
    controller = ["atol", "rtol", "h_min", "h_max", "safety", "minFactor", "maxFactor"]
    values = [controls["maxAttempts"], *(af_config.fp32(controls[k]) for k in controller), 0]
    fields = {
        k: meta[k]
        for k in ("capture_id", "target", "gpu_scope", "mode", "scene", "build_id", "camera_path")
    }
    fields.update(
        configuration="Release",
        window="800,600",
        framebuffer="800,600",
        viewport="0,0,800,600",
        compute=",".join(map(str, controls["compute"])),
        local_size="16,16,1",
        steady=1,
        double_buffer=1,
        ubo1="144,144",
        ubo2="16,16",
        ubo3="528,528",
        objects=3,
        fov_deg=60,
        gravity=0,
        event_flags=0,
        gl_error=0,
        glfw_error=0,
        shader_spheres=2,
        host_sha256="FIXTURE",
        image="manual-frame-v3/BlackHole3D/Release/FIXTURE",
        shader_camera="0.03125,8192,1.0625,40,0," + ",".join(controls["flags"]),
        shader_controller=",".join(map(str, values)),
        flags=controls["flags"],
        shader_projection="0.57735027,1.3333333",
        shader_disk="2.2,5.2",
        rs_m=1,
        af_configuration=controls["configuration"],
        msvc=1,
        gl_vendor="test",
        gl_version="test",
        gl_renderer="test",
        glsl_version="test",
        changed_frames=120,
        swap_requested=0,
        swap_error=0,
        swap_first=0,
        swap_last=0,
    )
    for key in (*frame.b2.FLAGS, "h", "captureRadius", "escapeRadius", "maxSteps", "maxObjects"):
        fields[key] = float(controls[key])
    for index in range(3):
        fields[f"object.{index}"] = str(int(index == 2)) + ",1,0,0,0,1,0,0,0,1"
    fields["azimuth"], fields["elevation"], fields["radius"] = af_config.path_pose(0)
    return {key: str(value) for key, value in fields.items()}


def samples(meta):
    """The coarse grid carries a deliberately different cost per ray."""
    rows = []
    controls = meta["settings"]
    for i in range(360):
        coarse = controls["lodEnabled"] and (90 <= i < 150 or 210 <= i < 270)
        azimuth, elevation, radius = af_config.path_pose(i)
        w, h = controls["lod_compute" if coarse else "compute"]
        row = dict(
            frame=i,
            warmup=int(i < 60),
            width=800, height=600,
            fb_width=800, fb_height=600,
            compute_width=w,
            compute_height=h,
            azimuth=azimuth, elevation=elevation, radius=radius,
            horizontal_moves=0, gravity=0, event_flags=0,
        )
        if meta["mode"] == "workload":
            p = w * h
            accepted = p * (2 if coarse else 1)
            rejected = p if controls["adaptiveEnabled"] else 0
            rhs = 7 * accepted + 3 * rejected if controls["adaptiveEnabled"] else 6 * accepted
            row.update(P=p, M=2, accepted=accepted, rejected=rejected, rhs=rhs,
                       sphere_tests=2 * (accepted + p), errors=0, budget=0)
            row.update(dict.fromkeys(frame.STOPS, 0), stop_escape=p)
        else:
            row.update(frame_ns=(i + 1) * 1000)
        rows.append(row)
    return rows


def inspect_startup(folder, meta, fields, **changes):
    contents = "".join(f"{k}={v}\n" for k, v in (fields | changes).items())
    (folder / "startup.txt").write_text(contents, encoding="utf-8")
    return frame.startup(folder, meta)


class DevelopmentFrames(unittest.TestCase):
    def test_no_fixture_wrong_schema_exe_or_relabel(self):
        meta = fixture()
        with self.assertRaisesRegex(ValueError, "FRAME_SOURCE"):
            frame.check_source(meta)
        renderer = dict(meta, source="renderer")
        frame.check_source(renderer)
        for change in (dict(target=B2_TARGET), dict(schema=FRAME_SCHEMA), dict(variant="B3"),
                       dict(executable=B2_TARGET + ".exe"), dict(camera_path="manual"),
                       dict(settings=dict(meta["settings"], flags="101")),
                       dict(settings=dict(meta["settings"], adaptiveEnabled=1))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                frame.check_source(dict(renderer, **change))

    def test_ubo_actual_flags_and_controller_are_checked(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for label in af_config.FLAGS:
                meta = fixture(label)
                fields = startup(meta)

                self.assertEqual(
                    inspect_startup(folder, meta, fields)["flags"],
                    af_config.FLAGS[label],
                )
                for change in (
                    dict(ubo1="112,112"),
                    dict(flags="001"),
                    dict(shader_camera="0,0,0,0,0,0,0,0"),
                    dict(shader_controller="16384,1e-7,1e-8,0,1,1,1,4,0"),
                ):
                    with self.subTest(label=label, change=change), self.assertRaises(ValueError):
                        inspect_startup(folder, meta, fields, **change)

    def test_path_restores_resolution_and_no_mouse_motion_is_invented(self):
        keys = set()
        conditions = set()
        for label in af_config.FLAGS:
            meta = fixture(label)
            rows, fields = samples(meta), startup(meta)
            changed = frame.validate(rows, "timing", "path", fields, meta["settings"])
            self.assertEqual(changed, 120)
            self.assertTrue(all(rows[i]["lod_level"] == "full" for i in (0, 89, 150, 209, 270)))
            if label in ("E", "F"):
                for i in (90, 149, 210, 269):
                    groups = tuple((n + 15) // 16 for n in meta["settings"]["lod_compute"])
                    self.assertEqual((rows[i]["groups_x"], rows[i]["groups_y"]), groups)
            run, _ = frame.summarize(rows, meta, fields, 1, changed)
            self.assertEqual(run["coarse_frames"], 120 if label in ("E", "F") else 0)
            self.assertFalse(run["eligible"])  # No real driver evidence.
            keys.add(run["pair_conditions"])
            conditions.add(run["conditions"])
        self.assertEqual((len(keys), len(conditions)), (1, 6))

    def test_altered_path_and_stale_grid_are_rejected(self):
        meta = fixture()
        w, h = meta["settings"]["lod_compute"]
        for i, change in ((90, dict(azimuth=0)), (90, dict(horizontal_moves=1)),
                          (150, dict(compute_width=w, compute_height=h)),
                          (61, dict(event_flags=8)), (210, dict(compute_width=112))):
            rows = samples(meta)
            rows[i].update(change)
            with self.subTest(i=i, change=change), self.assertRaises(ValueError):
                frame.validate(rows, "timing", "path", startup(meta), meta["settings"])

    def test_workload_weighted_by_rays_and_histograms(self):
        meta = fixture("F", "workload")
        fields, rows = startup(meta), samples(meta)
        changed = frame.validate(rows, "workload", "path", fields, meta["settings"])
        run, _ = frame.summarize(rows, meta, fields, 1, changed)
        full = 180 * prod(meta["settings"]["compute"])
        coarse = 120 * prod(meta["settings"]["lod_compute"])
        self.assertAlmostEqual(run["steps_per_ray"], (full + 2 * coarse) / (full + coarse))
        self.assertAlmostEqual(run["rhs_per_ray"], (10 * full + 17 * coarse) / (full + coarse))
        self.assertNotIn("fps", run)
        bins = [
            dict(counter="accepted", value=1, rays=full),
            dict(counter="accepted", value=2, rays=coarse),
            dict(counter="rhs", value=10, rays=full),
            dict(counter="rhs", value=17, rays=coarse),
        ]
        frame.check_distribution(bins, rows, meta["settings"])
        for broken in (bins[1:], bins + bins, [*bins[:-1], dict(bins[-1], value=18)]):
            with self.assertRaises(ValueError):
                frame.check_distribution(broken, rows, meta["settings"])

    def test_each_solver_rejects_impossible_counts(self):
        for label in af_config.FLAGS:
            meta = fixture(label, "workload")
            row = samples(meta)[90]
            frame.workload(deepcopy(row), meta["settings"])
            for change in (dict(P=33280), dict(stop_escape=0), dict(budget=1), dict(errors=1),
                           dict(rhs=1), dict(rejected=10**9), dict(sphere_tests=0)):
                with self.subTest(label=label, change=change), self.assertRaises(ValueError):
                    frame.workload(dict(row, **change), meta["settings"])
            if not meta["settings"]["adaptiveEnabled"]:
                with self.assertRaises(ValueError):
                    frame.workload(dict(row, rejected=1), meta["settings"])

    def test_camera_button_without_pose_change_does_not_force_lod(self):
        meta = fixture()
        fields = dict(startup(meta), changed_frames=1)
        rows = samples(meta)
        for i, row in enumerate(rows):
            w, h = meta["settings"]["lod_compute" if i == 100 else "compute"]
            row.update(
                azimuth=0 if i < 100 else 0.125,
                horizontal_moves=int(i >= 100),
                compute_width=w,
                compute_height=h,
            )
        frame.validate(rows, "timing", "camera", fields, meta["settings"])
        self.assertEqual(rows[101]["lod_level"], "full")
        meta.update(camera_path="manual", scene="camera")
        run, _ = frame.summarize(rows, meta, fields, 1, 1)
        self.assertIn("MANUAL_CAMERA_PATH", run["reason"])

    def test_temporary_export_checks_requested_variant_and_signals_missing_f9(self):
        # Mock only the provenance boundary. This temporary folder has no
        # signed index, raw session, driver proof or real batch membership.
        meta = dict(fixture(), source="renderer", utc="1970-01-01T00:00:00+00:00")
        manifest = dict(command="frame", variant="development", session_id=meta["session_id"],
                        analysis_id="FIXTURE", checkout_sha="FIXTURE", index_sha256="FIXTURE",
                        experiment={"raw_manifest": "FIXTURE"}, requested_variant="B2")
        data = {"manifest": manifest, "issues": []}
        actions = [dict(event=action, utc_ms=i, frame_count=0 if i < 2 else 360)
                   for i, action in enumerate(("READY", "F8", "READY_TO_SAVE", "F9", "END"))]
        with (
            TemporaryDirectory() as temp,
            patch.object(provenance, "manual_frame", return_value=meta),
        ):
            folder = Path(temp)
            out = folder / "report"
            out.mkdir()
            inspect_startup(folder, meta, startup(meta))
            write_csv(folder / "frames.csv", samples(meta))
            write_csv(folder / "clock.csv", [dict(before=1, after=1)] * 10000)
            write_csv(folder / "events.csv", actions[:3] + actions[4:])
            config = folder / "experiment.json"
            with self.assertRaisesRegex(ValueError, "FRAME_CLI_VARIANT"):
                frame.evaluate(config, None, data, out, None)
            manifest["requested_variant"] = af_config.VARIANT
            with self.assertRaisesRegex(ValueError, "FRAME_F8_F9"):
                frame.evaluate(config, None, data, out, None)
            write_csv(folder / "events.csv", actions)
            frame.evaluate(config, None, data, out, None)
            run = read_csv(out / "summary.csv")[0]
            self.assertEqual((run["flags"], run["f8_utc_ms"], run["f9_utc_ms"]), ("111", "1", "3"))
            self.assertEqual(run["eligible"], "False")
            self.assertEqual(int(read_csv(out / "frames.csv")[90]["compute_width"]),
                             meta["settings"]["lod_compute"][0])
            self.assertEqual(read_csv(out / "metrics.csv")[0]["configuration"], "F")
