"""Validate GPU trials at common affine checkpoints.

Read steps.csv, attempts.csv and checked ray and solver settings.
Write checkpoint, error, solver, event and convergence CSVs without
creating a B2 lock. Example via the adapter:
python benchmarks/b1/run.py af-analyze --session benchmarks/results/b --analysis-id check
"""
from itertools import groupby
import math

from . import b2
from .files import number, read_csv, require, write_csv
from .initial_protocol import fp32

ATTEMPTS = "case attempt h error accepted rhs reason".split()
COUNTERS = "accepted rejected rhs sphere_tests".split()


def levels(settings):
    if settings["adaptiveEnabled"]:
        return {"adaptive": settings["h"]}
    return b2.LEVELS


def inputs(rays, settings):
    """Input order is also the order in both GPU output streams."""
    lines = b2.inputs(rays).splitlines(keepends=True)
    count = len(levels(settings)) * len(b2.cases(rays))
    return b"".join(lines[:count])


def proposal(h, error, retry, settings):
    """Replay the DP5(4) step controller, not the trajectory.

    Parameters
    ----------
    h : float
        Actual trial length in normalized affine parameter, after
        clipping to the next checkpoint.
    error : float or None
        Scaled RMS error over the eight state components. A stage
        or geometry failure uses None to force the minimum factor.
    retry : bool
        Whether this trial followed a rejection at the same lambda.
    settings : dict
        Safety factor, growth limits and bounds on the next step.

    Returns
    -------
    float
        Next proposal before clipping to the checkpoint grid.

    Notes
    -----
    The embedded difference scales as h**5, hence the exponent
    -1/5. Zero error selects maximum growth, but a retry cannot
    increase the factor above one.
    """
    if error is None:
        factor = settings["minFactor"]
    elif error == 0:
        factor = settings["maxFactor"]
    else:
        factor = settings["safety"] * error ** (-0.2)
        factor = max(settings["minFactor"], min(factor, settings["maxFactor"]))
    if retry:
        factor = min(factor, 1.0)
    return max(settings["h_min"], min(h * factor, settings["h_max"]))


def check_trial(row, previous, trial, index, adaptive, spheres):
    """Check one attempt against consecutive cumulative trace rows.

    Parameters
    ----------
    row, previous : dict
        Current and preceding rows of steps.csv in the same case.
    trial : dict
        Per-attempt decision, error and actual RHS count.
    index : int
        One-based attempt number within this case and level.
    adaptive : bool
        Use seven-stage DP5(4) rules instead of fixed DP5.
    spheres : int
        Number of sphere tests charged to an accepted segment.

    Returns
    -------
    accepted : bool
        Whether the trial advanced lambda in binary32.
    error : float or None
        Recorded error estimate, or None for a blank field.

    Raises
    ------
    ValueError
        If the streams disagree or a rejected trial changes the
        committed state, first contact or sphere-test count.
    """
    h = number(row["h"])
    require(
        trial["case"] == row["case"]
        and int(trial["attempt"]) == index
        and number(trial["h"]) == h
        and trial["accepted"] in ("0", "1"),
        "AF_ATTEMPT",
    )
    accepted = trial["accepted"] == "1"
    rhs = int(trial["rhs"])
    error = number(trial["error"]) if trial["error"] != "" else None
    reason = trial["reason"]
    stage = int(row["stage"])
    if accepted:
        require(reason == "running" and stage == 0, "AF_ACCEPT_REASON")
        if adaptive:
            require(rhs == 7 and error is not None and 0 <= error <= 1, "AF_DP54_ACCEPT")
        else:
            require(rhs == 6 and error is None, "AF_DP5_ACCEPT")
        lam = number(previous["lambda"])
        require(number(row["lambda"]) == fp32(lam + h) > lam, "AF_LAMBDA")
    else:
        require(adaptive and 0 <= rhs <= 7 and 0 <= stage <= 7, "AF_REJECT")
        if reason == "error_too_large":
            require(error is not None and error > 1 and rhs == 7 and stage == 0, "AF_ERROR")
        else:
            require(
                reason in ("horizon", "pole", "nonfinite", "angular_step", "no_progress")
                and (error is None or error >= 0),
                "AF_STAGE_ERROR",
            )
            if reason == "no_progress":
                lam = number(previous["lambda"])
                require(
                    stage == 0
                    and rhs == 0
                    and error is None
                    and fp32(lam + h) == lam,
                    "AF_NO_PROGRESS",
                )
            elif reason == "angular_step":
                require(stage == 7 and rhs == 7 and error is not None, "AF_ANGULAR_STEP")
            else:
                # Singular coordinates fail before the RHS call.
                # A nonfinite slope or norm may fail after it.
                expected = (stage - 1, stage) if reason == "nonfinite" else (stage - 1,)
                require(1 <= stage <= 7 and rhs in expected and error is None, "AF_PARTIAL_RHS")
        for key in ("lambda", *b2.STATE, *b2.CONTACT):
            require(row[key] == previous[key], f"AF_REJECT_CHANGED {key}")
    increments = [int(accepted), int(not accepted), rhs, spheres if accepted else 0]
    actual = [int(row[key]) - int(previous[key]) for key in COUNTERS]
    require(actual == increments, "AF_COUNTERS")
    return accepted, error


def check_contact(row, previous, count):
    """Validate the first hit and its persistence across attempts."""
    event = row["event"]
    index = int(row["object"])
    at = number(row["event_lambda"])
    rgba = [number(row[key]) for key in b2.CONTACT[3:]]
    require(
        event in ("running", "capture", "escape", "disk", "object")
        and (0 <= index < count if event == "object" else index == -1),
        "AF_EVENT",
    )
    if event == "running":
        require(at == -1 and rgba == [0] * 4, "AF_EMPTY_EVENT")
    if previous is not None and previous["event"] != "running":
        require(all(row[key] == previous[key] for key in b2.CONTACT), "AF_FIRST_EVENT_CHANGED")
    elif event != "running":
        start = number(previous["lambda"]) if previous is not None else 0.0
        require(start <= at <= number(row["lambda"]), "AF_EVENT_LAMBDA")


def check_trace(rows, attempts, ray, initial_h, settings):
    """Validate one GPU trace from launch to its stopping point.

    Parameters
    ----------
    rows : list of dict
        Initial state followed by one row per attempt, including
        rejections. The eight state fields follow b2.STATE.
    attempts : iterator of dict
        Shared trial stream. The initial state consumes no trial.
    ray : dict
        End lambda, optional checkpoint count and scene geometry.
    initial_h : float
        Fixed step or initial adaptive proposal in normalized lambda.
    settings : dict
        Controller, step budgets and stopping rules for this capture.

    Raises
    ------
    ValueError
        If the trace violates the protocol, including a retry after
        a terminal failure or a missing final stop.
    """
    adaptive = settings["adaptiveEnabled"]
    spheres = len(ray.get("spheres", []))
    target = ray["end"]
    spacing = target / (ray.get("checkpoints", 2) - 1)
    next_mark = spacing
    next_h = initial_h
    retry = False
    require(1 <= len(rows) <= settings["maxAttempts"] + 1, "AF_ATTEMPT_BUDGET")
    for i, row in enumerate(rows):
        previous = rows[i - 1] if i else None
        h, lam = number(row["h"]), number(row["lambda"])
        state = [number(row[key]) for key in b2.STATE]
        require(number(row["target"]) == target and 0 <= lam <= target and h > 0, "AF_TARGET")
        require(state[1] > 1 and 0 < state[2] < math.pi and state[4] > 0, "AF_STATE")
        if i == 0:
            require(
                h == initial_h
                and lam == 0
                and int(row["stage"]) == 0
                and [int(row[key]) for key in COUNTERS] == [0, 0, 0, spheres],
                "AF_ORIGIN",
            )
        else:
            # Clipping can leave less than h_min. That remainder
            # must still pass the ordinary acceptance test.
            remaining = fp32(next_mark - number(previous["lambda"]))
            expected = min(next_h, remaining) if adaptive else initial_h
            # GPU pow() and FP32 rounding can differ from FP64.
            require(
                math.isclose(h, expected, rel_tol=2e-5 if adaptive else 0)
                and h <= remaining,
                "AF_STEP_SIZE",
            )
            attempt = next(attempts, None)
            require(attempt is not None, "AF_MISSING_ATTEMPT")
            accepted, error = check_trial(row, previous, attempt, i, adaptive, spheres)
            if adaptive:
                # A geometric veto overrides even a small error.
                controller_error = (
                    error if accepted or attempt["reason"] == "error_too_large" else None
                )
                next_h = proposal(h, controller_error, retry, settings)
                retry = not accepted
                if retry:
                    # No progress and stage-one failure terminate
                    # the march even if a smaller step exists.
                    require(
                        attempt["reason"] != "no_progress"
                        and int(row["stage"]) != 1
                        and h > settings["h_min"]
                        and next_h < h,
                        "AF_NO_RETRY",
                    )
            if accepted and lam == next_mark:
                next_mark += spacing
        check_contact(row, previous, spheres)
        # The first contact may lie inside a step. Early termination
        # stops at the endpoint, even if it also crosses a boundary.
        stop = "running"
        if settings["earlyTerminationEnabled"] and row["event"] in ("disk", "object"):
            stop = row["event"]
        elif state[1] <= settings["captureRadius"] and state[5] < 0:
            stop = "capture"
        elif state[1] >= settings["escapeRadius"] and state[5] > 0:
            stop = "escape"
        elif lam == target:
            stop = "end"
        require(
            int(row["accepted"]) <= settings["maxSteps"]
            and row["reason"] == stop
            and (stop == "running") == (i + 1 < len(rows)),
            "AF_STOP",
        )


def read_traces(folder, rays, settings):
    """Consume step and attempt streams in the prescribed case order."""
    steps = read_csv(folder / "steps.csv", b2.HEADER)
    trials = read_csv(folder / "attempts.csv", ATTEMPTS)
    require(list(steps[0]) == b2.HEADER and list(trials[0]) == ATTEMPTS, "AF_HEADERS")
    traces = {}
    streams = groupby(steps, key=lambda row: row["case"])
    attempts = iter(trials)
    for level, h in levels(settings).items():
        for ray in b2.cases(rays):
            name, stream = next(streams, (None, None))
            require(name == ray["case"], "AF_CASE_ORDER")
            rows = list(stream)
            check_trace(rows, attempts, ray, h, settings)
            traces[level, name] = rows
    require(next(streams, None) is None and next(attempts, None) is None, "AF_EXTRA_TRACE")
    return traces


def checkpoints(traces, level, rays):
    """Select the origin and accepted endpoints at the exact R0 grid."""
    from .compare import COLUMNS
    samples = []
    for ray in rays:
        trace = traces[level, ray["case"]]
        require(
            trace[-1]["reason"] == "end"
            and all(r["event"] == "running" for r in trace),
            "AF_BASE_SEGMENT",
        )
        targets = [i * ray["end"] / (ray["checkpoints"] - 1) for i in range(ray["checkpoints"])]
        rows = []
        for i, row in enumerate(trace):
            # A retry can repeat a checkpoint without advancing it.
            if i and row["accepted"] == trace[i - 1]["accepted"]:
                continue
            if number(row["lambda"]) in targets:
                rows.append(row)
        require([number(row["lambda"]) for row in rows] == targets, "AF_CHECKPOINT_ORDER")
        samples.extend({key: row[key] for key in COLUMNS} for row in rows)
    require(len(samples) == 83, "AF_CHECKPOINT_COUNT")
    return samples


def score(traces, rays, protocol, meta, data, out):
    """Check each trace level against R0 and independent event roots.

    Parameters
    ----------
    traces : dict
        Validated step streams keyed by level and case.
    rays : list of dict
        Base rays and their affine grids.
    protocol : dict
        Reference solver settings and error limits.
    meta : dict
        Captured solver, tolerance and configuration.
    data : dict
        Report updated with reference, ray and event results.
    out : pathlib.Path
        Directory for checkpoint and diagnostic CSVs.

    Returns
    -------
    bool
        True only if all ray groups and event cases pass. A failed
        R0 control invalidates the comparison instead of scoring a
        GPU failure.

    Notes
    -----
    For adaptive traces, h identifies the initial proposal, not a
    uniform step. Forced checkpoints change the trial sequence, so
    these RHS counts do not measure rendering work.
    """
    import numpy as np
    import scipy
    from .reference import reference
    from .compare import compare

    settings = meta["settings"]
    data["manifest"].update(
        numpy=np.__version__,
        scipy=scipy.__version__,
        reference_config={k: protocol[k] for k in ("tight", "control", "limits")},
    )
    summary, points = reference(rays, protocol)
    data["reference"] = summary
    write_csv(out / "reference.csv", summary)
    write_csv(out / "checkpoints.csv", points)
    require(all(row["passed"] for row in summary), "R0_CONTROL")
    answers = {r["case"]: b2.event_reference(r, protocol) for r in b2.SPEC["events"]}
    groups, events, errors = [], [], []
    for level, h in levels(settings).items():
        info = dict(config=meta["config"], level=level, h=h, tolerance=meta["tolerance"])
        samples = checkpoints(traces, level, rays)
        write_csv(out / f"checkpoints_{level}.csv", samples)
        stats, details = compare(settings["solver"], samples, points, protocol["limits"])
        groups.extend(
            dict(info, checkpoints=ray["checkpoints"], **row)
            for ray, row in zip(rays, stats)
        )
        errors.extend(dict(info, **row) for row in details)
        for name, (expected, index, target) in answers.items():
            row = traces[level, name][-1]
            event = "miss" if row["event"] == "running" else row["event"]
            obj = int(row["object"])
            match = (event, obj) == (expected, index)
            actual = None if event == "miss" else number(row["event_lambda"])
            error = abs(actual - target) if match and target is not None else None
            passed = match and (error is None or error <= protocol["limits"]["event_lambda"])
            events.append(
                dict(
                    info,
                    case=name,
                    event=event,
                    object=obj,
                    event_lambda=actual,
                    expected=expected,
                    expected_object=index,
                    reference_lambda=target,
                    lambda_error=error,
                    stop=row["reason"],
                    stop_lambda=number(row["lambda"]),
                    passed=passed,
                    **{k: int(row[k]) for k in COUNTERS},
                )
            )
    data["af"].update(groups=groups, events=events)
    write_csv(out / "solvers.csv", groups)
    write_csv(out / "errors.csv", errors)
    write_csv(out / "events.csv", events)
    write_csv(
        out / "convergence.csv",
        [
            dict(
                case=g["case"],
                level=g["level"],
                h=g["h"],
                tolerance=g["tolerance"],
                atol=settings["atol"] if settings["adaptiveEnabled"] else None,
                rtol=settings["rtol"] if settings["adaptiveEnabled"] else None,
                xyz=g["max_xyz"],
                angle=g["max_angle"],
                accepted=g["accepted"],
                rejected=g["rejected"],
                rhs=g["rhs"],
            )
            for g in groups
        ],
    )
    return all(row["passed"] for row in groups + events)
