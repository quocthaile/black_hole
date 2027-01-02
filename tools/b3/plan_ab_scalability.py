"""Prepare manual AB schedules and batch selections without rendering.

From the repository root at P1, P2, P4 or P5, run
    python tools/b3/plan_ab_scalability.py plan p1-study --pairs 5
Use the resulting build/p1-study/frame-schedule.csv for manual
captures and analysis. Then prepare a batch input with
    python tools/b3/plan_ab_scalability.py select p1-study --batch-id p1-study-01
The evaluator must still verify each capture and its timing conditions.
Missing reports, stale plans or reused output names are errors.
"""
import argparse
import csv
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "src/blackhole-evaluation"
FIELDS = ["row", "mode", "block", "config", "session_id", "analysis_id"]
GRIDS = {((100, 75), (48, 36)): "P1", ((160, 120), (80, 60)): "P2",
         ((320, 240), (160, 120)): "P4", ((400, 300), (200, 150)): "P5"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def valid_id(s):
    return isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", s)


def schedule(tag, pairs):
    check(5 <= pairs <= 999, "Choose at least five pairs (maximum 999).")
    rows = []
    orders = [("workload", "", "AB")]
    orders += [("timing", str(i), "AB" if i % 2 else "BA") for i in range(1, pairs + 1)]
    orders += [("profile", "", "AB")]
    for mode, block, order in orders:
        part = mode + ("-" + block if block else "")
        for label in order:
            rows.append(dict(row=str(len(rows) + 1), mode=mode, block=block, config=label,
                             session_id=f"{tag}-{part}-{label}", analysis_id="verify"))
    return rows


def selection(tag, rows, batch_id, get_entry):
    check(valid_id(batch_id), "Invalid batch ID")
    check(len(rows) >= 14 and len(rows) % 2 == 0, "Incomplete schedule")
    expected = schedule(tag, (len(rows) - 4) // 2)
    sessions, blocks = [], []
    for row, plan in zip(rows, expected, strict=True):
        check(all(row[k] == plan[k] for k in FIELDS[:4]), "Schedule order or mode changed")
        sid, aid = row["session_id"], row["analysis_id"]
        check(valid_id(sid) and sid.startswith(tag + "-") and valid_id(aid), "Unexpected ID")
        entry = get_entry(sid, aid, "frame")
        sessions.append(entry)
        if row["mode"] == "timing":
            if len(blocks) < int(row["block"]):
                blocks.append([])
            blocks[-1].append(sid)
    for label in "AB":
        for mode in ("trace", "images"):
            sessions.append(get_entry(f"{tag}-{label}-{mode}", "verify", "af"))
    check(len({e["session_id"].casefold() for e in sessions}) == len(sessions), "Repeated ID")
    check(len({e["checkout_sha"] for e in sessions}) == 1, "Mixed checkout revisions")
    return dict(batch_id=batch_id, design="ab_scalability", sessions=sessions, blocks=blocks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "select"])
    parser.add_argument("tag")
    parser.add_argument("--pairs", type=int, help="plan only, default 5")
    parser.add_argument("--batch-id", help="select only, required")
    args = parser.parse_args()
    tag = args.tag
    check(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", tag), "Invalid tag")
    spec = read(EVAL / "configs/development.json")
    grid = (tuple(spec["compute"]), tuple(spec["lod_compute"]))
    check(grid in GRIDS, "Use this helper only at P1, P2, P4, P5. Keep P3 on A-F.")
    dest = ROOT / "build" / tag / "frame-schedule.csv"
    stamp = dest.parent / "ab-level.json"
    if args.action == "plan":
        check(args.batch_id is None, "--batch-id is for select")
        rows = schedule(tag, args.pairs if args.pairs is not None else 5)
        dest.parent.mkdir(parents=True, exist_ok=True)
        check(not stamp.exists() and not dest.exists(), "Reload schedule or choose a new tag")
        with dest.open("x", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        with stamp.open("x", encoding="utf-8") as f:
            json.dump({"level": GRIDS[grid], "settings": spec}, f, indent=2)
        print(GRIDS[grid], len(rows), "manual frame sessions:", dest)
        return
    check(args.pairs is None, "select reads the CSV. Use --pairs only with plan.")
    check(read(stamp) == {"level": GRIDS[grid], "settings": spec}, "Different grid or settings")
    with dest.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == FIELDS, "Unexpected CSV fields")
        rows = list(reader)

    def entry(sid, aid, kind):
        path = EVAL / "results" / sid / aid / kind / "batch_entry.json"
        item = read(path)
        check((item["command"], item["variant"], item["session_id"], item["analysis_id"])
              == (kind, "development", sid, aid), f"Entry mismatch: {path}")
        if kind == "frame":
            with (path.parent / "summary.csv").open(encoding="utf-8-sig", newline="") as f:
                info, = list(csv.DictReader(f))
            row = next(r for r in rows if r["session_id"] == sid)
            check(info["configuration"] == row["config"] and info["mode"] == row["mode"]
                  and info["session_id"] == sid, f"Summary mismatch: {sid}")
        return item

    batch = selection(tag, rows, args.batch_id, entry)
    out = EVAL / "inputs" / (batch["batch_id"] + ".json")
    check(not (EVAL / "results" / batch["batch_id"]).exists(), "Use a new output ID")
    out.parent.mkdir(exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        json.dump(batch, f, indent=2)
    print(GRIDS[grid], len(batch["blocks"]), "pairs selected. Run the evaluator to verify raw:", out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(str(exc)) from exc
