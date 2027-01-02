"""Validate local experiment copies against archived captures.

Dashboards are derived reports, not evidence of a capture.
"""
from pathlib import Path
import re
import sys

from .files import ROOT, digest, read_csv, read_json, require
from .initial_protocol import seal
from .targets import AF_TARGET, AF_VARIANT, B2_TARGET

REPO = ROOT.parents[1]
COLLECTOR = REPO / "benchmarks"
RAW = REPO / "benchmarks/results"
VARIANTS = {
    "initial": ("B0",),
    "euler": ("B0",),
    "benchmark": ("B0/B1",),
    "b2": ("B2",),
    "frame": ("B2", AF_VARIANT),
    "af": (AF_VARIANT,),
}


def identifier(value):
    """Require a single protocol ID without path separators."""
    require(re.fullmatch("[A-Za-z0-9_-]{1,80}", value), "INVALID_ID")
    return value


def session_path(name):
    """Reject redirected session directories and indices."""
    path = RAW / identifier(name)
    require(
        path.resolve() == path
        and (path / "index.json").resolve() == path / "index.json",
        "SESSION_LINK",
    )
    return path


AB_DESIGN = "ab_scalability"


def check_batch_schema(batch):
    """A reduced plan must be explicit. Never infer it from an incomplete A-F block."""
    require(isinstance(batch, dict), "BATCH_SCHEMA")
    keys = set(batch)
    if "design" in batch:
        require(
            keys == {"batch_id", "sessions", "blocks", "design"}
            and batch["design"] == AB_DESIGN,
            "BATCH_SCHEMA",
        )
        require(isinstance(batch["blocks"], list) and batch["blocks"], "BATCH_BLOCKS")
    else:
        require(
            keys in ({"batch_id", "sessions"}, {"batch_id", "sessions", "blocks"}),
            "BATCH_SCHEMA",
        )
        require(isinstance(batch.get("blocks", []), list), "BATCH_BLOCKS")


def select(path):
    """Pin one analysis per capture, before computing any statistics."""
    require(path.is_relative_to(ROOT / "inputs"), "BATCH_PATH")
    batch = read_json(path, strict=True)
    check_batch_schema(batch)
    identifier(batch["batch_id"])
    entries = batch["sessions"]
    require(isinstance(entries, list) and entries, "EMPTY_BATCH")
    seen = set()
    for entry in entries:
        require(
            set(entry) == {
                "command",
                "variant",
                "session_id",
                "analysis_id",
                "checkout_sha",
                "index_sha256",
            },
            "BATCH_SCHEMA",
        )
        kind = entry["command"]
        if batch.get("design") == AB_DESIGN:
            require(kind in ("frame", "af") and entry["variant"] == AF_VARIANT, "AB_SOURCE")
        require(kind in VARIANTS and entry["variant"] in VARIANTS[kind], "BATCH_VARIANT")
        identifier(entry["analysis_id"])
        session = session_path(entry["session_id"])
        index = session / "index.json"
        if kind in ("frame", "af"):
            frame_adapter().safe_path(index)
        require(digest(index) == entry["index_sha256"], "BATCH_INDEX")
        pinned = read_json(index, strict=True)
        if kind == "frame":
            adapter = frame_adapter()
            meta, _ = adapter.verify(session)
            require(
                meta["variant"] == entry["variant"]
                and meta["source"] == "renderer",
                "BATCH_SOURCE",
            )
            captures = [("capture", meta["capture_id"]), ("frame", seal(meta["artifacts"]))]
        elif kind == "af":
            from .development import evaluate as af
            meta, _ = af.adapter().verify(session)
            require(meta["source"] == "gpu" and meta["variant"] == AF_VARIANT, "BATCH_SOURCE")
            captures = [("capture", meta["capture_id"]), ("af", seal(meta["artifacts"]))]
        elif kind == "benchmark":
            path = session / "plan.json"
            require(digest(path) == pinned["plan_sha256"], "PLAN_HASH")
            meta = read_json(path, strict=True)
            captures = [("benchmark", meta["session_id"])]
            for rid, expected in pinned["manifests"].items():
                path = session / "raw" / identifier(rid) / "manifest.json"
                if not path.exists():
                    path = session / "controls" / rid / "manifest.json"
                require(path.resolve() == path and digest(path) == expected, "MANIFEST_HASH")
                run = read_json(path, strict=True)
                captures.append((rid, run["start_utc"], seal(run["artifacts"])))
        else:
            run = "B2" if kind == "b2" else "B0_" + kind
            path = session / "raw" / run / "manifest.json"
            require(
                path.resolve() == path
                and digest(path) == pinned["manifest_sha256"],
                "MANIFEST_HASH",
            )
            meta = read_json(path, strict=True)
            require(
                meta["variant"] == entry["variant"]
                and meta["source"] == "gpu",
                "BATCH_SOURCE",
            )
            captures = [
                ("capture", meta["capture_id"]),
                (kind, meta["utc"], seal(meta["artifacts"])),
            ]
        if entry["variant"] == "B2":
            require(meta.get("target") == B2_TARGET, "BATCH_TARGET")
        if entry["variant"] == AF_VARIANT:
            require(meta.get("target") == AF_TARGET, "BATCH_TARGET")
        require(
            meta["session_id"] == entry["session_id"]
            and meta["checkout_sha"] == entry["checkout_sha"],
            "BATCH_IDENTITY",
        )
        # A new analysis ID does not make a new observation. Reject
        # repeated sessions, pinned indices and capture identities.
        keys = {("session", session.name.casefold()), ("index", entry["index_sha256"]), *captures}
        require(seen.isdisjoint(keys), "DUPLICATE_CAPTURE")
        seen.update(keys)
    return batch


def check_selection(batch, kind, session, analysis, meta, manifest):
    """Check batch membership, if requested, and record provenance."""
    index = digest(session / "index.json")
    if batch:
        # Replay plans lack a variant. Only frame allows two targets.
        variant = meta["variant"] if kind == "frame" else VARIANTS[kind][0]
        require(
            any(
                s["command"] == kind
                and s["variant"] == variant
                and s["session_id"] == session.name
                and s["analysis_id"] == analysis
                and s["checkout_sha"] == meta["checkout_sha"]
                and s["index_sha256"] == index
                for s in batch["sessions"]
            ),
            "OUTSIDE_BATCH",
        )
        manifest["batch_id"] = batch["batch_id"]
    manifest.update(
        session_id=session.name,
        analysis_id=analysis,
        checkout_sha=meta["checkout_sha"],
        snapshot_sha=meta["snapshot_sha"],
        index_sha256=index,
        verified=True,
    )


def collector():
    # Resolve sibling imports from the collector, not archived code.
    if str(COLLECTOR) not in sys.path:
        sys.path.insert(0, str(COLLECTOR))
    from b0_b1 import analyze
    from b0 import capture as initial_capture
    return analyze, initial_capture


def frame_adapter():
    if str(COLLECTOR) not in sys.path:
        sys.path.insert(0, str(COLLECTOR))
    from common.frame import capture as frame_capture
    return frame_capture


def manual_frame(config, track, manifest, batch):
    """Verify the signed frame index and the selected local copy."""
    adapter = frame_adapter()
    exp = read_json(config, strict=True)
    require(exp.pop("experiment_sha256") == seal(exp), "EXPERIMENT_HASH")
    if "invalid" in exp:
        raise ValueError(exp["invalid"])
    session = session_path(exp["raw"]["session_id"])
    analysis = identifier(exp["analysis_id"])
    require(
        config == ROOT / "inputs" / session.name / analysis / "frame/experiment.json",
        "EXPERIMENT_PATH",
    )
    # The local checksum alone cannot attest to a renderer run.
    # Reconstruct the experiment from the verified archive.
    meta, path = adapter.verify(session)
    require(exp == adapter.experiment(session, analysis, meta, path), "FRAME_EXPERIMENT")
    require(
        adapter.checked_inventory(config.parent, ["experiment.json"]) == meta["artifacts"],
        "FRAME_COPY_HASH",
    )
    for name in meta["artifacts"]:
        track(config.parent / name)
    check_selection(batch, "frame", session, analysis, meta, manifest)
    manifest.update(
        experiment=exp,
        source=meta["source"],
        capture_mode=meta["capture_mode"],
        capture_id=meta["capture_id"],
        variant=meta["variant"],
        protocol=meta["schema"],
        target=meta["target"],
        build_id=meta["build_id"],
        gpu_scope=meta["gpu_scope"],
    )
    return meta


def probe(config, kind, rays, track, manifest, batch, test_only):
    """Validate a B0 probe and read the selected local payload."""
    exp = read_json(config, strict=True)
    require(exp.pop("experiment_sha256") == seal(exp), "EXPERIMENT_HASH")
    meta = exp["raw"]
    session = session_path(meta["session_id"])
    analysis = identifier(exp["analysis_id"])
    require(
        config == ROOT / "inputs" / session.name / analysis / kind / "experiment.json"
        and exp[kind] == kind + ".csv",
        "EXPERIMENT_PATH",
    )
    require(
        exp["raw_manifest"] == f"benchmarks/results/{session.name}/raw/B0_{kind}/manifest.json"
        and meta["run_id"] == "B0_" + kind,
        "RAW_PATH",
    )
    _, adapter = collector()
    protocol = adapter.PROBES[kind]
    track(protocol.SPEC_FILE)
    require(meta["source"] == ("fixture" if test_only else "gpu"), "PROBE_SOURCE")
    if test_only:
        require(kind == "initial", "FIXTURE_KIND")
        protocol.validate(meta, rays, test_only=True)
    else:
        raw, path = adapter.verify(session, kind)
        require(raw == meta and digest(path) == exp["manifest_sha256"], "RAW_MANIFEST")
        require(exp["adapter_sha256"] == digest(Path(adapter.__file__)), "ADAPTER_HASH")
        check_selection(batch, kind, session, analysis, meta, manifest)
        manifest.update(capture_id=meta["capture_id"], origin_sha=meta["origin_sha"])
    manifest.update(
        experiment=exp,
        session_id=session.name,
        analysis_id=analysis,
        variant="B0",
        source=meta["source"],
        run_id=meta["run_id"],
        schema=meta["schema"],
        protocol=protocol.SPEC["version"],
    )
    return protocol.read_payload(track(config.with_name(kind + ".csv")), meta)


def b2_trace(config, rays, track, manifest, batch):
    """Verify the B2 capture and its local copy before scoring."""
    from . import b2
    if str(COLLECTOR) not in sys.path:
        sys.path.insert(0, str(COLLECTOR))
    from b2 import capture as b2_capture
    exp = read_json(config, strict=True)
    require(exp.pop("experiment_sha256") == seal(exp), "EXPERIMENT_HASH")
    session = session_path(exp["raw"]["session_id"])
    analysis = identifier(exp["analysis_id"])
    require(
        config == ROOT / "inputs" / session.name / analysis / "b2/experiment.json",
        "EXPERIMENT_PATH",
    )
    meta, path = b2_capture.verify(session)
    require(
        exp["raw"] == meta
        and exp["raw_manifest"] == path.relative_to(REPO).as_posix()
        and digest(path) == exp["manifest_sha256"],
        "RAW_MANIFEST",
    )
    require(exp["adapter_sha256"] == digest(b2_capture.ADAPTER), "ADAPTER_HASH")
    track(b2.SPEC_FILE)
    steps = config.with_name("steps.csv")
    require(
        steps.resolve() == steps
        and digest(track(steps)) == meta["artifacts"]["steps.csv"]["sha256"],
        "B2_STEPS_HASH",
    )
    traces = b2.read_steps(steps, rays)
    check_selection(batch, "b2", session, analysis, meta, manifest)
    manifest.update(
        experiment=exp,
        variant="B2",
        source="gpu",
        capture_id=meta["capture_id"],
        run_id=meta["run_id"],
        schema=meta["schema"],
        target=meta["target"],
        build_id=meta["build_id"],
        frame_id=meta["frame_id"],
    )
    return traces


def benchmark(config, exp, manifest, batch):
    """Recheck raw runs, including controls and rejected pairs."""
    require(exp.get("collector") == "b1-v1", "BENCHMARK_SOURCE")
    session = session_path(exp["session_id"])
    analysis = identifier(config.parent.parent.name)
    scene = exp["scene"]
    adapter, _ = collector()
    require(
        scene in adapter.SCENES
        and config == ROOT / "inputs" / session.name / analysis / scene / "experiment.json",
        "EXPERIMENT_PATH",
    )
    plan, index, gate, cases, _, jobs = adapter.verified_session(session)
    expected, frames, _ = adapter.scene_inputs(session, plan, index, gate, jobs, scene, [], [])
    tables = dict(cases)
    if frames:
        tables["frames"] = frames
    for name, rows in tables.items():
        path = config.with_name(name + ".csv")
        require(path.resolve() == path, "CSV_LINK")
        expected[name] = path.name
        expected["csv_sha256"][name] = digest(path)
        # Mirror CSV serialization: missing is blank, not zero.
        values = [{k: "" if v is None else str(v) for k, v in row.items()} for row in rows]
        require(read_csv(path) == values, "RAW_TABLE " + name)
    require(exp == expected, "RAW_EXPERIMENT")
    check_selection(batch, "benchmark", session, analysis, plan, manifest)
    manifest.update(source="b1-v1", variant="B0/B1", validation_id=gate["validation_id"])
