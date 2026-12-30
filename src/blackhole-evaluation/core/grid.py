"""Compare B0 and B1 at identical replay states, not adjacent frames."""
import re

from .files import read_csv, digest, require, number, ARCHIVE

DIAG = (
    "initial static orbit zoom y_only radius_only color_only velocity_only x_only "
    "repeat_x z_only mass_only reorder add remove empty empty_static restore restored_static"
).split()
ORIG = ["initial", "orbit", "x_only"]
UPLOAD = set("initial x_only z_only mass_only reorder add remove empty restore".split())
COUNTERS = ("vbo", "ebo", "viewProj_lookups_total")
HISTORICAL_HASH = "b9960ddb035bffaf6d1636f00a8311e91ff8a4b2c757a32d4cf51ab0b178f949"


def archive():
    """Check the historical CSV digest before replaying its cases."""
    require(digest(ARCHIVE) == HISTORICAL_HASH, "Tệp lưu trữ đã thay đổi, cần đối chiếu lại nguồn")
    return evaluate(read_csv(ARCHIVE), historical=True)


def fresh(paths, manifest):
    """Check paired input hashes and configurations before scoring."""
    rows = []
    for mode, path in zip(("diagnostic", "original"), paths, strict=True):
        for row in read_csv(path, ["case", "status"]):
            require(row.get("mode", mode) == mode, f"Sai chế độ {mode}")
            clean = {"mode": mode}
            for key, value in row.items():
                require(key == "mode" or key not in clean, "Trùng cột sau khi đổi tiền tố")
                clean[key] = value
            for var in ("B0", "B1"):
                require(
                    clean.get(var.lower() + "_config") == manifest[var]["config"],
                    f"{mode}/{clean['case']} • sai config {var}",
                )
            require(
                clean.get("shader_sha256") == manifest["shader_sha256"],
                f"{mode}/{clean['case']} • sai shader",
            )
            state = clean.get("b0_state_sha256", "")
            require(
                re.fullmatch("[0-9a-f]{64}", state)
                and state != "0" * 64
                and state == clean.get("b1_state_sha256"),
                f"{mode}/{clean['case']} • khác đầu vào B0 và B1",
            )
            rows.append(clean)
    return evaluate(rows, historical=False)


def evaluate(rows, historical=False):
    """Score replay outputs and counter expectations separately.

    Parameters
    ----------
    rows : list of dict
        Nineteen diagnostic cases followed by three original cases.
    historical : bool, optional
        Use the archived check column rather than the current
        status and geometry counts.

    Returns
    -------
    dict
        Per-case verdicts, issues and diagnostic totals. Matching
        outputs and counters establish regression agreement, not
        physical accuracy or a performance measurement.

    Raises
    ------
    ValueError
        If the case sequence differs from the replay protocol.
    """
    expected = [(m, c) for m, names in (("diagnostic", DIAG), ("original", ORIG)) for c in names]
    require(
        [(r.get("mode"), r.get("case")) for r in rows] == expected,
        "Sai thứ tự, thừa hoặc thiếu ca trong 19 diagnostic và 3 original",
    )
    result, problems = [], []
    for row in rows:
        mode, case = row["mode"], row["case"]
        diagnostic = mode == "diagnostic"
        index = (DIAG if diagnostic else ORIG).index(case) + 1
        errors, calls = [], []

        def check(key, target, group, mandatory=True):
            raw = row.get(key, "")
            if not raw and not mandatory:
                return
            try:
                if number(raw) == target:
                    return
            except ValueError:
                pass
            group.append(f"{key}={raw or 'thiếu'} (cần {target})")

        for key in ("different_vertices", "different_indices", "max_abs_dy_m"):
            check(key, 0, errors)
        check("same_matrix", 1, errors)
        check("grid_different_pixels", 0, errors, diagnostic)
        for key in ("tex_different_pixels", "final_different_pixels"):
            check(key, 0, errors, not diagnostic or case in {"initial", "orbit", "mass_only"})
        if historical:
            if row.get("check") != "PASS":
                errors.append("check khác PASS")
        else:
            if row.get("status") != "MATCH":
                errors.append("status khác MATCH")
            for variant in ("b0", "b1"):
                check(variant + "_vertices", 676, errors)
                check(variant + "_indices", 2500, errors)
        for prefix, counts in [
            ("b0", (1, 1, index)),
            ("b1", (int(case in UPLOAD), int(index == 1), 1)),
        ]:
            for key, n in zip(COUNTERS, counts):
                check(prefix + "_" + key, n, calls)
        problems.extend(f"{mode}/{case} • {s}" for s in errors + calls)
        result.append(
            dict(
                mode=mode,
                case=case,
                output="FAIL" if errors else "PASS",
                counters="FAIL" if calls else "PASS",
                detail=" | ".join(errors + calls),
            )
        )
    # VBO and EBO writes are per case. Uniform lookups accumulate
    # within each mode, so only the last diagnostic count is used.
    totals = []
    if all(r["counters"] == "PASS" for r in result[:len(DIAG)]):
        for prefix in ("b0", "b1"):
            group = rows[:len(DIAG)]
            totals.append(
                dict(
                    variant=prefix.upper(),
                    vbo=sum(int(number(r[prefix + "_vbo"])) for r in group),
                    ebo=sum(int(number(r[prefix + "_ebo"])) for r in group),
                    lookups=int(number(group[-1][prefix + "_viewProj_lookups_total"])),
                )
            )
    return dict(
        historical=historical,
        passed=not problems,
        cases=result,
        totals=totals,
        issues=problems,
    )
