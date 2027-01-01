"""Check B2 configuration A against 83 R0 samples per step size."""
from itertools import groupby
import math

from .files import ROOT, digest, number, read_csv, read_json, require, write_csv, write_json

SPEC_FILE = ROOT / "configs/b2.json"
SPEC = read_json(SPEC_FILE, strict=True)
FLAGS = ("adaptiveEnabled", "earlyTerminationEnabled", "lodEnabled")
LEVELS = {"h": SPEC["h"], "half": SPEC["h"] / 2}
STATE = "T r theta phi dT dr dtheta dphi".split()
CONTACT = "event object event_lambda red green blue alpha".split()
HEADER = [
    "case",
    "h",
    "target",
    "lambda",
    *STATE,
    "accepted",
    "rejected",
    "rhs",
    "sphere_tests",
    "reason",
    "stage",
    *CONTACT,
]


def cases(rays):
    """Check configuration A and return the prescribed case order."""
    require(
        [r["case"] for r in rays] == ["radial", "circle", "inclined"]
        and [r["checkpoints"] for r in rays] == [33, 33, 17],
        "B2_RAYS",
    )
    require(SPEC["configuration"] == "A" and all(SPEC[k] is False for k in FLAGS), "B2_FLAGS")
    require(
        [r["case"] for r in SPEC["events"]] == [
            "capture",
            "escape",
            "sphere_hit",
            "sphere_miss",
            "disk",
        ],
        "B2_EVENTS",
    )
    return [*rays, *SPEC["events"]]


def inputs(rays, *, levels=LEVELS, settings=SPEC):
    """Encode each case at h and h/2 in the GPU trace input format."""
    lines = []
    for h in levels.values():
        for ray in cases(rays):
            spheres = ray.get("spheres", [])
            require(
                len(spheres) <= settings["maxObjects"]
                and 0 < ray["end"] / h <= settings["maxSteps"]
                and (ray["end"] / h).is_integer(),
                "B2_SETTINGS",
            )
            fields = [
                ray["case"],
                h,
                ray["end"],
                *ray["origin"],
                *ray["direction"],
                *ray.get("disk", [0, 0]),
                len(spheres),
            ]
            lines.append(" ".join(map(str, fields + [v for sphere in spheres for v in sphere])))
    return ("\n".join(lines) + "\n").encode("ascii")


def read_steps(path, rays):
    """Validate fixed-step GPU traces before selecting R0 checkpoints.

    Parameters
    ----------
    path : pathlib.Path
        Captured steps.csv with the initial row and all endpoints.
    rays : list of dict
        Ordered base rays, followed in the file by event cases.

    Returns
    -------
    dict
        CSV rows keyed by (level, case). The FP32 state is
        (T, r, theta, phi) followed by their affine derivatives.

    Raises
    ------
    ValueError
        If ordering, counters, state, contact or stop is invalid.

    Notes
    -----
    At endpoint i, lambda is i*h and the solver has spent 6*i
    RHS calls. The initial containment test also counts towards
    sphere work. A first hit stays fixed even if the ray continues
    to a different stopping boundary.
    """
    rows = read_csv(path, HEADER)
    require(list(rows[0]) == HEADER, "B2_HEADER")
    groups = {(level, ray["case"]): ray for level in LEVELS for ray in cases(rays)}
    traces = {}
    streams = groupby(rows, key=lambda r: (number(r["h"]), r["case"]))
    for key, ray in groups.items():
        h = LEVELS[key[0]]
        actual, stream = next(streams, (None, None))
        require(actual == (h, ray["case"]), "B2_CASE_ORDER")
        trace = list(stream)
        require(1 <= len(trace) <= 1 + ray["end"] / h, "B2_LENGTH")
        first = None
        count = len(ray.get("spheres", []))
        for i, row in enumerate(trace):
            lam = i * h
            require(
                number(row["lambda"]) == lam
                and number(row["target"]) == ray["end"],
                "B2_LAMBDA",
            )
            require(
                [
                    int(row[k])
                    for k in ("accepted", "rejected", "rhs", "sphere_tests", "stage")
                ] == [i, 0, 6 * i, count * (i + 1), 0],
                "B2_COUNTERS",
            )
            state = [number(row[k]) for k in STATE]
            require(state[1] > 1 and 0 < state[2] < math.pi and state[4] > 0, "B2_STATE")
            stop = "running"
            if state[1] <= SPEC["captureRadius"] and state[5] < 0:
                stop = "capture"
            elif state[1] >= SPEC["escapeRadius"] and state[5] > 0:
                stop = "escape"
            elif lam == ray["end"]:
                stop = "end"
            require(
                row["reason"] == stop
                and (stop == "running") == (i + 1 < len(trace)),
                "B2_STOP",
            )
            contact = tuple(row[k] for k in CONTACT)
            event, obj, t = row["event"], int(row["object"]), number(row["event_lambda"])
            rgba = [number(v) for v in contact[3:]]
            require(
                event in ("running", "capture", "escape", "object", "disk")
                and (0 <= obj < count if event == "object" else obj == -1),
                "B2_EVENT",
            )
            if first is None and event != "running":
                require(max(0, lam - h) <= t <= lam, "B2_EVENT_LAMBDA")
                first = contact
            if first is None:
                require(t == -1 and rgba == [0] * 4, "B2_EMPTY_EVENT")
            else:
                require(contact == first, "B2_FIRST_EVENT_CHANGED")
        traces[key] = trace
    require(next(streams, None) is None, "B2_EXTRA_TRACE")
    return traces


def checkpoints(traces, level, rays):
    """Sample each complete event-free segment without interpolation."""
    from .compare import COLUMNS
    rows = []
    for ray in rays:
        trace = traces[level, ray["case"]]
        stride, rest = divmod(len(trace) - 1, ray["checkpoints"] - 1)
        require(
            stride > 0
            and rest == 0
            and trace[-1]["reason"] == "end"
            and all(r["event"] == "running" for r in trace),
            "B2_BASE_SEGMENT",
        )
        rows.extend({k: r[k] for k in COLUMNS} for r in trace[::stride])
    require(len(rows) == 83, "B2_CHECKPOINTS")
    return rows


def event_reference(ray, protocol, settings=SPEC):
    """Find the first contact independently of the GPU step stream.

    Parameters
    ----------
    ray : dict
        Directed event case with Cartesian origin and direction,
        normalized end lambda and any sphere or disk geometry.
    protocol : dict
        Tight and control DOP853 settings and the event error limit.
    settings : dict, optional
        Capture and escape radii in Schwarzschild units. By default
        use the frozen B2 parameters, not the development settings.

    Returns
    -------
    event : str
        One of capture, escape, object, disk or miss.
    index : int
        Zero-based sphere index, or -1 for other events.
    t : float or None
        Normalized affine parameter at contact, or None for a miss.

    Raises
    ------
    ValueError
        If a radial case is malformed, the disk root is outside the
        annulus, or the two reference roots disagree beyond 1% of
        the event tolerance.

    Notes
    -----
    Radial rays follow x = x0 +/- lambda. For the disk, bracket
    y(lambda) = 0 on the Cartesian FP64 trajectory and return the
    tight root only after checking the control solve.
    """
    name = ray["case"]
    x = ray["origin"][0]
    if name != "disk":
        require(
            x > 1
            and ray["origin"][1:] == [0, 0]
            and ray["direction"] == ([-1, 0, 0] if name == "capture" else [1, 0, 0]),
            "B2_RADIAL_REFERENCE",
        )
    if name == "capture":
        return "capture", -1, x - settings["captureRadius"]
    if name == "escape":
        return "escape", -1, settings["escapeRadius"] - x
    if name.startswith("sphere_"):
        # x(lambda) = x0 + lambda, y = z = 0. Earliest entry wins, even
        # if the first listed sphere is farther down the same segment.
        entries = []
        for i, (cx, cy, cz, radius) in enumerate(ray["spheres"]):
            disc = radius**2 - cy**2 - cz**2
            if disc >= 0 and cx - x + math.sqrt(disc) >= 0:
                entry = max(0., cx - x - math.sqrt(disc))
                if entry <= ray["end"]:
                    entries.append((entry, i))
        if not entries:
            return "miss", -1, None
        # Equal entry times favor the lower sphere index. In a
        # mixed GPU segment, radial boundaries win ties, then
        # the disk, then spheres. These cases isolate each class.
        t, index = min(entries)
        return "object", index, t

    import numpy as np
    from scipy.optimize import brentq
    from .reference import integrate
    require(name == "disk", "B2_EVENT_REFERENCE")
    roots = []
    for config in ("tight", "control"):
        def point(t):
            if t == 0:
                return ray["origin"]
            return integrate(ray, np.array([0., t]), protocol[config])[-1, :3]

        t = brentq(lambda u: point(u)[1], 0., ray["end"])
        require(ray["disk"][0] <= np.linalg.norm(point(t)) <= ray["disk"][1], "B2_DISK_RADIUS")
        roots.append(t)
    require(
        abs(roots[0] - roots[1]) <= protocol["limits"]["event_lambda"] / 100,
        "B2_DISK_CONTROL",
    )
    return "disk", -1, roots[0]


def evaluate(traces, rays, points, protocol, data, out):
    """Score the fixed step and its half-step control against R0.

    Parameters
    ----------
    traces : dict
        Validated GPU rows keyed by (level, case).
    rays, points : list of dict
        Base rays and their ordered R0 checkpoints, respectively.
    protocol : dict
        Reference settings and numerical acceptance limits.
    data : dict
        Report updated with groups, events and artifact digests.
    out : pathlib.Path
        Output directory for the CSVs and conditional step lock.

    Returns
    -------
    bool
        True only if every ray and event passes at both resolutions.

    Notes
    -----
    Only a pass writes b2_lock.json for the coarser h. The two
    FP32 levels compare errors and costs, not convergence order.
    """
    from .compare import compare
    refs = {r["case"]: event_reference(r, protocol) for r in SPEC["events"]}
    groups, errors, events = [], [], []
    for level, h in LEVELS.items():
        samples = checkpoints(traces, level, rays)
        write_csv(out / f"checkpoints_{level}.csv", samples)
        summary, details = compare("B2", samples, points, protocol["limits"])
        groups.extend(
            dict(h=h, checkpoints=ray["checkpoints"], **row)
            for ray, row in zip(rays, summary)
        )
        errors.extend(dict(h=h, **row) for row in details)
        for name, (expected, index, target) in refs.items():
            row = traces[level, name][-1]
            event = "miss" if row["event"] == "running" else row["event"]
            obj = int(row["object"])
            t = None if event == "miss" else number(row["event_lambda"])
            match = (event, obj) == (expected, index)
            # A miss has no event time. A wrong ID fails even though
            # an affine error is undefined for that pair.
            error = abs(t - target) if match and target is not None else None
            passed = match and (error is None or error <= protocol["limits"]["event_lambda"])
            events.append(
                dict(
                    case=name,
                    h=h,
                    event=event,
                    object=obj,
                    event_lambda=t,
                    expected=expected,
                    expected_object=index,
                    reference_lambda=target,
                    lambda_error=error,
                    stop=row["reason"],
                    stop_lambda=number(row["lambda"]),
                    accepted=int(row["accepted"]),
                    rejected=int(row["rejected"]),
                    rhs=int(row["rhs"]),
                    sphere_tests=int(row["sphere_tests"]),
                    passed=passed,
                )
            )
    write_csv(out / "solvers.csv", groups)
    write_csv(out / "errors.csv", errors)
    write_csv(out / "events.csv", events)
    convergence = []
    for ray in rays:
        coarse, fine = [g for g in groups if g["case"] == ray["case"]]
        convergence.append(
            dict(
                case=ray["case"],
                h=coarse["h"],
                half=fine["h"],
                xyz_h=coarse["max_xyz"],
                xyz_half=fine["max_xyz"],
                angle_h=coarse["max_angle"],
                angle_half=fine["max_angle"],
                rhs_h=coarse["rhs"],
                rhs_half=fine["rhs"],
            )
        )
    write_csv(out / "convergence.csv", convergence)
    passed = all(r["passed"] for r in groups + events)
    manifest = data["manifest"]
    manifest["b2_outputs"] = {path.name: digest(path) for path in sorted(out.glob("*.csv"))}
    data["b2"] = dict(groups=groups, events=events, locked_h=SPEC["h"] if passed else None)
    if passed:
        write_json(
            out / "b2_lock.json",
            dict(
                configuration="A",
                h=SPEC["h"],
                control_h=LEVELS["half"],
                capture_id=manifest["capture_id"],
                index_sha256=manifest["index_sha256"],
                build_id=manifest["experiment"]["raw"]["build_id"],
                **{k: SPEC[k] for k in FLAGS},
            ),
        )
        manifest["b2_outputs"]["b2_lock.json"] = digest(out / "b2_lock.json")
    return passed
