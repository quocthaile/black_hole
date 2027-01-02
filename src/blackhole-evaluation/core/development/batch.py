"""Pair verified development timings in ordered A-F or explicitly selected A/B blocks.

Read batch JSON with sessions and optional blocks of session IDs
alongside revalidated frame summaries. Return per-pair rows and
speedup groups, never pooled frames.
Example: python blackhole_evaluation.py batch --batch inputs/development.json --out results/af
"""
from collections import defaultdict
from statistics import mean, median

from . import config as af_config
from ..files import require
from ..frame import MIN_RUNS
from ..provenance import AB_DESIGN
from ..initial_protocol import seal

# The first label is the control. LOD comparisons require ET.
COMPARISONS = {
    "AB": "Adaptive",
    "CD": "Adaptive + ET",
    "EF": "Adaptive + ET + LOD",
    "AC": "ET / B2",
    "BD": "ET / B3",
    "CE": "LOD / B2 + ET",
    "DF": "LOD / B3 + ET",
    "AF": "Tổng hợp",
}


def evidence_key(meta):
    """Match diagnostics by binary, device and driver.

    Match the staged shader, not the diagnostic preamble: image
    and workload modes define FRAME_IMAGE and FRAME_WORKLOAD,
    respectively.
    """
    machine = meta["machine"]
    device = [machine[k] for k in ("machine_id", "adapter_id", "gpu", "driver", "windows_build")]
    return seal(
        [
            meta["target"],
            meta["build_id"],
            meta["runtime_hash"],
            device,
            meta["settings"],
            meta["gl_renderer"],
            meta["gl_version"],
        ]
    )


def accuracy_rows(meta, report, result):
    """Summarize errors and solver work by trace level.

    Take worst-case ray errors and take the maximum only over
    defined event-time errors. Work includes both ray and event cases;
    a missing time error never removes a case from the pass gate.
    """
    common = dict(
        session_id=meta["session_id"],
        capture_id=meta["capture_id"],
        configuration=meta["config"],
        flags=meta["flags"],
        solver=meta["solver"],
        tolerance=meta["tolerance"],
        build_id=meta["build_id"],
        report=report,
    )
    summary = []
    for level in dict.fromkeys(g["level"] for g in result["groups"]):
        rays = [g for g in result["groups"] if g["level"] == level]
        events = [e for e in result["events"] if e["level"] == level]
        traces = rays + events
        errors = [e["lambda_error"] for e in events if e["lambda_error"] is not None]
        summary.append(
            dict(
                common,
                level=level,
                checkpoints=sum(g["checkpoints"] for g in rays),
                events_passed=sum(e["passed"] for e in events),
                events=len(events),
                max_xyz=max(g["max_xyz"] for g in rays),
                max_angle=max(g["max_angle"] for g in rays),
                max_event_error=max(errors, default=None),
                accepted=sum(r["accepted"] for r in traces),
                rejected=sum(r["rejected"] for r in traces),
                rhs=sum(r["rhs"] for r in traces),
                passed=all(r["passed"] for r in traces),
            )
        )
    return summary


def image_rows(meta, report, result):
    """Keep motion and full-grid recovery in separate summaries.

    RGB errors and mismatch fractions are means over frames. Work
    deltas are totals. Reduced-grid comparisons have no quality
    threshold, so their status is distinct from an exact match.
    """
    images = result["images"]
    if not images or not images[0]["pair"]:
        return []
    summary = []
    for phase in dict.fromkeys(row["phase"] for row in images):
        rows = [r for r in images if r["phase"] == phase]
        exact = all(row["rgba_pixels"] is not None for row in rows)
        # Equal display grids give every pixel the same weight.
        status = "KHÔNG ĐẠT" if any(row["passed"] is False for row in rows) else (
            "KHỚP" if exact else "CHƯA CHỐT NGƯỠNG"
        )
        summary.append(
            dict(
                session_id=meta["session_id"],
                capture_id=meta["capture_id"],
                build_id=meta["build_id"],
                report=report,
                pair=rows[0]["pair"],
                phase=phase,
                frames=len(rows),
                P=rows[0]["P"],
                status=status,
                mae_rgb=mean(r["mae_rgb"] for r in rows),
                event_fraction=mean(r["event_fraction"] for r in rows),
                id_fraction=mean(r["id_fraction"] for r in rows),
                fewer_steps=sum(r["fewer_steps"] for r in rows) if exact else None,
                steps_delta=sum(r["steps_delta"] for r in rows),
                rhs_delta=sum(r["rhs_delta"] for r in rows),
            )
        )
    return summary


def pair_reason(control, candidate):
    """List exclusions for mismatched or ineligible runs."""
    reasons = []
    for run in (control, candidate):
        if not run["eligible"]:
            reasons.append(run["session_id"] + ": " + (run["reason"] or "INELIGIBLE"))
        if run["camera_path"] not in ("static", af_config.SPEC["path_version"]):
            reasons.append("MANUAL_CAMERA_PATH")
    if control["pair_conditions"] != candidate["pair_conditions"]:
        reasons.append("CONDITIONS_MISMATCH")
    return " · ".join(dict.fromkeys(reasons))


def check_ab_runs(runs):
    """Keep P3 on the six-way protocol. Require one common path, machine, build and grid."""
    grids = {(100, 75), (160, 120), (320, 240), (400, 300)}
    timings = [r for r in runs if r["mode"] == "timing"]
    require(timings, "AB_NO_TIMING")
    first = timings[0]
    for run in runs:
        require(
            run["schema"] == af_config.FRAME_SCHEMA and run["variant"] == af_config.VARIANT
            and run["target"] == af_config.TARGET and run["mode"] in ("timing", "profile", "workload")
            and run["configuration"] in ("A", "B")
            and run["flags"] == {"A": "000", "B": "100"}[run["configuration"]]
            and run["scene"] == "path" and run["camera_path"] == "path-v1"
            and run["preset"] == "default" and run["samples"] == 300
            and run["power_source"] == "Online",
            "AB_SCOPE",
        )
        require(
            tuple(run["compute"]) in grids
            and all(run[k] == first[k] for k in ("compute", "machine", "build_id", "gpu")),
            "AB_GRID_OR_BUILD",
        )
    # As in the manual A-F guide, different timing conditions need separate batches.
    require(first["pair_conditions"] and all(
        r["pair_conditions"] == first["pair_conditions"] for r in timings
    ), "AB_CONDITIONS")
    return {r["session_id"] for r in timings}


def pair_blocks(runs, blocks, *, design=None):
    """Compare explicitly selected development runs within each timing block.

    Parameters
    ----------
    runs : list of dict
        Revalidated session summaries, identified by session and
        capture IDs.
    blocks : list of list of str
        Six distinct timing IDs per block, or two for ab_scalability, in capture order.
    design : str or None
        Default preserves A-F. ab_scalability selects AB, BA, AB, ... outside P3.

    Returns
    -------
    list of dict
        For each comparison, the control mean frame time in ms
        divided by the candidate mean, or None with an exclusion
        reason for an ineligible or mismatched pair.

    Raises
    ------
    ValueError
        If the block membership, rotation, chronology or timing
        source is invalid, or an eligible duration is not positive.

    Notes
    -----
    F8/F9 timestamps verify the declared order; they do not choose
    the pairs. Rotate the starting configuration by one position
    between blocks in each machine, build and scene series.
    """
    require(design in (None, AB_DESIGN), "BATCH_SCHEMA")
    reduced = design == AB_DESIGN
    labels = "AB" if reduced else "ABCDEF"
    width = len(labels)
    comparisons = {"AB": COMPARISONS["AB"]} if reduced else COMPARISONS
    by_session = {r["session_id"]: r for r in runs}
    require(
        len(runs) == len(by_session) == len({r["capture_id"] for r in runs}),
        "DUPLICATE_CAPTURE",
    )
    expected_ids = check_ab_runs(runs) if reduced else None
    seen = set()
    last_order = {}
    last_stop = {}
    pairs = []
    for index, block in enumerate(blocks, start=1):
        require(
            isinstance(block, list)
            and len(block) == width
            and all(isinstance(name, str) and name in by_session for name in block),
            "AF_BLOCK_MEMBERS",
        )
        require(len(set(block)) == width and seen.isdisjoint(block), "AF_BLOCK_REUSE")
        seen.update(block)
        members = [by_session[name] for name in block]
        for run in members:
            require(
                run["schema"] == af_config.FRAME_SCHEMA
                and run["variant"] == af_config.VARIANT
                and run["target"] == af_config.TARGET
                and run["mode"] == "timing",
                "AF_BLOCK_SOURCE",
            )
        order = "".join(r["configuration"] for r in members)
        require(len(order) == width and order in labels + labels[:-1], "AF_BLOCK_ORDER")
        if reduced and index == 1:
            require(order == labels, "AB_FIRST_ORDER")
        series = (members[0]["machine"], members[0]["build_id"], members[0]["scene"])
        if series in last_order:
            previous = last_order[series]
            require(order == previous[1:] + previous[0], "AF_BLOCK_ROTATION")
        last_order[series] = order
        for run in members:
            require(
                last_stop.get(series, -1) <= run["f8_utc_ms"] < run["f9_utc_ms"],
                "AF_BLOCK_UTC",
            )
            last_stop[series] = run["f9_utc_ms"]
        by_label = {run["configuration"]: run for run in members}
        for pair, effect in comparisons.items():
            control, candidate = (by_label[label] for label in pair)
            reason = pair_reason(control, candidate)
            speedup = None
            if not reason:
                require(control["frame_ms"] > 0 and candidate["frame_ms"] > 0, "AF_FRAME_MS")
                speedup = control["frame_ms"] / candidate["frame_ms"]
            pairs.append(
                dict(
                    block=index,
                    order=order,
                    pair=pair,
                    effect=effect,
                    scene=control["scene"],
                    conditions=control["pair_conditions"],
                    control=control["session_id"],
                    candidate=candidate["session_id"],
                    control_ms=control["frame_ms"],
                    candidate_ms=candidate["frame_ms"],
                    speedup=speedup,
                    reason=reason,
                )
            )
    if reduced:
        require(seen == expected_ids, "AB_UNUSED_TIMING")
    return pairs


def speedups(pairs):
    """Summarize within-block speedups without pooling frames.

    Parameters
    ----------
    pairs : iterable of dict
        Pair rows with a dimensionless speedup or None if excluded.

    Returns
    -------
    list of dict
        Counts by conditions and ordered comparison. Only groups with
        at least MIN_RUNS eligible pairs report a median and range.
        Each valid pair has equal weight, including slow captures.
    """
    groups = defaultdict(list)
    for row in pairs:
        groups[row["conditions"], row["pair"]].append(row)
    results = []
    for (conditions, pair), group in groups.items():
        values = [row["speedup"] for row in group if row["speedup"] is not None]
        enough = len(values) >= MIN_RUNS
        results.append(
            dict(
                conditions=conditions,
                scene=group[0]["scene"],
                pair=pair,
                effect=COMPARISONS[pair],
                pairs=len(values),
                excluded=len(group) - len(values),
                median=median(values) if enough else None,
                minimum=min(values) if enough else None,
                maximum=max(values) if enough else None,
                status="ĐỦ CẶP" if enough else "CHƯA ĐỦ CẶP",
            )
        )
    return results


def diagnostics(info, result):
    """Export diagnostic rows separately from timing runs."""
    rows = []
    for group in result["groups"]:
        rows.append(
            dict(
                info,
                case=group["case"],
                samples=group["checkpoints"],
                metric=f'max_xyz ({group["level"]}, {group["tolerance"]})',
                value=group["max_xyz"],
                passed=group["passed"],
            )
        )
    for event in result["events"]:
        rows.append(
            dict(
                info,
                case=event["case"],
                samples=1,
                metric=f'event ({event["level"]})',
                value=event["event"],
                passed=event["passed"],
            )
        )
    for row in result["regression"]:
        rows.append(
            dict(
                info,
                case=row["case"],
                samples=1,
                metric="differences (" + row["level"] + ")",
                value=row["differences"],
                passed=row["passed"],
            )
        )
    for row in result["images"]:
        paired = bool(row.get("pair"))
        reason = "" if paired else "Chưa có đối chứng ảnh"
        if paired and row["passed"] is None:
            reason = "Chưa chốt ngưỡng ảnh giảm"
        for metric in (
            "P", "mae_rgb", "event_fraction", "id_fraction", "steps_delta", "rhs_delta"
        ):
            rows.append(
                dict(
                    info,
                    case=f'{row["frame"]} · {row["phase"]}',
                    samples=row["P"],
                    metric=metric,
                    value=row.get(metric),
                    passed=row["passed"],
                    reason=reason,
                )
            )
    return rows
