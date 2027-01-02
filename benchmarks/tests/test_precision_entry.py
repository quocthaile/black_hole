"""Software-only Precision preflight and timing admission; no GL context or measurements."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from common.session import digest, write_json, read_json

try:
    from b2.precision import capture, timing
except ModuleNotFoundError as error:
    if error.name not in {"glfw", "OpenGL", "numpy", "scipy"}:
        raise
    capture = None


@unittest.skipIf(capture is None, "requires Precision Python dependencies")
class PrecisionEntry(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="precision fixture ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pre = self.root / "pre"
        self.b2 = self.root / "b2"
        self.out = self.root / "timing"
        self.variants = {label: dict(status="PASS", timestamp="PASS", numerical_gates={
            key: True for key in capture.b2.LEVELS}) for label, _ in capture.VARIANTS}
        self.argv = ["--precision-session", str(self.pre), "--session", str(self.out),
                     "--b2-session", str(self.b2), "--b2-lock", str(self.root / "lock.json")]
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for module in (capture, timing):
            self.stack.enter_context(patch.object(module, "session_path", Path))
        self.campaign = self.stack.enter_context(patch.object(timing, "campaign"))

    def check(self, variants, success):
        # Stub reference and GL exercise only; let the collector write and score the manifest.
        folder = self.root / ("check-" + str(len(list(self.root.iterdir()))))
        with ExitStack() as stack:
            for name, obj in dict(glfw=Mock(), GL=Mock(), reference=Mock(
                    return_value=([{"passed": True}], []))).items():
                stack.enter_context(patch.object(capture, name, obj))
            capture.GL.glGetQueryiv.return_value = 64
            capture.GL.glGetString.return_value = b"test-device"
            stack.enter_context(patch.object(capture, "exercise", side_effect=variants.values()))
            stack.enter_context(patch.object(capture.precision, "jobs", return_value=([], [], [])))
            stack.enter_context(patch.object(capture.np, "load", return_value=[]))
            stack.enter_context(patch.object(capture.precision, "paired", return_value=[{"test": 0}]))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(capture.cli(["--session", str(folder)]), 0 if success else 2)
        meta = read_json(folder / "manifest.json")
        self.assertEqual(meta["status"], "PASS" if success else "BLOCKED")
        return meta

    def test_four_cells_independently(self):
        meta = self.check(self.variants, True)
        self.pre.mkdir()
        for label, _ in capture.VARIANTS:
            for level in capture.b2.LEVELS:
                with self.subTest(label=label, level=level):
                    variants = deepcopy(self.variants)
                    variants[label]["numerical_gates"][level] = False
                    self.assertIn(f"{label}/{level}", self.check(variants, False)["reason"])
                    write_json(self.pre / "manifest.json", dict(meta, variants=variants))
                    with self.assertRaisesRegex(ValueError, f"PRECISION_PREFLIGHT.*{label}/{level}"):
                        timing.cli(self.argv)
                    self.assertFalse(self.out.exists())
                    self.campaign.assert_not_called()

    def test_missing_and_wrong_types(self):
        for value in (None, 1, "true", "false", {}, []):
            variants = {"Mixed Precision": {"numerical_gates": {"h": value}}}
            errors = "; ".join(capture.preflight_errors(variants))
            for label, _ in capture.VARIANTS:
                for level in capture.b2.LEVELS:
                    self.assertIn(f"{label}/{level}:", errors)
        for variants in (None, [], {}, {"FP32": []}, {"Mixed Precision": {"numerical_gates": 1}}):
            errors = "; ".join(capture.preflight_errors(variants))
            for label, _ in capture.VARIANTS:
                for level in capture.b2.LEVELS:
                    self.assertIn(f"{label}/{level}:", errors)

    def test_independent_timing_checks(self):
        self.pre.mkdir()
        raw = self.pre / "raw/precision"
        raw.mkdir(parents=True)
        meta = dict(variants=self.variants, levels=capture.b2.LEVELS, artifacts={},
                    inputs={p.relative_to(capture.ROOT).as_posix(): digest(p) for p in
                            (capture.SHADER, capture.b2.SPEC_FILE, capture.RAYS, capture.PROTOCOL)},
                    experiment="b2-precision-preflight-v1", status="PASS", RENDERER="Test discrete GPU",
                    VERSION="test")
        path = self.b2 / "raw/B2/manifest.json"
        path.parent.mkdir(parents=True)
        write_json(path, dict(capture_id="id", build_id="build", status="OK",
                              gl_renderer="Test discrete GPU", gl_version="test"))
        index = self.b2 / "index.json"
        write_json(index, dict(manifest_sha256=digest(path)))
        lock = dict(capture_id="id", build_id="build", index_sha256=digest(index),
                    h=meta["levels"]["h"], control_h=meta["levels"]["half"])
        for case, reason in [("timestamp", "timestamp"), ("gpu", "PRECISION_PREFLIGHT"),
                             ("lock", "PRECISION_B2_LOCK"), ("valid", "PRECISION_GLFW")]:
            changed = deepcopy(meta)
            if case == "timestamp":
                changed["variants"]["Mixed Precision"]["timestamp"] = "BLOCKED"
            if case == "gpu":
                changed["RENDERER"] = "other"
            write_json(self.pre / "manifest.json", changed)
            write_json(self.root / "lock.json", dict(lock, capture_id="bad") if case == "lock" else lock)
            with self.subTest(case=case), patch.dict("os.environ", BH_DGPU_RENDERER="Test discrete GPU"), patch.object(timing.glfw, "init", return_value=False) as gl, \
                    patch.object(timing.glfw, "terminate"), self.assertRaisesRegex(ValueError, reason):
                timing.cli(self.argv)
            self.assertEqual(gl.called, case == "valid")
            self.assertEqual(self.out.exists(), case == "valid")
            self.campaign.assert_not_called()

    def test_precision_dispatch(self):
        for command, module in [("precision-check", capture), ("precision-timing", timing)]:
            args = ["--session", "example"]
            with patch.object(sys, "argv", ["run", command, *args]), \
                    patch.object(module, "cli", return_value=2) as cli:
                self.assertEqual(run.main(), 2)
                cli.assert_called_once_with(args)
