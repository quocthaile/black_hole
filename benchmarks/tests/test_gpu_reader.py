"""Offline tests. Pass the temporary queries.csv from gpu_queries.cpp for a round trip."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from b0_b1 import analyze
from common import evidence
from common.session import P, require, write_csv, write_json
from core.targets import GPU_SCOPE, GPU_STAGES

FIELDS = dict(gpu_scope=GPU_SCOPE, counter_bits="64")


def pairs():
    # Large absolute timestamps catch narrowing to 32 bits. An elapsed value of
    # zero is valid only when both endpoints were actually read and identical.
    return [dict(frame=i, stage=stage, start_ns=2**40, stop_ns=2**40, elapsed_ns=0,
                 available=1, read_frame=min(i+8, P["frames"]), reason="")
            for i in range(P["frames"]) for stage in GPU_STAGES]


class QueryReader(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def read(self, rows, fields=FIELDS, requested=True):
        write_csv(self.folder/"queries.csv", rows)
        return evidence.query_intervals(self.folder, fields, requested=requested)

    def test_delayed_read_and_tail(self):
        rows = pairs()
        rows[0]["read_frame"] = 17
        queries = self.read(rows)
        self.assertEqual(queries[0]["elapsed_ns"], "0")
        self.assertEqual(queries[-1]["read_frame"], "360")
        for invalid in (rows[1:], rows[::-1], rows[:1]+rows[:-1]):
            with self.assertRaises(ValueError):
                self.read(invalid)

    def test_invalid_fields_and_scope(self):
        rows = pairs()
        for update in (dict(stage="trace"), dict(read_frame=7), dict(read_frame=361),
                       dict(stop_ns=2**40-1), dict(start_ns=-1), dict(stop_ns=2**64),
                       dict(elapsed_ns=1), dict(available=0), dict(reason="GPU_PENDING")):
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.read([dict(rows[0], **update), *rows[1:]])
        for scope in ("", "none", "whole_function"):
            with self.assertRaisesRegex(ValueError, "GPU_SCOPE"):
                self.read(rows, dict(FIELDS, gpu_scope=scope))
        with self.assertRaisesRegex(ValueError, "GPU_OFF"):
            self.read(rows, requested=False)

    def test_unavailable_and_invalid_are_not_zero(self):
        rows = pairs()
        for i, reason in enumerate(("GPU_PENDING", "GPU_MISSING")):
            rows[i].update(start_ns="", stop_ns="", elapsed_ns="", read_frame="", available=0, reason=reason)
        rows[2].update(stop_ns=1, elapsed_ns="", available=0, reason="GPU_REVERSED")
        rows[3].update(start_ns=2**48, elapsed_ns="", available=0, reason="GPU_OVERFLOW")
        fields = dict(FIELDS, counter_bits="48")
        queries = self.read(rows, fields)
        self.assertEqual([row["elapsed_ns"] for row in queries[:5]], ["", "", "", "", "0"])
        for index in range(4):
            with self.subTest(index=index), self.assertRaises(ValueError):
                wrong = rows.copy()
                wrong[index] = dict(rows[index], elapsed_ns=0)
                self.read(wrong, fields)

    def test_off_unsupported_and_allocation_are_whole_run_statuses(self):
        for reason, bits, requested in (("GPU_OFF", 0, False), ("GPU_UNSUPPORTED", 0, True),
                                        ("GPU_ALLOCATION_FAILED", 64, True)):
            rows = pairs()
            for row in rows:
                row.update(start_ns="", stop_ns="", elapsed_ns="", read_frame="", available=0, reason=reason)
            fields = dict(FIELDS, counter_bits=str(bits))
            self.assertTrue(all(q["reason"] == reason for q in self.read(rows, fields, requested)))
            rows[-1]["reason"] = "GPU_PENDING"
            with self.assertRaises(ValueError):
                self.read(rows, fields, requested)

    def test_replay_gpu_off_retains_diagnostics_and_checks_startup(self):
        item = evidence.job("static", "B1", "profile", gpu="off")
        folder = evidence.directory(self.folder, item)
        folder.mkdir(parents=True)
        (self.folder/"inputs").mkdir()
        states = [{"state_sha256": str(i)} for i in range(P["frames"])]
        write_json(self.folder/"inputs/static.json", states)
        startup = f"target=B1_profile\ngpu=off\ngpu_scope={GPU_SCOPE}\ncounter_bits=0\n"
        (folder/"startup.txt").write_text(startup)
        rows = pairs()
        for row in rows:
            row.update(start_ns="", stop_ns="", elapsed_ns="", read_frame="", available=0, reason="GPU_OFF")
        write_csv(folder/"queries.csv", rows)
        write_csv(folder/"gpu.csv", evidence.gpu_rows(folder, item, states))
        cpu = [dict(grid_ns="10", frame_ns="90") for _ in states]
        plan = {"sources": {"B1": {"build_id": "unit"}}}
        with patch.object(analyze, "checked_rows", return_value=(cpu, None)):
            result = analyze.profile_rows(self.folder, plan, {}, {}, item)
        self.assertEqual((result["target"], result["gpu_scope"]), ("B1_profile", GPU_SCOPE))
        self.assertNotIn("frame_ns", result)
        self.assertEqual(result["grid_ns"], 10)
        for stage in GPU_STAGES:
            self.assertIsNone(result[f"gpu_{stage}_ns"])
            self.assertEqual(result[f"{stage}_samples"], 0)
            self.assertEqual(result[f"{stage}_reason"], "GPU_OFF")
        (folder/"startup.txt").write_text(startup.replace(GPU_SCOPE, "legacy"))
        with self.assertRaisesRegex(ValueError, "GPU_SCOPE"):
            evidence.gpu_rows(folder, item, states)


def verify_fake_csv(path):
    """Exercise the production reader, without preparing a session or a report."""
    if path.name != "queries.csv":
        raise ValueError("Expected a temporary queries.csv from gpu_queries.cpp")
    queries = evidence.query_intervals(path.parent, FIELDS)
    require(len(queries) == 1080, "Unexpected number of intervals")
    require(all(q["available"] == "1" and q["elapsed_ns"] == "1" for q in queries), "Bad timestamps")
    require([q["read_frame"] for q in queries[:3]] == ["9", "10", "8"], "Delayed results")
    require(queries[-1]["read_frame"] == "360", "Missing tail")
    print("Fake API: validated 1080 ordered intervals, including delayed reads and tail.")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1].endswith(".csv"):
        verify_fake_csv(Path(sys.argv[1]))
    else:
        unittest.main()
