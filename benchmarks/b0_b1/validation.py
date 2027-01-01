"""Compare readbacks and test the detector before timing.
Input: b1-v1 validation folders. Output: case rows and independent controls.
Example: python benchmarks/run.py validate --session benchmarks/results/first
"""
import math
from pathlib import PureWindowsPath
import shutil
import struct

from common.session import (EVALUATION, SUITES, digest, grid, inventory, read_csv, read_json, require,
                    write_csv, write_json)
from common import evidence
from b0_b1 import replay

# File name, logical element count, bytes per element. Pixel rows stay bottom-up.
FILES = {"vertices.bin": (676, 12), "indices.bin": (2500, 4), "sent.bin": (16, 4),
         "uniform.bin": (16, 4), "grid.rgba": (800*600, 4),
         "compute.rgba": (200*150, 4), "final.rgba": (800*600, 4)}


def topology():
    indices = []
    for z in range(25):
        for x in range(25):
            i = z*26+x
            indices.extend((i, i+1, i, i+26))
    return struct.pack("<2500I", *indices)


def differences(a, b, size):
    """Compare every bit, including signed zero and the alpha channel."""
    if a == b:
        return dict(count=0, first=None)
    first = None
    count = 0
    for offset in range(0, len(a), size):
        left = a[offset:offset+size]
        right = b[offset:offset+size]
        if left != right:
            count += 1
            if first is None:
                first = dict(index=offset//size, b0=left.hex(), b1=right.hex())
    return dict(count=count, first=first)


def ordered(folder, suite):
    rows = read_csv(folder/"validation.csv")
    require(len(rows) == len(SUITES[suite]), f"MISSING {folder}")
    for i, name in enumerate(SUITES[suite]):
        row = rows[i]
        require(row["frame"] == row["record_id"] == str(i) and row["case_id"] == name
                and row["suite"] == suite and row["artifact_index"] == f"{suite}/{i}", "FRAME_ORDER")
    return rows


def read_case(folder, suite, i, name, row, record):
    path = folder/suite/str(i)
    state = path/"state.bin"
    require(state.is_file() and state.read_bytes() == record and digest(state) == row["state_sha256"],
            f"STATE_MISMATCH {state}")
    result = {}
    for file, (count, size) in FILES.items():
        if file == "grid.rgba" and suite == "original":
            continue
        if file in ("compute.rgba", "final.rgba") and suite == "diagnostic":
            if name not in ("initial", "orbit", "mass_only"):
                continue
        source = path/file
        require(source.is_file() and source.stat().st_size == count*size, f"MISSING {source}")
        data = source.read_bytes()
        if file.endswith(".bin") and file != "indices.bin":
            require(all(math.isfinite(x) for x, in struct.iter_unpack("<f", data)), f"NONFINITE {source}")
        result[file] = data
    return result


def counter_errors(row, info, variant, i, changed):
    b1 = variant == "B1"
    rebuild = int(not b1 or i == 0 or changed)
    ebo = int(not b1 or i == 0)
    expected = dict(rebuild=rebuild, rebuilt=rebuild, init_calls=int(b1 and i == 0),
                    changed_calls=int(b1 and i > 0), early_return=1-rebuild,
                    vbo_calls=rebuild, ebo_calls=ebo, vbo_bytes=rebuild*676*int(info["stride"]),
                    ebo_bytes=ebo*2500*4, lookup_delta=int(not b1),
                    lookup_cumulative=1 if b1 else i+1, uniform_updates=1)
    errors = []
    if int(info["lookup_startup"]) != int(b1):
        errors.append(variant+" lookup_startup")
    for field, value in expected.items():
        if int(row[field]) != value:
            errors.append(f"{variant} {field}={row[field]} expected {value}")
    return errors


def compare(suite, folders, configs, shader):
    rows = [ordered(folder, suite) for folder in folders]
    startups = [read_json(folder/"startup.json") for folder in folders]
    previous = [{}, {}]
    output, details = [], []
    for i, (name, record) in enumerate(replay.records(suite)):
        errors, counters, data = [], [], []
        result = dict(mode=suite, case=name, shader_sha256=shader)
        for side, variant in enumerate(("B0", "B1")):
            row = rows[side][i]
            require(row["variant"] == variant and row["scene"] == suite, "VARIANT")
            actual = read_case(folders[side], suite, i, name, row, record)
            vertices = actual["vertices.bin"]
            if actual["indices.bin"] != topology():
                errors.append(variant+" TOPOLOGY")
            if actual["sent.bin"] != actual["uniform.bin"]:
                errors.append(variant+" UNIFORM")
            if name in ("empty", "empty_static") and any(y != 0 for x, y, z in struct.iter_unpack("<3f", vertices)):
                errors.append(variant+" EMPTY_HEIGHT")
            if suite == "diagnostic":
                repeat = {"repeat_x": "x_only", "restore": "initial", "restored_static": "initial"}
                if name in repeat:
                    ref = previous[side][repeat[name]]
                    for key in ("vertices.bin", "indices.bin", "sent.bin", "uniform.bin", "grid.rgba"):
                        if actual[key] != ref[key]:
                            errors.append(f"{variant} {name} {key}")
                if name == "x_only" and side == 0:
                    require(vertices != previous[side]["velocity_only"]["vertices.bin"], "B0_X_UNCHANGED")
            previous[side][name] = actual
            data.append(actual)
            counters.extend(counter_errors(row, startups[side], variant, i, name in grid.UPLOAD))
            prefix = variant.lower()+"_"
            result[prefix+"vertices"] = len(vertices)//12
            result[prefix+"indices"] = len(actual["indices.bin"])//4
            result[prefix+"vbo"] = int(row["vbo_calls"])
            result[prefix+"ebo"] = int(row["ebo_calls"])
            result[prefix+"viewProj_lookups_total"] = int(row["lookup_cumulative"])
            result[prefix+"config"] = configs[variant]
            result[prefix+"state_sha256"] = row["state_sha256"]

        diffs = {}
        for file in data[0]:
            diffs[file] = differences(data[0][file], data[1][file], FILES[file][1])
            if diffs[file]["count"]:
                errors.append(file)
        for file, column in [("vertices.bin", "different_vertices"), ("indices.bin", "different_indices"),
                             ("grid.rgba", "grid_different_pixels"), ("compute.rgba", "tex_different_pixels"),
                             ("final.rgba", "final_different_pixels")]:
            result[column] = diffs[file]["count"] if file in diffs else ""
        heights = [[y for x, y, z in struct.iter_unpack("<3f", d["vertices.bin"])] for d in data]
        result["max_abs_dy_m"] = max(abs(a-b) for a, b in zip(*heights))
        result["same_matrix"] = int(data[0]["sent.bin"] == data[1]["sent.bin"] ==
                                    data[0]["uniform.bin"] == data[1]["uniform.bin"])
        result["status"] = "FAIL" if errors or counters else "MATCH"
        output.append(result)
        details.append(dict(frame=i, suite=suite, case_id=name, diffs=diffs, errors=errors, counters=counters,
                            artifacts=[str(PureWindowsPath(f.relative_to(f.parents[1]))/suite/str(i))
                                       for f in folders]))
    return output, details


def write_template(folder, name, rows):
    """Require exact template columns, including optional blank ones."""
    template = EVALUATION/"examples"/(name+".template.csv")
    fields = template.read_text(encoding="utf-8-sig").splitlines()[0].split(",")
    require(len(set(fields)) == len(fields) and all(set(row) == set(fields) for row in rows),
            "SCHEMA "+name)
    path = folder/(name+".csv")
    write_csv(path, [{key: row[key] for key in fields} for row in rows])
    require(list(read_csv(path)[0]) == fields, "HEADER "+name)
    return path


def damaged_copy(source, dest, suite, create):
    if create:
        shutil.copytree(source, dest)
        if suite == "original":
            (dest/"original/1/final.rgba").unlink()
        else:
            rows = read_csv(dest/"validation.csv")
            rows[8], rows[9] = rows[9], rows[8]
            write_csv(dest/"validation.csv", rows)
    require(inventory(dest, ["manifest.json"]) != read_json(dest/"manifest.json")["artifacts"],
            "Expected damaged manifest")


def verify_controls(session, folders, configs, shader, create):
    controls = session/"controls"
    a, b = folders["diagnostic"]
    negative = controls/evidence.job("diagnostic", "B1", "negative")["run_id"]
    rows, details = compare("diagnostic", [a, negative], configs, shader)
    expected = dict(negative_control=True, rows=rows, details=details)
    if create:
        write_json(controls/"negative.json", expected)
    require(read_json(controls/"negative.json") == expected, "NEGATIVE_CONTROL_CHANGED")
    require(rows[8]["different_vertices"] > 0 and rows[9]["different_vertices"] > 0, "NEGATIVE_X_MISSED")
    require(rows[8]["b1_vbo"] == rows[9]["b1_vbo"] == 0 and rows[10]["b1_vbo"] == 1
            and rows[10]["different_vertices"] == 0, "NEGATIVE_X_RECOVERY")
    for frame in (8, 9):
        require((negative/f"diagnostic/{frame}/vertices.bin").read_bytes() ==
                (negative/"diagnostic/7/vertices.bin").read_bytes(), "Expected stale VBO")
    require(all(row["status"] == "MATCH" for i, row in enumerate(rows) if i not in (8, 9)),
            "Unexpected negative-control difference outside x_only and repeat_x")
    results = {"negative_x": [rows[8]["different_vertices"], rows[9]["different_vertices"]]}
    for suite, code in [("original", "MISSING"), ("diagnostic", "FRAME_ORDER")]:
        a, b = folders[suite]
        dest = controls/code
        damaged_copy(b, dest, suite, create)
        try:
            compare(suite, [a, dest], configs, shader)
        except ValueError as error:
            require(str(error).startswith(code), f"Expected {code}, got {error}")
            results[code] = dict(negative_control=True, observed=code)
        else:
            raise ValueError(f"Detector missed {code}")
    if create:
        write_json(controls/"detector.json", results)
    require(read_json(controls/"detector.json") == results, "DETECTOR_CHANGED")
    return results


def evaluate(session, plan, index, create=False):
    """Recompute all evidence from the archived files, without launching GL."""
    folders = {name: [] for name in SUITES}
    fingerprints = {}
    shared = None
    for item in plan["schedule"]:
        if item["mode"] != "validation":
            continue
        folder = evidence.directory(session, item)
        manifest = evidence.verify_manifest(session, plan, item, index)
        require(manifest["status"] == "OK", str(manifest["reasons"]))
        fields, _, _ = evidence.inspect_run(session, plan, item, folder)
        require(fields == manifest["startup"], "STARTUP_MISMATCH")
        if shared is None:
            shared = evidence.context(fields)
        require(shared == evidence.context(fields), "GL_CONFIG_MISMATCH")
        fingerprints[item["run_id"]] = digest(folder/"manifest.json")
        if item["role"] == "validation":
            folders[item["scene"]].append(folder)

    shader = shared["shader_sha256"]
    configs = {v: v+"-"+plan["sources"][v]["build_id"] for v in ("B0", "B1")}
    results, details, paths = {}, [], []
    for suite in SUITES:
        rows, diagnostics = compare(suite, folders[suite], configs, shader)
        results[suite] = rows
        details.extend(diagnostics)
        if create:
            paths.append(write_template(session, suite, rows))
    controls = verify_controls(session, folders, configs, shader, create)
    if create:
        write_json(session/"cases.json", details)
        metadata = dict(shader_sha256=shader, B0=dict(config=configs["B0"]), B1=dict(config=configs["B1"]))
        verdict = grid.fresh(paths, metadata)
        write_json(session/"grid.json", verdict)
        require(verdict["passed"], str(verdict["issues"]))
    require(all(row["status"] == "MATCH" for rows in results.values() for row in rows), "OUTPUT_MISMATCH")
    gate = dict(plan_sha256=index["plan_sha256"], manifests=fingerprints, controls=controls,
                control_hashes={k: inventory(session/"controls"/k) for k in ("MISSING", "FRAME_ORDER")},
                configs=configs, context=shared, equivalent=True,
                timing_allowed=shared["vsync_status"] == "VERIFIED",
                frame_valid=shared["gl_status"] == "OK" and shared["vsync_status"] == "VERIFIED")
    gate["validation_id"] = evidence.identity(gate)
    return gate, results, details
