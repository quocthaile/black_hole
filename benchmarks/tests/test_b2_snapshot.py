"""Source checks only. Never update the pinned hashes or touch a real capture."""
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from b2 import capture as b2_capture
from b2 import check_snapshot as check_b2
from common.session import ROOT, digest, lf, read_json
from core import b2
from core.files import RAYS
from core.targets import B2_SOURCE, B2_TARGET


class FrozenSnapshot(unittest.TestCase):
    def test_origin_and_shaders(self):
        check_b2.check_origin()

    def test_only_line_endings_may_change(self):
        with TemporaryDirectory() as tmp:
            copy = Path(tmp).resolve()
            folder = shutil.copytree(ROOT/B2_SOURCE, copy/B2_SOURCE)
            for file in folder.iterdir():
                data = lf(file.read_bytes())
                file.write_bytes(data)
                check_b2.verify(copy)
                file.write_bytes(data.replace(b"\n", b"\r\n"))
                check_b2.verify(copy)
                file.write_bytes(data+b" ")
                with self.subTest(file=file.name), self.assertRaisesRegex(ValueError, "B2_SNAPSHOT_HASH"):
                    check_b2.verify(copy)
                file.write_bytes(data)
            (folder/"extra").touch()
            with self.assertRaisesRegex(ValueError, "B2_SNAPSHOT_FILES"):
                check_b2.verify(copy)
            (folder/"extra").unlink()
            (folder/"grid.vert").unlink()
            with self.assertRaisesRegex(ValueError, "B2_SNAPSHOT_FILES"):
                check_b2.verify(copy)

    def test_trace_checks_actual_startup_and_loaded_shader(self):
        # Exercise only the trace adapter, with no steps, executable or session.
        # The MSVC build test covers inspect_archive's project/image inputs separately.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder/"source"
            runtime = folder/"runtime"
            runtime.mkdir()
            shutil.copytree(ROOT/B2_SOURCE, source/B2_SOURCE)
            config = source/RAYS.relative_to(ROOT)
            config.parent.mkdir(parents=True)
            shutil.copyfile(RAYS, config)
            rays = read_json(RAYS)
            (folder/"cases.txt").write_bytes(b2.inputs(rays))
            shader = (ROOT/B2_SOURCE/"geodesic.comp").read_bytes()
            (runtime/"geodesic.comp").write_bytes(shader)
            loaded = folder/"loaded.comp"
            loaded.write_bytes(lf(shader))
            fields = dict(capture_id="a"*32, target=B2_TARGET, build_id="test", configuration="Release",
                          host_sha256=digest(source/check_b2.HOST), gl_renderer="unit", gl_version="unit",
                          gl_vendor="unit", rs_m=1, Camera=112, Disk=16, Objects=528, History_stride=96)
            for name in (*b2.FLAGS, "h", "captureRadius", "escapeRadius", "maxSteps", "maxObjects"):
                fields[name] = float(b2.SPEC[name])

            def inspect(**changes):
                text = "".join(f"{k}={v}\n" for k, v in (fields | changes).items())
                (folder/"startup.txt").write_text(text, encoding="utf-8")
                return b2_capture.inspect(folder, folder, fields["capture_id"], rays, "test")

            with patch.object(b2_capture, "inspect_archive", return_value=("test", {b2_capture.EXE: "unit"})):
                self.assertEqual(inspect()["target"], B2_TARGET)
                for change in (dict(target="BlackHole3D"), dict(build_id="wrong"),
                               dict(configuration="Debug"), dict(host_sha256="wrong")):
                    with self.subTest(change=change), self.assertRaisesRegex(ValueError, "B2_STARTUP"):
                        inspect(**change)
                loaded.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "B2_LOADED_SHADER"):
                    inspect()
