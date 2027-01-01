"""Build and recheck the b1-v1 plan and process files.
Used by python benchmarks/run.py prepare --session benchmarks/results/first
and by analyze.py on read-only sessions. All file identities are SHA-256.
"""
import json
from pathlib import Path, PureWindowsPath
import platform
import re
import shutil
import struct
import subprocess

from common.session import (B1, HERE, PROTOCOL, P, ROOT, SCENES, SOURCES, STAGES, SUITES,
                    digest, git, hash_bytes, identity, inventory, lf, read_csv, read_json,
                    require, timing, write_csv, write_json)
from core.targets import GPU_SCOPE, GPU_STAGES
from b0_b1 import generate
from b0_b1 import replay


# The same command-level query file is emitted by replay and manual profiles.
QUERY_COLUMNS = "frame stage start_ns stop_ns elapsed_ns available read_frame reason".split()
QUERY_DELAY = 8
REPLAY_BRANCHES = ("research/blackhole-b3-adaptive", "research/bottleneck-corrected")


def check_identity(meta):
    sha = meta["checkout_sha"]
    require(meta["snapshot_sha"] == B1["snapshot_sha"] and re.fullmatch("[0-9a-f]{40}", sha)
            and sha != "0"*40, "SOURCE_SHA")
    try:
        require(git("rev-parse", "--verify", sha+"^{commit}").decode().strip() == sha, "CHECKOUT_SHA")
    except subprocess.CalledProcessError as exc:
        raise ValueError("CHECKOUT_SHA "+sha) from exc
    for key in ("machine_id", "windows_build", "cpu", "gpu", "driver", "adapter_id"):
        value = meta["machine"][key]
        require(value and str(value).strip().lower() not in ("", "?", "fixture", "mock", "todo"),
                "MACHINE "+key)


def machine():
    require(platform.system() == "Windows" and platform.machine() == "AMD64", "Windows x64 required")
    script = r"""
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[Text.Encoding]::UTF8
    Add-Type -AssemblyName System.Windows.Forms
    $gpu=Get-CimInstance Win32_VideoController | Sort-Object PNPDeviceID
    $sys=Get-CimInstance Win32_ComputerSystem
    @{
      machine_id=$env:COMPUTERNAME
      windows_build=(Get-CimInstance Win32_OperatingSystem).Version
      cpu=(Get-CimInstance Win32_Processor).Name
      logical_cpus=$sys.NumberOfLogicalProcessors
      ram_bytes=$sys.TotalPhysicalMemory
      gpu=$gpu.Name
      adapter_id=$gpu.PNPDeviceID
      driver=$gpu.DriverVersion
      display=[System.Windows.Forms.Screen]::PrimaryScreen.DeviceName
      refresh_hz=$gpu.CurrentRefreshRate
      ac=[System.Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus.ToString()
      power_plan=(powercfg /getactivescheme)
    } | ConvertTo-Json -Compress
    """
    return json.loads(subprocess.check_output(["powershell", "-NoProfile", "-Command", script]))


def shader_hash(stages):
    """Length-prefix each LF-normalized byte string in fixed STAGES order."""
    packed = bytearray()
    for name in STAGES:
        data = lf(stages[name])
        packed.extend(struct.pack("<I", len(data)))
        packed.extend(data)
    return hash_bytes(packed)


def check_loaded(folder, expected):
    files = {name: (folder/name).read_bytes() for name in STAGES}
    require(set(p.name for p in folder.iterdir()) == set(STAGES), "SHADER_STAGE")
    for name in STAGES:
        require(lf(files[name]) == lf(expected[name]), "SHADER_MISMATCH " + name)
    return dict(shader_loaded_sha256={k: hash_bytes(v) for k, v in files.items()},
                shader_loaded_lf_sha256={k: hash_bytes(lf(v)) for k, v in files.items()},
                shader_sha256=shader_hash(files))


def target_files(build, target):
    folder = build/"bin/Release"/target
    exe = folder/(target+".exe")
    variant = target[:2]
    # A freshly generated source can coexist with a stale executable after a
    # failed incremental build. Both literals are emitted into the startup log.
    generated = read_json(build/"generated/b1"/variant/"source.json")
    image = exe.read_bytes()
    require(generated["build_id"].encode() in image and target.encode() in image
            and (not target.endswith("_profile") or GPU_SCOPE.encode() in image),
            f"Rebuild stale or mislabeled binary {target}")
    shaders = generate.shaders(SOURCES[variant])
    staged = {}
    for name in STAGES[2:]:
        require((folder/name).read_bytes() == shaders[name], f"SHADER_STAGE {target}/{name}")
        staged[name] = digest(folder/name)
    dlls = {p.name: digest(p) for p in folder.glob("*.dll")}
    require({"glfw3.dll", "glew32.dll"} <= dlls.keys(), "Missing runtime DLLs")
    project = build/(target+".vcxproj")
    project_data = project.read_text(encoding="utf-8-sig")
    require("B1_"+target[3:].upper() in project_data and "<Optimization>MaxSpeed" in project_data,
            "Release project flags")
    return dict(target=target, exe=str(exe), exe_sha256=digest(exe), dll_sha256=dlls,
                project_sha256=digest(project), shader_staged_sha256=staged,
                shader_source_sha256={k: hash_bytes(v) for k, v in shaders.items()})


def collector():
    files = [
        HERE / "run.py",
        HERE / "common/session.py",
        HERE / "b0_b1/generate.py",
        HERE / "b0_b1/replay.py",
        HERE / "common/evidence.py",
        HERE / "b0_b1/validation.py",
        HERE / "b0_b1/protocol.json",
        HERE / "targets.cmake",
        *(HERE / "b0_b1").glob("*.hpp"),
        *(HERE / "common").glob("*.hpp"),
        ROOT / "CMakeLists.txt",
        PROTOCOL,
        ROOT / "src/blackhole-evaluation/core/targets.py",
    ]
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in files}


def fingerprint(build, targets):
    branch = git("branch", "--show-current").decode().strip()
    require(branch in REPLAY_BRANCHES, f"Unexpected branch {branch}")
    hashes = generate.verify()
    sources = {}
    for variant in SOURCES:
        code, diff, meta = generate.products(variant, hashes)
        folder = build/"generated/b1"/variant
        require((folder/"measured.cpp").read_bytes() == code.encode()
                and (folder/"changes.diff").read_bytes() == diff.encode()
                and read_json(folder/"source.json") == meta, f"Rebuild {variant}")
        sources[variant] = meta
    cache = (build/"CMakeCache.txt").read_text(encoding="utf-8-sig")
    for flag in ("CMAKE_GENERATOR_PLATFORM:INTERNAL=x64", "CMAKE_GENERATOR:INTERNAL=Visual Studio 18 2026",
                 "BLACK_HOLE_B1_BENCHMARK:BOOL=ON", "/O2", "/DNDEBUG"):
        require(flag in cache, f"Missing {flag}")
    binaries = {target: target_files(build, target) for target in targets}
    require(len({identity(t["dll_sha256"]) for t in binaries.values()}) == 1, "DLL mismatch")
    return dict(repository="quocthaile/black_hole", branch=branch, snapshot_sha=B1["snapshot_sha"],
                checkout_sha=git("rev-parse", "HEAD").decode().strip(), sources=sources,
                collector_sha256=identity(collector()), protocol_sha256=identity([B1, P]),
                machine=machine(), binaries=binaries, cache_sha256=digest(build/"CMakeCache.txt"),
                vcpkg_sha256=digest(build/"vcpkg_installed/vcpkg/status"))


def job(scene, variant, role, pair="", order=0, number=0, instrument="primary", gpu="off"):
    mode = "timing"
    if scene in SUITES:
        mode = "validation"
    elif role == "profile":
        mode = "profile"
    suffix = mode
    if role == "negative":
        suffix = "negative_x"
    if instrument == "frame_only":
        suffix = "frame_only"
    target = variant+"_"+suffix
    rid = f"{pair}-{order}-{target}" if pair else f"{scene}-{target}-{gpu}"
    item = dict(run_id=rid, scene=scene, suite=scene if scene in SUITES else None,
                pair_id=pair, order=order, round=number, direction="AB" if number % 2 else "BA",
                variant=variant, target=target, snapshot_target=timing.TARGETS[variant],
                role=role, mode=mode, instrumentation=instrument, trace=int(mode != "timing"),
                negative_control=role == "negative", gpu_queries=gpu)
    if mode == "profile":
        item["gpu_scope"] = GPU_SCOPE
    return item


def schedule(profile):
    jobs = [job(scene, var, "validation") for scene in SUITES for var in SOURCES]
    jobs.append(job("diagnostic", "B1", "negative"))
    for number in range(1, B1["pairs"]+1):
        variants = ["B0", "B1"] if number % 2 else ["B1", "B0"]
        for scene in SCENES:
            for order, var in enumerate(variants):
                jobs.append(job(scene, var, "main", f"{scene}-{number}", order, number))
    for scene in SCENES:
        for var in SOURCES:
            for i, modes in enumerate([("primary", "frame_only"), ("frame_only", "primary")]):
                for order, mode in enumerate(modes):
                    jobs.append(job(scene, var, "overhead", f"extra-{scene}-{var}-{i}", order, i+1, mode))
            if profile:
                for gpu in ("off", "on"):
                    jobs.append(job(scene, var, "profile", gpu=gpu))
    return jobs


def replacement(pair):
    return [dict(j, run_id=j["run_id"]+"-retry", pair_id=j["pair_id"]+"-retry",
                 replaces_pair_id=j["pair_id"]) for j in pair]


def validate_driver(settings, targets):
    require(settings["global"] == "application" and settings["fps_limit"] is False
            and settings["vrr"] in ("on", "off", "unsupported"), "Driver settings")
    require(isinstance(settings.get("applications"), dict), "Driver applications")
    for target in targets:
        require(settings["applications"].get(target+".exe") == "application", "Driver override "+target)


def driver_evidence(file, targets, dest):
    if not file:
        return None
    settings = read_json(file, strict=True)
    validate_driver(settings, targets)
    proof = file.parent / settings["evidence"]
    require(proof.stat().st_size > 0 and proof.suffix.lower() in (".png", ".jpg", ".pdf", ".zip"),
            "Attach driver screenshots/export")
    shutil.copyfile(proof, dest/("driver"+proof.suffix))
    shutil.copyfile(file, dest/"driver.json")
    return settings


def prepare(session, build, profile, driver):
    jobs = schedule(profile)
    targets = sorted({j["target"] for j in jobs})
    locked = fingerprint(build, targets)
    session.mkdir(parents=True)
    for name in ("build", "raw", "controls", "derived"):
        (session/name).mkdir()
    dest = session/"build"
    settings = driver_evidence(driver, targets, dest)
    replay.create(session/"inputs")
    for variant, folder in SOURCES.items():
        shutil.copytree(build/"generated/b1"/variant, dest/variant)
        shutil.copytree(folder, dest/variant/"snapshot")
    for name in collector():
        output = dest/"collector"/name
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/name, output)
    for target in targets:
        shutil.copyfile(build/(target+".vcxproj"), dest/(target+".vcxproj"))
        # Keep the exact EXE, DLL and staged shader bytes available to the
        # offline verifier even after this checkout is rebuilt with CMake OFF.
        binary = locked["binaries"][target]
        exe = Path(binary["exe"])
        runtime = dest/"runtime"/target
        runtime.mkdir(parents=True)
        for name in (exe.name, *binary["dll_sha256"], *STAGES[2:]):
            shutil.copyfile(exe.parent/name, runtime/name)
    for file in (build/"CMakeCache.txt", build/"vcpkg_installed/vcpkg/status",
                 ROOT/"vcpkg.json", ROOT/"CMakePresets.json", *build.glob("CMakeFiles/*/CMakeCXXCompiler.cmake"),
                 *build.parent.glob("b1-*.log")):
        shutil.copyfile(file, dest/file.name)
    (dest/"checkout.diff").write_bytes(git("diff", "--binary", "HEAD"))
    plan = dict(schema_version=B1["schema_version"], session_id=session.name, build=str(build),
                preset="MSVC-Release", with_profile=profile, driver_override=settings, archived_runtime=True,
                dirty_paths=git("status", "--short").decode().splitlines(), schedule=jobs,
                inputs=inventory(session/"inputs"), build_files=inventory(dest), **locked)
    write_json(session/"plan.json", plan)
    write_json(session/"index.json", dict(plan_sha256=digest(session/"plan.json"), manifests={}))
    return plan


def load_plan(session, live=False):
    plan = read_json(session/"plan.json", strict=True)
    index = read_json(session/"index.json", strict=True)
    require(index["plan_sha256"] == digest(session/"plan.json"), "PLAN_HASH")
    check_identity(plan)
    for item in plan["schedule"]:
        if item["mode"] == "profile":
            require(item.get("gpu_scope") == GPU_SCOPE, "GPU_SCOPE: analyze legacy data at its original checkout")
    require(plan["session_id"] == session.name and plan["schema_version"] == "b1-v1"
            and plan["branch"] in REPLAY_BRANCHES and plan["preset"] == "MSVC-Release"
            and plan["archived_runtime"] is True and set(plan["sources"]) == set(SOURCES)
            and set(plan["binaries"]) == {j["target"] for j in plan["schedule"]}
            and plan["protocol_sha256"] == identity([B1, P])
            and plan["schedule"] == schedule(plan["with_profile"]), "PLAN_MISMATCH")
    require(inventory(session/"inputs") == plan["inputs"], "INPUT_HASH")
    require(inventory(session/"build") == plan["build_files"], "BUILD_HASH")
    # Raw-only analysis can run after CMake has been turned off or on another
    # machine. Rebuild the identities from the archived inputs in that case.
    archive = session/"build"
    snapshots = generate.verify()
    for variant, source in plan["sources"].items():
        require(source["variant"] == variant and source["snapshots"] == snapshots
                and source["build_id"] == identity([variant, snapshots, source["inputs"]]), "SOURCE_ID")
        require(read_json(archive/variant/"source.json") == source, "SOURCE_METADATA")
        require(digest(archive/variant/"measured.cpp") == source["generated_sha256"]
                and digest(archive/variant/"changes.diff") == source["diff_sha256"], "GENERATED_HASH")
        for file in (archive/variant/"snapshot").iterdir():
            key = (SOURCES[variant]/file.name).relative_to(ROOT).as_posix()
            require(digest(file) == source["snapshots"][key], "SNAPSHOT_HASH")
    archived_code = archive/"collector"
    hashes = {p.relative_to(archived_code).as_posix(): digest(p)
              for p in archived_code.rglob("*") if p.is_file()}
    require(identity(hashes) == plan["collector_sha256"], "COLLECTOR_HASH")
    for source in plan["sources"].values():
        require(all(hashes[k] == value for k, value in source["inputs"].items()), "COLLECTOR_INPUT")
    if plan.get("archived_runtime"):
        for target, binary in plan["binaries"].items():
            runtime = archive/"runtime"/target
            image = (runtime/(target+".exe")).read_bytes()
            require(binary["target"] == target and digest(archive/(target+".vcxproj")) == binary["project_sha256"]
                    and plan["sources"][target[:2]]["build_id"].encode() in image and target.encode() in image
                    and (not target.endswith("_profile") or GPU_SCOPE.encode() in image),
                    "TARGET_ID")
            require(binary["shader_staged_sha256"] == {name: digest(SOURCES[target[:2]]/name)
                                                       for name in STAGES[2:]}, "STAGED_SHADER")
            expected = {target+".exe": binary["exe_sha256"], **binary["dll_sha256"],
                        **binary["shader_staged_sha256"]}
            for name, value in expected.items():
                require(digest(runtime/name) == value, f"RUNTIME_HASH {target}/{name}")
    for scene in [*SUITES, *SCENES]:
        decoded = replay.decode((session/f"inputs/{scene}.bin").read_bytes(), scene)
        require(decoded == read_json(session/f"inputs/{scene}.json"), f"INDEX {scene}")
    if live:
        for key, value in fingerprint(Path(plan["build"]), plan["binaries"]).items():
            require(value == plan[key], "Preflight changed: "+key)
        require(git("diff", "--binary", "HEAD") == (archive/"checkout.diff").read_bytes(),
                "CHECKOUT_DIFF_CHANGED")
    return plan


def directory(session, item):
    root = "controls" if item["role"] in ("negative", "overhead") else "raw"
    return session/root/item["run_id"]


def startup_fields(folder):
    fields = {}
    for line in (folder/"startup.txt").read_text(encoding="utf-8").splitlines():
        key, value = line.split("=", 1)
        require(key not in fields, "Duplicate startup field "+key)
        fields[key] = value
    return fields


def startup(folder, item, plan):
    fields = startup_fields(folder)
    variant = item["variant"]
    expected = dict(target=item["target"], scene=item["scene"], run_id=item["run_id"],
                    build_id=plan["sources"][variant]["build_id"], window="800,600",
                    framebuffer="800,600", viewport="0,0,800,600", local_size="16,16,1",
                    double_buffer="1", steady="1", lookup_startup=str(int(variant == "B1")))
    if item["mode"] == "validation":
        expected.update(compute="200,150", groups="13,10,1")
    if item["mode"] == "profile":
        expected.update(gpu=item["gpu_queries"], gpu_scope=item["gpu_scope"])
    else:
        require("gpu_scope" not in fields and not (folder/"queries.csv").exists(), "UNEXPECTED_GPU_PROFILE")
    for stage in STAGES:
        expected["compile."+stage] = "1"
    for program in ("prog", "program", "shaderProgram"):
        expected["link."+program] = "1"
    for key, value in expected.items():
        require(fields[key] == value, f"STARTUP {key} {fields[key]} != {value}")

    baseline = generate.shaders(folder.parents[1]/"build"/variant/"snapshot")
    fields.update(check_loaded(folder/"loaded", baseline))
    fields["gl_status"] = "OK"
    for binding in ("ubo1", "ubo2", "ubo3"):
        required, allocated = map(int, fields[binding].split(","))
        require(required > 0 and allocated > 0, binding)
        if required > allocated:
            fields["gl_status"] = "UBO_UNDERSIZED"
    verified = all(fields[k] == "0" for k in ("swap_requested", "swap_error", "swap_first",
                                             "swap_last", "glfw_error"))
    fields["vsync_status"] = "VERIFIED" if verified and plan["driver_override"] else "VSYNC_UNVERIFIED"
    return fields


def context(fields):
    """Compare actual common GL state, excluding variant-specific startup events."""
    skip = {"build_id", "lookup_startup", "lookup_ns", "target", "run_id", "scene", "compute",
            "groups", "gpu", "gpu_scope", "counter_bits"}
    return {k: v for k, v in fields.items() if k not in skip}


def calibration(folder):
    rows = read_csv(folder/"clock.csv", ["before", "after"])
    require(len(rows) == B1["calibration_samples"], "CALIBRATION_COUNT")
    return timing.clock_floor([int(r["before"]) for r in rows], [int(r["after"]) for r in rows])


def normalized(session, item, folder):
    """Attach replay IDs after process exit. Only validation hashes live memory."""
    scene = item["scene"]
    index = read_json(session/f"inputs/{scene}.json")
    samples = read_csv(folder/"samples.csv")
    require(len(samples) == len(index), "FRAME_COUNT")
    for i, (r, state) in enumerate(zip(samples, index)):
        require(r["frame"] == r["record_id"] == str(i), "FRAME_ORDER")
        r.update(run_id=item["run_id"], variant=item["variant"], scene=scene, mode=item["mode"],
                 trace=str(item["trace"]), state_sha256=state["state_sha256"],
                 status="OK" if r["event_flags"] == "0" else "INTERRUPTED",
                 reason="" if r["event_flags"] == "0" else "WINDOW_EVENT")
        if item["mode"] == "profile":
            r.update(target=item["target"], gpu_scope=item["gpu_scope"])
        if scene in SUITES:
            artifact = f"{scene}/{i}"
            r.update(suite=scene, case_id=state["case_id"], artifact_index=artifact,
                     state_sha256=digest(folder/artifact/"state.bin"))
        else:
            r.update(pair_id=item["pair_id"], role=item["role"], instrumentation=item["instrumentation"],
                     warmup=str(int(i < P["warmup"])))
    return samples


def data_name(item):
    return {"validation": "validation.csv", "timing": "frames.csv", "profile": "profile.csv"}[item["mode"]]


def validate_samples(rows, item, index):
    require(len(rows) == len(index), "FRAME_COUNT")
    for i, (row, state) in enumerate(zip(rows, index)):
        require(row["frame"] == row["record_id"] == str(i), "FRAME_ORDER")
        require(row["state_sha256"] == state["state_sha256"], "STATE_HASH")
        require(row["event_flags"] == "0", "WINDOW_EVENT")
        require(int(row["frame_ns"]) >= 0, "INVALID_TIMESTAMP")
        if item["instrumentation"] == "frame_only":
            require(row["rebuilt"] == row["grid_ns"] == "", "FRAME_ONLY")
            continue
        require(0 <= int(row["grid_ns"]) <= int(row["frame_ns"]), "INVALID_TIMESTAMP")
        expected = item["variant"] == "B0" or i == 0 or state["changed"]
        if item["role"] != "negative":
            require(row["rebuilt"] == str(int(expected)), f"REBUILD_MISMATCH {i}")


def inspect_run(session, plan, item, folder, create=False):
    fields = startup(folder, item, plan)
    rows = normalized(session, item, folder)
    path = folder/data_name(item)
    if create:
        write_json(folder/"startup.json", fields)
        write_csv(path, rows)
    require(read_json(folder/"startup.json") == fields and read_csv(path) == rows, "RAW_MISMATCH")
    index = read_json(session/f"inputs/{item['scene']}.json")
    if create and item["mode"] == "profile":
        # Preserve GPU availability and frame IDs even if focus was lost.
        write_csv(folder/"gpu.csv", gpu_rows(folder, item, index))
    validate_samples(rows, item, index)
    cal = None if item["mode"] == "validation" else calibration(folder)
    return fields, cal, rows


def metadata(session, plan, item):
    variant = item["variant"]
    source = plan["sources"][variant]
    binary = plan["binaries"][item["target"]]
    scene = item["scene"]
    count = len(SUITES[scene]) if scene in SUITES else P["frames"]
    values = {key: plan[key] for key in ("schema_version", "session_id", "snapshot_sha", "checkout_sha",
                                         "branch", "repository", "dirty_paths", "collector_sha256",
                                         "protocol_sha256", "machine", "driver_override")}
    return dict(values, **item, plan_sha256=digest(session/"plan.json"), binary=binary,
                exe_sha256=binary["exe_sha256"], dll_sha256=binary["dll_sha256"],
                cwd=str(PureWindowsPath(binary["exe"]).parent), source_blob=B1["blobs"][variant],
                source_sha256=digest(session/"build"/variant/"snapshot/black_hole.cpp"),
                generated_sha256=source["generated_sha256"], diff_sha256=source["diff_sha256"],
                build_id=source["build_id"], input_sha256=plan["inputs"][scene+".bin"]["sha256"],
                index_sha256=plan["inputs"][scene+".json"]["sha256"], frames_expected=count,
                record_count=count, warmup=0 if scene in SUITES else P["warmup"],
                clock="steady_clock/ns", fov_deg=60, gravity=False)


def verify_manifest(session, plan, item, index):
    folder = directory(session, item)
    path = folder/"manifest.json"
    require(path.is_file(), f"MISSING {path}")
    require(index["manifests"][item["run_id"]] == digest(path), f"MANIFEST_HASH {path}")
    manifest = read_json(path, strict=True)
    for key, expected in metadata(session, plan, item).items():
        require(manifest[key] == expected, f"IDENTITY {key} {path}")
    files = inventory(folder, ["manifest.json"])
    missing = manifest["artifacts"].keys() - files.keys()
    require(not missing, f"MISSING {missing} {folder}")
    require(files == manifest["artifacts"], f"ARTIFACT_HASH {folder}")
    if manifest["status"] == "OK":
        require(manifest["exit_code"] == 0, "PROCESS_EXIT")
    return manifest


def query_interval(row, frame, bits):
    """Only a pair with two results has a read frame. The tail uses frame N."""
    require(row["available"] in ("0", "1"), "GPU_AVAILABLE")
    if row["reason"] in ("GPU_MISSING", "GPU_PENDING", "GPU_UNSUPPORTED",
                         "GPU_ALLOCATION_FAILED", "GPU_OFF"):
        require(row["available"] == "0" and not any(row[k] for k in
                ("start_ns", "stop_ns", "elapsed_ns", "read_frame")), "GPU_MISSING")
        return

    # No partial or non-decimal endpoints: the collector writes unsigned GL
    # values directly. In particular, an absent timestamp must not parse as 0.
    for key in ("start_ns", "stop_ns", "read_frame"):
        require(row[key].isascii() and row[key].isdecimal(), f"GPU_VALUE {frame} {row['stage']} {key}")
    first_read = min(frame + QUERY_DELAY, P["frames"])
    require(first_read <= int(row["read_frame"]) <= P["frames"], "GPU_DELAY")
    start, stop = int(row["start_ns"]), int(row["stop_ns"])
    require(0 <= start < 2**64 and 0 <= stop < 2**64, "GPU_UINT64")
    # Never repair wraparound by adding a guessed counter period.
    invalid = ""
    if max(start, stop) >= 2**bits:
        invalid = "GPU_OVERFLOW"
    elif start > stop:
        invalid = "GPU_REVERSED"
    require(row["reason"] == invalid and row["available"] == ("0" if invalid else "1"),
            "GPU_INVALID")
    expected = "" if invalid else str(stop - start)
    require(row["elapsed_ns"] == expected, "GPU_ELAPSED")


def query_intervals(folder, fields, *, requested=True, frames=None):
    """Validate raw rows in issue order, not GPU completion order."""
    require(fields.get("gpu_scope") == GPU_SCOPE, "GPU_SCOPE")
    bits = int(fields["counter_bits"])
    require(0 <= bits <= 64, "GPU_COUNTER_BITS")
    queries = read_csv(folder/"queries.csv", QUERY_COLUMNS)
    require(list(queries[0]) == QUERY_COLUMNS, "GPU_COLUMNS")
    frame_count = P["frames"] if frames is None else frames
    require(len(queries) == frame_count * len(GPU_STAGES), "GPU_COUNT")

    # Disabled, unsupported and allocation failure describe the entire run.
    reasons = {row["reason"] for row in queries}
    if not requested:
        require(bits == 0 and reasons == {"GPU_OFF"}, "GPU_OFF")
    elif bits == 0:
        require(reasons == {"GPU_UNSUPPORTED"}, "GPU_UNSUPPORTED")
    elif "GPU_ALLOCATION_FAILED" in reasons:
        require(reasons == {"GPU_ALLOCATION_FAILED"}, "GPU_ALLOCATION_FAILED")
    else:
        require(not reasons.intersection({"GPU_OFF", "GPU_UNSUPPORTED"}), "GPU_STATUS")

    for i, row in enumerate(queries):
        frame, stage = divmod(i, len(GPU_STAGES))
        require(row["frame"] == str(frame) and row["stage"] == GPU_STAGES[stage], "GPU_ORDER")
        query_interval(row, frame, bits)
    return queries


def gpu_rows(folder, item, index):
    fields = startup_fields(folder)
    require(item["mode"] == "profile" and item["gpu_scope"] == GPU_SCOPE
            and fields["gpu"] == item["gpu_queries"] and fields["target"] == item["target"], "GPU_PROFILE")
    queries = query_intervals(folder, fields, requested=item["gpu_queries"] == "on")
    for row in queries:
        frame = int(row["frame"])
        row.update(run_id=item["run_id"], scene=item["scene"], mode="profile", trace="1",
                   target=item["target"], gpu_scope=fields["gpu_scope"],
                   variant=item["variant"], record_id=str(frame), state_sha256=index[frame]["state_sha256"],
                   status="OK" if row["available"] == "1" else "MISSING")
    return queries
