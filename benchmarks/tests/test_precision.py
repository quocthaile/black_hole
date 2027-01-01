"""Negative precision preflight on a temporary shader, never on the B2 snapshot.

From the repo root, set PRECISION_GL_TESTS=1 and run
python -m unittest discover -s benchmarks/tests -p test_precision.py -v
Requires the precision collector dependencies and a desktop OpenGL 4.3 context.
"""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.getenv("PRECISION_GL_TESTS") == "1", "opt-in precision GPU check")
class PrecisionWidth(unittest.TestCase):
    def test_fp32_final_add_in_mixed_dp5_is_rejected(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        self.addCleanup(sys.path.pop, 0)
        import glfw
        import numpy as np
        from b2.precision import capture

        self.assertTrue(glfw.init())
        self.addCleanup(glfw.terminate)
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 4)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        window = glfw.create_window(32, 32, "Precision width test", None, None)
        self.assertTrue(window)
        glfw.make_context_current(window)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            shader = folder / "narrowed.comp"
            original = capture.SHADER.read_text(encoding="utf-8")
            final_check = "return checkState(nextState);"
            self.assertEqual(original.count(final_check), 1)
            shader.write_text(original.replace(final_check,
                              "nextState.q.x = float(nextState.q.x);\n    " + final_check),
                              encoding="utf-8")
            with patch.object(capture, "SHADER", shader):
                with self.assertRaisesRegex(ValueError, "PRECISION_DP5_WIDTH"):
                    capture.exercise(folder / "mixed", "Mixed Precision", np.float64,
                                     [], [], {}, 0)
