"""FIXTURE: read pinned v3 tickets in temporary directories, never launch GL.

No external data or persistent output. From the repository root run:
python -m unittest discover -s benchmarks/tests -p test_manual_development.py -v
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from development import build as af_build
from b2 import check_snapshot as check_b2
from common.frame import capture as adapter
from common.session import digest, write_json
from core.development import config as af_config


def fixture(label):
    """This ticket has no private key or signed index."""
    return dict(schema=af_config.FRAME_SCHEMA, mode="workload", scene="path", camera_path="path-v1",
                variant=af_config.VARIANT, target=af_config.TARGET, executable=af_build.EXE,
                gpu_scope="none", b2_origin_sha=check_b2.ORIGIN,
                b2_snapshot_sha256=digest(check_b2.MANIFEST), session_id="FIXTURE",
                capture_id="FIXTURE", build_id="FIXTURE", preset="MSVC-Release",
                machine={"machine_id": "FIXTURE"}, runtime="unused", capture_mode="manual",
                runtime_hash={name: "digest:"+name for name in af_build.RUNTIME}, key_sha256="unused",
                settings=af_config.settings(label))


class DevelopmentTickets(unittest.TestCase):
    def test_configuration_contract(self):
        self.assertEqual(af_config.FLAGS, dict(A="000", B="100", C="010", D="110", E="011", F="111"))
        for bad in ("1", "101", "001", "0100", "01x", 10):
            with patch.dict(af_config.FLAGS, A=bad), self.assertRaisesRegex(ValueError, "AF_FLAGS"):
                af_config.settings("A")
        for key, value in (("atol", 0), ("rtol", float("nan")), ("h_min", .1), ("h_max", .02),
                           ("safety", 1), ("maxFactor", 0), ("minFactor", -1), ("maxAttempts", 0)):
            with patch.dict(af_config.SPEC, {key: value}), self.assertRaises(ValueError):
                af_config.settings("B")

    def test_all_tickets_preserve_three_character_flags(self):
        for label, bits in af_config.FLAGS.items():
            fields = adapter.ticket(fixture(label), "pin").decode().splitlines()
            self.assertEqual(fields[:13], [
                "manual-frame-v3", "FIXTURE", "pin", "FIXTURE", "workload", "path",
                label, bits, "path-v1", "development", "BlackHole3D", "none", "FIXTURE",
            ])
            self.assertEqual(fields[15:], [*("digest:"+k for k in af_build.RUNTIME), "unused"])

    def test_wrong_target_scene_or_flag_combination_never_opens_build(self):
        with patch.object(adapter.generate, "verify"), patch.object(af_build, "inspect_build") as inspect:
            for variant, label, scene in (("B2", "A", "static"), ("B2", None, "path"),
                                          ("development", None, "path"), ("development", "101", "path"),
                                          ("B3", "B", "camera")):
                with self.subTest(variant=variant, label=label), self.assertRaises(ValueError):
                    adapter.prepare(None, None, "timing", scene, None, variant, label)
            inspect.assert_not_called()

    def test_pinned_plan_and_runtime_are_not_interchangeable(self):
        with TemporaryDirectory() as temp, patch.object(adapter.evidence, "check_identity"):
            session = Path(temp)/"FIXTURE"
            session.mkdir()
            plan = fixture("E")
            plan_file = session/"plan.json"
            lock = adapter.pin(session)
            lock.parent.mkdir()

            def pin(changed):
                write_json(plan_file, changed)
                lock.write_bytes(adapter.ticket(changed, digest(plan_file)))

            pin(plan)
            with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
                adapter.verify(session)
            write_json(plan_file, fixture("C"))
            with self.assertRaisesRegex(ValueError, "FRAME_PLAN_HASH"):
                adapter.verify(session)
            for change in (dict(target=adapter.B2_TARGET), dict(variant="B2"), dict(camera_path="manual"),
                           dict(executable=adapter.B2_TARGET+".exe"),
                           dict(settings=dict(plan["settings"], flags="001")),
                           dict(settings=dict(plan["settings"], earlyTerminationEnabled=1)),
                           dict(settings=dict(plan["settings"], atol=0))):
                pin(dict(plan, **change))
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "FRAME_PLAN"):
                    adapter.verify(session)

    def test_verify_signature_before_trusting_manifest(self):
        with TemporaryDirectory() as temp, patch.object(adapter.evidence, "check_identity"), \
                patch.object(adapter.frame_seal, "verify", side_effect=ValueError("FRAME_SIGNATURE")) as verify:
            session = Path(temp)/"FIXTURE"
            session.mkdir()
            plan = dict(fixture("F"), public_key="FIXTURE")
            write_json(session/"plan.json", plan)
            lock = adapter.pin(session)
            lock.parent.mkdir()
            lock.write_bytes(adapter.ticket(plan, digest(session/"plan.json")))
            write_json(session/"index.json", {})
            (session/"index.sig").write_bytes(b"FIXTURE")
            with self.assertRaisesRegex(ValueError, "FRAME_SIGNATURE"):
                adapter.verify(session)
            verify.assert_called_once()
