"""Exercise the replay entry points without starting a renderer."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
from common import evidence as ev


class ReplayEntry(unittest.TestCase):
    def test_dispatch(self):
        session = ev.ROOT / "benchmarks/results/test-replay"
        for mode, switches, gpu, scene in [
            ("timing", [], "if-supported", None),
            ("profile", ["--gpu", "off", "--scene", "static"], "off", "static"),
        ]:
            with (
                self.subTest(mode=mode),
                patch.object(sys, "argv", ["run", mode, "--session", str(session), *switches]),
                patch.object(ev, "load_plan", return_value={}) as load,
                patch.object(run, "read_json", return_value={}),
                patch.object(run, "capture") as capture,
                patch.dict(sys.modules, {"b2.precision": None}),
            ):
                run.main()
                load.assert_called_once_with(session, live=True)
                capture.assert_called_once_with(session, {}, {}, mode, gpu, scene)

    def test_capture_gates(self):
        with TemporaryDirectory() as tmp:
            session = Path(tmp)
            with self.assertRaisesRegex(ValueError, "Missing or incomplete validation"):
                run.capture(session, {}, {}, "profile", "off")
            plan = dict(schedule=[], with_profile=False)
            with patch.object(run, "checked_gate", return_value=({"timing_allowed": False}, [], [])):
                with self.assertRaisesRegex(ValueError, "VSYNC_UNVERIFIED"):
                    run.capture(session, plan, {}, "timing", "off")
                with self.assertRaisesRegex(ValueError, "with-profile"):
                    run.capture(session, plan, {}, "profile", "off")
                plan["with_profile"] = True
                run.capture(session, plan, {"manifests": {}}, "profile", "off")


def build_fixture(build):
    """Stage non-executable target markers; keep the real generation and identity checks."""
    hashes = ev.generate.verify()
    status = build / "vcpkg_installed/vcpkg/status"
    status.parent.mkdir(parents=True)
    status.touch()
    (build / "CMakeCache.txt").write_text(
        "CMAKE_GENERATOR_PLATFORM:INTERNAL=x64\nCMAKE_GENERATOR:INTERNAL=Visual Studio 18 2026\n"
        "BLACK_HOLE_B1_BENCHMARK:BOOL=ON\n/O2 /DNDEBUG")
    targets = {item["target"] for item in ev.schedule(True)}
    for variant, source in ev.SOURCES.items():
        code, diff, meta = ev.generate.products(variant, hashes)
        folder = build / "generated/b1" / variant
        folder.mkdir(parents=True)
        (folder / "measured.cpp").write_bytes(code.encode())
        (folder / "changes.diff").write_bytes(diff.encode())
        ev.write_json(folder / "source.json", meta)
        for target in sorted(t for t in targets if t.startswith(variant + "_")):
            runtime = build / "bin/Release" / target
            runtime.mkdir(parents=True)
            (runtime / (target + ".exe")).write_bytes(
                f"{target} {meta['build_id']} {ev.GPU_SCOPE}".encode())
            for dll in ("glfw3.dll", "glew32.dll"):
                (runtime / dll).touch()
            for name in ev.STAGES[2:]:
                (runtime / name).write_bytes((source / name).read_bytes())
            (build / (target + ".vcxproj")).write_text(
                "B1_" + target[3:].upper() + " <Optimization>MaxSpeed")


class ReplayProvenance(unittest.TestCase):
    def test_live_and_archived_plan(self):
        branch = "research/blackhole-b3-adaptive"
        old = "research/bottleneck-corrected"
        git = ev.git
        sha = git("rev-parse", "HEAD").decode().strip()
        live_sha = sha

        def checkout(*args):
            if args == ("branch", "--show-current"):
                return branch.encode()
            if args == ("rev-parse", "HEAD"):
                return live_sha.encode()
            return git(*args)

        machine = dict.fromkeys(("machine_id", "windows_build", "cpu", "gpu", "driver",
                                 "adapter_id"), "test-station")
        with TemporaryDirectory(prefix="replay test ") as tmp, patch.object(ev, "git", checkout), \
                patch.object(ev, "machine", return_value=machine):
            build = Path(tmp) / "build"
            build_fixture(build)
            session = Path(tmp) / "session"
            plan = ev.prepare(session, build, True, None)
            self.assertEqual((plan["branch"], plan["checkout_sha"], plan["snapshot_sha"]),
                             (branch, sha, ev.B1["snapshot_sha"]))
            self.assertEqual(ev.load_plan(session, live=True), plan)
            live_sha = git("rev-parse", "HEAD^").decode().strip()
            with self.assertRaisesRegex(ValueError, "Preflight changed: checkout_sha"):
                ev.load_plan(session, live=True)
            live_sha = sha
            branch = old
            with self.assertRaisesRegex(ValueError, "Preflight changed: branch"):
                ev.load_plan(session, live=True)
            legacy = Path(tmp) / "legacy"
            saved = ev.prepare(legacy, build, True, None)
            branch = plan["branch"]
            self.assertEqual(ev.load_plan(legacy), saved)
            for branch in ("research/blackhole-b2-dp5", "", "unknown", branch + "-other"):
                with self.subTest(branch=branch):
                    with self.assertRaisesRegex(ValueError, "Unexpected branch"):
                        ev.fingerprint(build, [])
                    ev.write_json(session / "plan.json", dict(plan, branch=branch))
                    ev.write_json(session / "index.json",
                                  dict(plan_sha256=ev.digest(session / "plan.json"), manifests={}))
                    with self.assertRaisesRegex(ValueError, "PLAN_MISMATCH"):
                        ev.load_plan(session)
            branch = old
            (legacy / "inputs/static.bin").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "INPUT_HASH"):
                ev.load_plan(legacy, live=True)
