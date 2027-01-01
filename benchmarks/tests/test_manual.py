"""Offline-only tests. No interactive targets are run here."""
import ctypes as ct
from hashlib import sha256
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.frame import capture as adapter
from b2 import check_snapshot as check_b2
from common.frame import seal as frame_seal
from common.session import digest, read_json, write_json


class ArchiveTests(unittest.TestCase):
    def test_ticket_matches_archive_open(self):
        # Distinct values catch swaps that an inventory with equal hashes would hide.
        runtime = {name: "sha:"+name for name in adapter.RUNTIME}
        plan = dict(session_id="session", capture_id="capture", mode="profile", scene="static", variant="B2",
                    target=adapter.B2_TARGET, gpu_scope=adapter.GPU_SCOPE, build_id="build",
                    machine={"machine_id": "machine"}, runtime="bin", runtime_hash=runtime, key_sha256="key")
        fields = adapter.ticket(plan, "plan").decode().splitlines()
        self.assertEqual(fields, [
            "manual-frame-v2", "session", "plan", "capture", "profile", "static",
            "B2", "BlackHole3D_fixed_step_dp5", "gl_command_v1", "build", "machine", "bin",
            "sha:BlackHole3D_fixed_step_dp5.exe", "sha:glew32.dll", "sha:glfw3.dll",
            "sha:geodesic.comp", "sha:grid.vert", "sha:grid.frag", "key",
        ])

    def test_development_driver_is_not_b2_evidence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            driver = root/"driver.json"
            write_json(driver, {"global": "application", "fps_limit": False, "vrr": "off",
                                "applications": {"BlackHole3D.exe": "application"}, "evidence": "proof.png"})
            with self.assertRaisesRegex(ValueError, "Driver override"):
                adapter.evidence.driver_evidence(driver, [adapter.B2_TARGET], root)

    def test_no_unsafe_paths(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            file = folder/"file"
            file.write_bytes(b"test")
            os.link(file, folder/"alias")
            with self.assertRaisesRegex(ValueError, "FRAME_LINK"):
                adapter.checked_inventory(folder)
            with self.assertRaisesRegex(ValueError, "FRAME_PATH"):
                adapter.safe_path(folder/".."/"escape")

    def test_plan_pin_and_missing_f9(self):
        with TemporaryDirectory() as tmp, patch.object(adapter.evidence, "check_identity"):
            session = Path(tmp)/"test"
            session.mkdir()
            plan = dict(schema=adapter.SCHEMA, mode="timing", scene="static", variant="B2",
                        target=adapter.B2_TARGET, gpu_scope="none", b2_origin_sha=check_b2.ORIGIN,
                        b2_snapshot_sha256=digest(check_b2.MANIFEST),
                        session_id="test", capture_id="unused", build_id="unit", preset="MSVC-Release",
                        machine={"machine_id": "unit"}, runtime="unused", capture_mode="manual",
                        runtime_hash=dict.fromkeys(adapter.RUNTIME, "unused"), key_sha256="unused",
                        settings=adapter.settings())
            path = session/"plan.json"
            write_json(path, plan)
            lock = adapter.pin(session)
            lock.parent.mkdir()
            lock.write_bytes(adapter.ticket(plan, digest(path)))
            with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
                adapter.verify(session)
            write_json(path, dict(plan, scene="camera"))
            with self.assertRaisesRegex(ValueError, "FRAME_PLAN_HASH"):
                adapter.verify(session)
            # Even a consistent pin must not allow a legacy scope or the development EXE.
            for change in (dict(schema="manual-frame-v1"), dict(target="BlackHole3D"),
                           dict(variant="B3"), dict(mode="profile", gpu_scope="whole_function")):
                changed = dict(plan, **change)
                write_json(path, changed)
                lock.write_bytes(adapter.ticket(changed, digest(path)))
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "FRAME_SCHEMA|FRAME_PLAN"):
                    adapter.verify(session)

    @unittest.skipUnless(os.name == "nt", "Windows CNG")
    def test_signature_rejects_rehashed_index(self):
        public, private = frame_seal.create_key()
        api = ct.WinDLL("bcrypt")
        algorithm = ct.c_void_p()
        key = ct.c_void_p()
        frame_seal.check(api.BCryptOpenAlgorithmProvider(ct.byref(algorithm), "ECDSA_P256", None, 0))
        self.addCleanup(api.BCryptCloseAlgorithmProvider, algorithm, 0)
        frame_seal.check(api.BCryptImportKeyPair(algorithm, None, "ECCPRIVATEBLOB", ct.byref(key),
                                                private, len(private), 0))
        self.addCleanup(api.BCryptDestroyKey, key)
        data = b"isolated CNG round trip"
        size = ct.c_ulong()
        signature = ct.create_string_buffer(64)
        frame_seal.check(api.BCryptSignHash(key, None, sha256(data).digest(), 32, signature,
                                           len(signature), ct.byref(size), 0))
        frame_seal.verify(public, data, signature.raw)
        with self.assertRaisesRegex(ValueError, "FRAME_SIGNATURE"):
            frame_seal.verify(public, b"edited", signature.raw)

    def test_new_id_and_no_renderer_on_invalid_input(self):
        with TemporaryDirectory() as tmp, patch.object(adapter, "EVALUATION", Path(tmp)/"eval"), \
                patch.object(adapter.subprocess, "run") as invoke:
            session = Path(tmp)/"test"
            session.mkdir()
            invoke.return_value.returncode = 2
            invoke.return_value.stdout = invoke.return_value.stderr = b""
            self.assertEqual(adapter.analyze(session, "check"), 2)
            argv = invoke.call_args.args[0]
            self.assertEqual(argv[0], sys.executable)
            self.assertEqual(argv[2:5], ["frame", "--variant", "B2"])
            self.assertIn("invalid", read_json(Path(tmp)/"eval/inputs/test/check/frame/experiment.json"))
            with self.assertRaisesRegex(ValueError, "new analysis ID"):
                adapter.analyze(session, "check")
            invoke.assert_called_once()
