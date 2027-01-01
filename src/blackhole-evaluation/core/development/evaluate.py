"""Verify A–F traces, regressions and image diagnostics.

Read experiment.json, its local copies and pinned raw sessions.
Generate diagnostic CSVs, batch_entry.json and dashboard data.
Example:
python blackhole_evaluation.py af --variant development --experiment inputs/f/check/af/experiment.json
"""
from itertools import zip_longest
import sys

from .. import b2, provenance
from . import config as af_config, images as af_images, trace as af_trace
from ..files import ROOT, PROTOCOL, RAYS, digest, read_json, require, write_csv, write_json
from ..initial_protocol import seal


def adapter():
    if str(provenance.COLLECTOR) not in sys.path:
        sys.path.insert(0, str(provenance.COLLECTOR))
    from development import capture as af_capture
    return af_capture


def verified(config, track, manifest, batch):
    """Pin both sides of a comparison to their raw sessions."""
    capture = adapter()
    capture.safe_path(config)
    exp = read_json(config, strict=True)
    require(exp.pop("experiment_sha256") == seal(exp), "AF_EXPERIMENT_HASH")
    session = provenance.session_path(exp["raw"]["session_id"])
    analysis = provenance.identifier(exp["analysis_id"])
    require(
        config == ROOT / "inputs" / session.name / analysis / "af/experiment.json",
        "AF_EXPERIMENT_PATH",
    )
    meta, path = capture.verify(session)
    other = provenance.session_path(exp["against"]["session_id"]) if exp["against"] else None
    expected = capture.experiment(session, analysis, meta, path, other)
    require(seal(exp) == seal(expected), "AF_EXPERIMENT")
    require(
        capture.checked_inventory(config.parent, ["experiment.json"]) == meta["artifacts"],
        "AF_COPY_HASH",
    )
    for name in meta["artifacts"]:
        track(config.parent / name)
    provenance.check_selection(batch, "af", session, analysis, meta, manifest)
    manifest.update(
        experiment=exp,
        variant=meta["variant"],
        target=meta["target"],
        config=meta["config"],
        flags=meta["flags"],
        solver=meta["solver"],
        mode=meta["mode"],
        schema=meta["schema"],
        capture_id=meta["capture_id"],
        source=meta["source"],
        build_id=meta["build_id"],
    )
    if other:
        other_meta, other_path = capture.verify(other)
        require(digest(other_path) == exp["against"]["manifest_sha256"], "AF_REFERENCE_CHANGED")
        return meta, (other_meta, other_path)
    return meta, None


def row_differences(baseline, candidate, snapshot):
    """Compare snapshot endpoints or the first contact under early stop.

    Parameters
    ----------
    baseline, candidate : dict
        Ordered traces keyed by (level, case), with raw CSV fields.
    snapshot : bool
        For A versus frozen B2, compare every field from launch
        onwards, counting missing endpoints as differences. For
        early termination, compare only the final stored contact:
        event, object ID, hit lambda and RGBA.

    Returns
    -------
    summary : list of dict
        Per-case results. Accepted step and RHS deltas are candidate
        minus baseline; a shorter trace need not be a regression.
    details : list of dict
        Individual field mismatches with expected and actual values.
    """
    details, summary = [], []
    require(list(baseline) == list(candidate), "AF_REGRESSION_CASES")
    for level, name in baseline:
        left = baseline[level, name]
        right = candidate[level, name]
        columns = b2.HEADER if snapshot else b2.CONTACT
        before = len(details)
        pairs = zip_longest(left, right) if snapshot else [(left[-1], right[-1])]
        for i, (a, b) in enumerate(pairs):
            for key in columns:
                expected = a[key] if a is not None else None
                actual = b[key] if b is not None else None
                if expected != actual:
                    details.append(
                        dict(
                            level=level,
                            case=name,
                            endpoint=i if snapshot else "final",
                            field=key,
                            reference=expected,
                            actual=actual,
                        )
                    )
        count = len(details) - before
        first = "" if not count else f"{details[before]['endpoint']}:{details[before]['field']}"
        summary.append(
            dict(
                level=level,
                case=name,
                differences=count,
                first=first,
                passed=not count,
                steps_delta=int(right[-1]["accepted"]) - int(left[-1]["accepted"]),
                rhs_delta=int(right[-1]["rhs"]) - int(left[-1]["rhs"]),
                max_delta=None,
            )
        )
    return summary, details


def ppm(path):
    """Read the top-down 800 by 600 RGB8 snapshot without a Y flip."""
    import numpy as np
    kind, size, maximum, rgb = path.read_bytes().split(b"\n", 3)
    require(
        (kind, size, maximum, len(rgb)) == (b"P6", b"800 600", b"255", 800 * 600 * 3),
        "AF_PPM",
    )
    return np.frombuffer(rgb, dtype=np.uint8).reshape((600, 800, 3))


def regression(folder, meta, traces, rays, against, out):
    """Check pinned traces and the optional snapshot back buffer."""
    snapshot = meta["snapshot"]
    if snapshot:
        session = provenance.session_path(snapshot["session_id"])
        baseline, path = adapter().b2_capture.verify(session)
        require(
            baseline["capture_id"] == snapshot["capture_id"]
            and digest(path) == snapshot["manifest_sha256"],
            "AF_SNAPSHOT_CHANGED",
        )
        reference = b2.read_steps(path.parent / "steps.csv", rays)
    else:
        other, path = against
        reference = af_trace.read_traces(path.parent, rays, other["settings"])
    summary, details = row_differences(reference, traces, bool(snapshot))
    write_csv(out / "differences.csv", details)
    if snapshot:
        left = ppm(folder / "snapshot.ppm")
        right = ppm(folder / "development.ppm")
        diff = af_images.pixel_diff(left, right)
        first = ""
        if diff["rgba_pixels"]:
            import numpy as np
            first = f"{diff['first_x']},{diff['first_y']}"
            delta = np.abs(left.astype(np.int16) - right.astype(np.int16)).astype(np.uint8)
            (out / "difference.ppm").write_bytes(b"P6\n800 600\n255\n" + delta.tobytes())
        summary.append(
            dict(
                level="static",
                case="frame.ppm",
                differences=diff["rgba_pixels"],
                first=first,
                passed=not diff["rgba_pixels"],
                steps_delta=None,
                rhs_delta=None,
                max_delta=diff["max_delta"],
            )
        )
    write_csv(out / "regression.csv", summary)
    return summary


def evaluate(config, track, data, out, batch):
    """Verify the experiment and apply its diagnostic gates."""
    manifest = data["manifest"]
    meta, against = verified(config, track, manifest, batch)
    track(af_config.SPEC_FILE)
    track(b2.SPEC_FILE)
    folder = config.parent
    results = dict(groups=[], events=[], images=[], regression=[])
    data["af"] = results
    if meta["mode"] == "trace":
        rays = read_json(track(RAYS), strict=True)
        traces = af_trace.read_traces(folder, rays, meta["settings"])
        protocol = read_json(track(PROTOCOL), strict=True)
        passed = af_trace.score(traces, rays, protocol, meta, data, out)
        if meta["snapshot"] or against:
            rows = regression(folder, meta, traces, rays, against, out)
            results["regression"] = rows
            passed &= all(row["passed"] for row in rows)
    else:
        rows = af_images.score(folder, meta, against)
        results["images"] = rows
        write_csv(out / "images.csv", rows)
        # None means no quality decision, not an exact image match.
        passed = not any(row["passed"] is False for row in rows)
        if against is None:
            data["issues"].append("Chỉ kiểm hồ sơ ảnh. Chưa chọn phiên đối chứng --against.")
        elif meta["settings"]["lodEnabled"]:
            data["issues"].append(
                "Chưa chốt ngưỡng chất lượng ở mức giảm. Chỉ báo sai số đo được."
            )
    entry = {
        k: manifest[k]
        for k in (
            "command",
            "variant",
            "session_id",
            "analysis_id",
            "checkout_sha",
            "index_sha256",
        )
    }
    write_json(out / "batch_entry.json", entry)
    manifest["af_outputs"] = {p.name: digest(p) for p in sorted(out.iterdir()) if p.is_file()}
    return passed
