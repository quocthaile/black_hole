"""Check GL command boundaries without opening a renderer or playing a replay.

With --generated BUILD/generated/b1 also check the actual CMake products.
"""
import argparse
import re
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from b0_b1 import generate
from common.session import ROOT


def method(source, name):
    """Engine methods in all three sources close at the same indentation."""
    start = source.index(f"    void {name}(")
    return source[start:source.index("\n    }", start)]


def commands(generated):
    primitive = "GL_TRIANGLE_STRIP" if generated else "GL_TRIANGLES"
    return [
        ("drawGrid", "grid", "glDrawElements(GL_LINES, gridIndexCount, GL_UNSIGNED_INT, 0);"),
        ("dispatchCompute", "compute", "glDispatchCompute(groupsX, groupsY, 1);"),
        ("drawFullScreenQuad", "quad", f"glDrawArrays({primitive}, 0, 6);"),
    ]


class GpuScope(unittest.TestCase):
    generated = None

    def check_boundaries(self, source, *, generated):
        self.assertNotIn("glFinish(", source)
        self.assertNotIn("glQueryCounter(", source)  # only in the common collector
        self.assertEqual(source.count("gpuBegin("), 3)
        self.assertEqual(source.count("gpuEnd("), 3)
        for name, stage, command in commands(generated):
            body = method(source, name)
            sample = "b1bench::current" if generated else "gpu"
            args = f"({sample}, b1bench::GpuStage::{stage});"
            start = "b1bench::gpuBegin" + args
            stop = "b1bench::gpuEnd" + args
            if generated:
                start = "#ifdef B1_PROFILE\n" + start + "\n#endif"
                stop = "#ifdef B1_PROFILE\n" + stop + "\n#endif"
            # Ignore indentation, not statements: even a barrier between the
            # dispatch and its timestamp changes the scope.
            expected = "\n".join([start, command, stop])
            lines = "\n".join(line.strip() for line in body.splitlines())
            self.assertIn(expected, lines)
            self.assertEqual(body.count(command), 1)
            if stage == "compute":
                for setup in ("uploadCameraUBO(", "uploadDiskUBO(", "uploadObjectsUBO(",
                              "glBindImageTexture("):
                    self.assertLess(body.index(setup), body.index(start))
                self.assertLess(body.index(stop), body.index("glMemoryBarrier("))
                if not generated:
                    self.assertLess(body.index("glDispatchCompute(1, 1, 1);"), body.index(start))

    def test_replay_profiles(self):
        hashes = generate.verify()
        for variant in ("B0", "B1"):
            with self.subTest(variant=variant):
                code, _, _ = generate.products(variant, hashes)
                if self.generated:
                    measured = self.generated / variant / "measured.cpp"
                    self.assertEqual(measured.read_bytes(), code.encode(), f"Stale {measured}")
                self.check_boundaries(code, generated=True)

    def check_capture_guards(self, main):
        # Ignore layout and comments, but require the entire assignment and guard.
        code = " ".join(re.sub(r"//[^\n]*", "", main).split())
        guards = [
            ("sample", "capture.enabled", "capture.begin(engine)"),
            ("profile", 'sample != nullptr && capture.plan.mode == "profile"', "&sample->cpu"),
            ("gpu", "profile != nullptr", "&profile->gpu"),
        ]
        for name, condition, value in guards:
            self.assertEqual(code.count(value), 1)
            compact = condition.replace(" != nullptr", "")
            ternary = f"*{name} = {compact} ? {value} : nullptr;"
            block = f"if ({condition}) {{ {name} = {value}; }}"
            declared = f"* {name} = nullptr;"
            assignments = re.findall(rf"\b{name}\s*=(?!=)", code)
            if ternary in code:
                self.assertEqual(len(assignments), 1, name)
            else:
                self.assertIn(block, code, f"Missing guarded {name} assignment")
                self.assertIn(declared, code.partition(block)[0])
                self.assertEqual(len(assignments), 2, name)

    def test_profile_guard_is_required(self):
        for host in ("src/fixed_step_dp5/black_hole.cpp", "src/black_hole.cpp"):
            source = (ROOT / host).read_text(encoding="utf-8")
            main = source[source.index("int main(int argc"):]
            self.check_capture_guards(main)
            with self.subTest(host=host), self.assertRaises(AssertionError):
                self.check_capture_guards(main.replace('capture.plan.mode == "profile"', "true"))

    def test_manual_profile_only(self):
        for host in ("src/fixed_step_dp5/black_hole.cpp", "src/black_hole.cpp"):
            with self.subTest(host=host):
                source = (ROOT / host).read_text(encoding="utf-8")
                self.check_boundaries(source, generated=False)
                self.assertIn("dispatchCompute(camera, &test, nullptr);", source)
                main = source[source.index("int main(int argc"):]
                self.check_capture_guards(main)
                self.assertLess(main.index("capture.state.count == manual::total"),
                                main.index("capture.begin(engine)"))
                # CPU still covers the complete helper, not just the command.
                for call, field in (("drawGrid(viewProj, gpu)", "drawGrid"),
                                    ("dispatchCompute(camera, nullptr, gpu)", "dispatch"),
                                    ("drawFullScreenQuad(gpu)", "quad")):
                    pos = main.index(f"engine.{call};")
                    before = main[:pos].rstrip(" \t\n}")
                    self.assertTrue(before.endswith("profile->begin();"))
                    self.assertIn(f"profile->{field} = profile->end();", main[pos:].split(";", 2)[1] + ";")

    def test_misplaced_hooks_are_detected(self):
        source = (ROOT / "src/fixed_step_dp5/black_hole.cpp").read_text(encoding="utf-8")
        stop = "b1bench::gpuEnd(gpu, b1bench::GpuStage::compute);"
        barrier = "glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);"
        after_barrier = source.replace(stop, "").replace(barrier, barrier + "\n" + stop)
        trace = source.replace("glDispatchCompute(groupsX, groupsY, 1);", "glDispatchCompute(1, 1, 1);")
        # Move the quad timestamps to the identical command in the unused helper.
        begin = "b1bench::gpuBegin(gpu, b1bench::GpuStage::quad);"
        end = "b1bench::gpuEnd(gpu, b1bench::GpuStage::quad);"
        command = "glDrawArrays(GL_TRIANGLES, 0, 6);"
        body, helper = source.split("    void renderScene()")
        body = body.replace(begin, "").replace(end, "")
        helper = helper.replace(command, "\n".join([begin, command, end]))
        wrong_quad = body + "    void renderScene()" + helper
        outer = source.replace(stop, "").replace("engine.dispatchCompute(camera, nullptr, gpu);",
                                                "engine.dispatchCompute(camera, nullptr, gpu);\n" + stop)
        for changed in (after_barrier, trace, wrong_quad, outer):
            with self.assertRaises(AssertionError):
                self.check_boundaries(changed, generated=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generated", type=Path)
    GpuScope.generated = parser.parse_args().generated
    unittest.main(argv=[sys.argv[0]], verbosity=2)
