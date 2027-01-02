"""Offline controller tests. Run with python -m unittest discover -s tools/analysis.

No renderer is launched. All examples below are in-memory fixtures or temporary
files, never actual driver evidence or measurement sessions.
"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import start_mx230_baseline as app


def device():
    return dict(checkout_sha=app.REVISION, machine=dict(ac="Online", power_plan="fixture"),
                gl_renderer="fixture MX230", gl_version="fixture", status="OK",
                build="MSVC-Release", source="gpu", dirty_paths=[])


def gate():
    return dict(validation_id="fixture", equivalent=True, timing_allowed=True, frame_valid=True,
                context=dict(gl_renderer="fixture MX230", gl_version="fixture",
                             gl_status="OK", vsync_status="VERIFIED"))


class Baseline(unittest.TestCase):
    def test_source(self):
        spec = dict(compute=[200, 150], lod_compute=[100, 75])
        with patch.object(app, "git", side_effect=[app.BRANCH, app.REVISION, ""]), \
                patch.object(app, "read", return_value=spec):
            app.check_source()
        for seq in (["main"], [app.BRANCH, "other"], [app.BRANCH, app.REVISION, "dirty"]):
            with patch.object(app, "git", side_effect=seq), self.assertRaises(ValueError):
                app.check_source()

    def test_machine(self):
        app.device_key(device())
        for key, value in (("gl_renderer", "other"), ("source", "fixture"), ("build", "Debug"),
                           ("machine", dict(ac="Offline")), ("dirty_paths", ["changed"])):
            with self.assertRaises(ValueError):
                app.device_key(device() | {key: value})

    def test_validation_scope(self):
        data = gate()
        self.assertEqual(app.replay_policy(data, 0, True), "grid_and_frame")
        data.update(frame_valid=False)
        data["context"]["gl_status"] = "UBO_UNDERSIZED"
        self.assertEqual(app.replay_policy(data, 0, True), "grid_only")
        data["timing_allowed"] = False
        data["context"]["vsync_status"] = "VSYNC_UNVERIFIED"
        self.assertEqual(app.replay_policy(data, 2, False), "diagnostic")

    def test_reject_false_gate(self):
        for data, code, proof in ((gate(), 0, False), (gate(), 2, True),
                                  (gate() | dict(equivalent=False), 0, True)):
            with self.assertRaises(ValueError):
                app.replay_policy(data, code, proof)
        with self.assertRaises(ValueError):
            app.replay_policy(gate(), 0, True, "different MX230", "other")

    def test_probe_scores(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            meta = dict(capture_id="c", session_id="s")
            m = dict(meta, checkout_sha=app.REVISION, verified=True, test_only=False,
                     command="initial")
            (folder / "manifest.json").write_text(json.dumps(m))
            (folder / "dashboard.json").write_text(json.dumps(dict(passed=False)))
            (folder / "initial_summary.csv").touch()
            app.validate_report(folder, meta, 1, "initial")
            for code in (0, 2):
                with self.assertRaises(ValueError):
                    app.validate_report(folder, meta, code, "initial")
            (folder / "manifest.json").write_text(json.dumps(m | dict(verified=False)))
            with self.assertRaises(ValueError):
                app.validate_report(folder, meta, 1, "initial")

    def test_do_not_reuse_sessions(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app, "RAW", Path(temp)):
            runner = app.Campaign.__new__(app.Campaign)
            runner.tag = "test"
            runner.new("initial").mkdir()
            with self.assertRaises(ValueError):
                runner.new("initial")

    def test_order_and_gate(self):
        runner = app.Campaign.__new__(app.Campaign)
        runner.tag = "test"
        runner.record = lambda **kwargs: None
        for verified in (True, False):
            current = gate()
            if not verified:
                current.update(timing_allowed=False, frame_valid=False)
                current["context"]["vsync_status"] = "VSYNC_UNVERIFIED"
            first = device()
            with patch.object(runner, "new", return_value=Path("unused")), \
                    patch.object(app, "read", side_effect=[
                        first, dict(first, branch=app.BRANCH), current]), \
                    patch.object(Path, "is_file", return_value=True), \
                    patch.object(runner, "run", side_effect=[0, 0 if verified else 2, 0, 0, 0, 0]) as run, \
                    patch("builtins.print"):
                runner.replay(Path("example") if verified else None)
                actions = [call.args[2] for call in run.call_args_list if call.args[1] == app.RUN]
                self.assertEqual(actions, ["prepare", "validate", "profile"]
                                 + (["timing"] if verified else []))
