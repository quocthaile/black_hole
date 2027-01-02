"""Verify Git snapshots and instrument one translation unit in the build tree.
python benchmarks/b0_b1/generate.py B0 build/generated/b1/B0
Writes measured.cpp, changes.diff and source.json. --check only verifies sources.
"""
import argparse
import difflib
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.session import (B1, P, HERE, ROOT, PROTOCOL, SOURCES, STAGES, digest, git, hash_bytes,
                    historical_match, identity, lf, require, write_json)


def verify():
    hashes = {}
    for variant, folder in SOURCES.items():
        path = folder.relative_to(ROOT).as_posix()
        sha = B1["snapshot_sha"]
        tree = git("ls-tree", "-r", sha, "--", path).decode().splitlines()
        expected = {}
        for line in tree:
            mode, kind, blob, name = line.split()
            require(mode == "100644" and kind == "blob", f"Unexpected mode {line}")
            expected[Path(name).name] = blob
        require(len(expected) == (7 if variant == "B0" else 4)
                and expected["black_hole.cpp"] == B1["blobs"][variant], "Snapshot identity")
        require(folder.resolve() == folder and {p.name for p in folder.iterdir()} == set(expected),
                f"Missing, extra or linked snapshot files in {path}")
        for name, blob in expected.items():
            file = folder / name
            require(file.is_file() and not file.is_symlink(), f"Invalid snapshot file {file}")
            data = file.read_bytes()
            historical_match(lf(data) == lf(git("cat-file", "blob", blob)),
                             f"Modified historical snapshot {file}; actual SHA256={hash_bytes(data)}")
            hashes[f"{path}/{name}"] = hash_bytes(data)
    return hashes


def shaders(folder, stage_folder=None):
    """The quad sources are C++ raw strings. Preserve leading LF and all spaces."""
    source = lf((folder / "black_hole.cpp").read_bytes())
    result = {}
    for stage, name in zip(STAGES[:2], (b"vertex", b"fragment")):
        found = re.findall(name + rb'ShaderSource = R"\((.*?)\)";', source, re.S)
        require(len(found) == 1, f"Missing/duplicate {stage}")
        result[stage] = found[0]
    for stage in STAGES[2:]:
        result[stage] = ((stage_folder or folder) / stage).read_bytes()
    return result


def guard(flag, text):
    return f"\n#ifdef B1_{flag}\n{text}\n#endif\n"


def prof(name, statement):
    """Use separate start variables because CPU intervals can be nested."""
    before = guard("PROFILE", f"auto start_{name} = b1bench::Timer::now();")
    after = guard("PROFILE", f"b1bench::current->{name} = b1bench::elapsed(start_{name});")
    return before + statement + after


def transform(source, variant):
    """Locate each edit in the original text. Reversing offsets checks overlaps
    and prevents later edits from accidentally matching an inserted hook.
    """
    edits = []

    def change(scope, pattern, replacement):
        start = source.index(scope)
        require(source.count(scope) == 1, f"Duplicate scope {scope}")
        # The next function boundary is identified by a closing brace at its own level.
        end = len(source)
        if scope.startswith("    "):
            end = source.index("\n    }", start)
        matches = list(re.finditer(pattern, source[start:end]))
        require(len(matches) == 1, f"{scope} expected one match for {pattern}: {len(matches)}")
        match = matches[0]
        old = match.group()
        new = replacement(old) if callable(replacement) else replacement
        edits.append((start + match.start(), start + match.end(), old, new))

    def literal(scope, text, replacement):
        change(scope, re.escape(text), replacement)

    literal("struct Engine", "struct Engine", '#include "startup.hpp"\nstruct Engine')
    literal("Engine engine;", "Engine engine;", '#include "capture.hpp"\nEngine engine;')
    # The grid loader is called twice, once per stage. Capture the actual pointer.
    for obj, ptr, stage in [("vertexShader", "vertexShaderSource", '"quad.vert"'),
                            ("fragmentShader", "fragmentShaderSource", '"quad.frag"'),
                            ("shader", "src", "path"), ("cs", "src", '"geodesic.comp"')]:
        call = f"glShaderSource({obj}, 1, &{ptr}, nullptr);"
        literal("struct Engine", call, f"b1bench::sources[{stage}] = {ptr};\n        " + call)
        call = f"glCompileShader({obj});"
        literal("struct Engine", call, call + f"\n        b1bench::compiled({obj}, {stage});")
    for program in ("shaderProgram", "program", "prog"):
        call = f"glLinkProgram({program});"
        literal("struct Engine", call, call + f'\n        b1bench::linked({program}, "{program}");')

    generate = "    void generateGrid("
    draw = "    void drawGrid("
    if variant == "B1":
        lookup = 'gridViewProjLocation = glGetUniformLocation(gridShaderProgram, "viewProj");'
        literal("    Engine()", lookup, guard("PROFILE", "auto start = b1bench::Timer::now();")
                + lookup + guard("PROFILE", "b1bench::startupNs = b1bench::elapsed(start);")
                + "\n        ++b1bench::startupLookups;")
        test = "obj.posRadius.x != previous.posRadius.x ||"
        literal("    bool gridChanged(", test, "\n#ifndef B1_NEGATIVE_X\n" + test + "\n#endif\n")
        decision = """if (gridVAO == 0)
            initGrid();
        else if (!gridChanged(objects))
            return;"""
        # Only diagnostic/profile need a local boolean. Timing retains the original branch.
        traced = """if (gridVAO == 0) {
            ++b1bench::current->init_calls;
            """ + prof("init_grid_ns", "initGrid();") + """
        } else {
            ++b1bench::current->changed_calls;
            """ + prof("changed_ns", "bool changed = gridChanged(objects);") + """
            if (!changed) {
                ++b1bench::current->early_return;
                return;
            }
        }
        ++b1bench::current->rebuild;"""
        literal(generate, decision, "\n#if defined(B1_VALIDATION) || defined(B1_PROFILE)\n"
                + traced + "\n#else\n" + decision + "\n#endif\n")
        location = "gridViewProjLocation"
    else:
        literal(generate, "const int gridSize = 25;", guard("TRACE", "++b1bench::current->rebuild;")
                + "        const int gridSize = 25;")
        location = "measuredLocation"

    def uniform(call):
        original = call
        prefix = ""
        if variant == "B0":
            nested = 'glGetUniformLocation(gridShaderProgram, "viewProj")'
            prefix = prof("lookup_ns", "GLint measuredLocation = " + nested + ";")
            prefix += "\n        ++b1bench::current->lookup_delta;\n"
            call = call.replace(nested, location)
        return ("\n#ifdef B1_TRACE\n" + prefix + "        " + call +
                "\n        ++b1bench::current->uniform_updates;" +
                guard("VALIDATION", f"b1bench::sentMatrix({location}, viewProj);")
                + "#else\n        " + original + "\n#endif\n")

    change(draw, r"glUniformMatrix4fv\([^;]+;", uniform)
    for kind, target, scope in [("vbo", "ARRAY", generate),
                                ("ebo", "ELEMENT_ARRAY", "    void initGrid(" if variant == "B1" else generate)]:
        def upload(call):
            # Evaluate the byte expression once and forward the same value to GL.
            size = call.split(",")[1].strip()
            variable = kind + "Size"
            traced = f"GLsizeiptr {variable} = {size};"
            traced += prof(kind+"_ns", call.replace(size, variable))
            traced += f"++b1bench::current->{kind}_calls;\n        b1bench::current->{kind}_bytes += {variable};"
            code = "\n#ifdef B1_TRACE\n" + traced + "\n#else\n        " + call + "\n#endif\n"
            if kind == "vbo":
                code += guard("TIMING", "b1bench::current->rebuilt = true;")
            return code
        change(scope, rf"glBufferData\(GL_{target}_BUFFER,[^;]+;", upload)

    # The same stage hooks as B2: no setup or memory barrier inside an interval.
    for scope, cmd, stage in [(draw, "glDrawElements", "grid"),
                              ("    void dispatchCompute(", "glDispatchCompute", "compute"),
                              ("    void drawFullScreenQuad(", "glDrawArrays", "quad")]:
        def query(call):
            check = ""
            if stage == "compute":
                check = guard("VALIDATION", "b1bench::dispatch(cw, ch, groupsX, groupsY);")
            args = f"b1bench::current, b1bench::GpuStage::{stage}"
            return (check + guard("PROFILE", f"b1bench::gpuBegin({args});") + call
                    + guard("PROFILE", f"b1bench::gpuEnd({args});"))
        change(scope, cmd + r"\([^;]+;", query)

    main = "int main()"
    literal(main, main, "int main(int argc, char** argv) try")
    literal(main, "setupCameraCallbacks(engine.window);", "b1bench::begin(argc, argv, engine);")
    literal(main, "while (!glfwWindowShouldClose(engine.window))",
            "for (unsigned frame = 0; frame < b1bench::states.size(); ++frame)")
    literal(main, "glClearColor(", "b1bench::apply(frame);\n        auto frameStart = b1bench::Timer::now();\n        glClearColor(")
    change(main, r"// Gravity\n[\s\S]+?(?=        // ---------- GRID)", lambda x: prof("objects_ns", x))
    call = "engine.generateGrid(objects);"
    literal(main, call, guard("VALIDATION", "b1bench::captureState(frame);")
            + "\n#ifndef B1_FRAME_ONLY\n        auto gridStart = b1bench::Timer::now();\n#endif\n        "
            + call + "\n#ifndef B1_FRAME_ONLY\n        auto gridStop = b1bench::Timer::now();\n#endif\n"
            + guard("VALIDATION", "b1bench::captureBuffers(engine);"))
    change(main, r"(?:glm::)?mat4 view = [\s\S]+?viewProj = proj \* view;", lambda x: prof("matrix_ns", x))
    for name, call in [("draw_grid_ns", "engine.drawGrid(viewProj);"),
                       ("dispatch_cpu_ns", "engine.dispatchCompute(camera);"),
                       ("quad_cpu_ns", "engine.drawFullScreenQuad();"),
                       ("swap_ns", "glfwSwapBuffers(engine.window);"),
                       ("poll_ns", "glfwPollEvents();")]:
        code = prof(name, call)
        if name == "draw_grid_ns":
            code += guard("VALIDATION", "b1bench::captureGrid(engine);\n        if (b1bench::fullFrame(frame)) {")
        if name == "quad_cpu_ns":
            code += guard("VALIDATION", "b1bench::captureOriginal(engine);\n        }")
        if name == "poll_ns":
            code += """        auto frameStop = b1bench::Timer::now();
        b1bench::current->frame_ns = b1bench::ns(frameStop - frameStart);
#ifndef B1_FRAME_ONLY
        b1bench::current->grid_ns = b1bench::ns(gridStop - gridStart);
#endif
        b1bench::afterFrame(frame, engine);"""
        literal(main, call, code)
    literal(main, "glfwDestroyWindow(engine.window);", "b1bench::flush(engine);\n    glfwDestroyWindow(engine.window);")
    change(main, r"return 0;\s*}\s*\Z", lambda x: x + """
catch (const std::exception& error) {
    std::cerr << error.what() << std::endl;
    return 2;
}
""")
    result = source
    boundary = len(source)
    for start, end, old, new in sorted(edits, reverse=True):
        require(end <= boundary, "Overlapping edits")
        result = result[:start] + new + result[end:]
        boundary = start
    restored = result
    for start, end, old, new in sorted(edits):
        require(restored[start:start+len(new)] == new, "Unexpected generated bytes")
        restored = restored[:start] + old + restored[start+len(new):]
    require(restored == source, "Irreversible patch")
    return result


def products(variant, hashes):
    source = lf((SOURCES[variant] / "black_hole.cpp").read_bytes()).decode()
    files = [
        *(HERE / "b0_b1").glob("*.hpp"),
        *(HERE / "common").glob("*.hpp"),
        HERE / "b0_b1/generate.py",
        HERE / "common/session.py",
        HERE / "targets.cmake",
        HERE / "b0_b1/protocol.json",
        PROTOCOL,
    ]
    inputs = {str(p.relative_to(ROOT).as_posix()): digest(p) for p in files}
    build_id = identity([variant, hashes, inputs])
    prefix = (f'#define B1_BUILD_ID "{build_id}"\n'
              f'#define B1_FRAMES {P["frames"]}\n'
              f'#define B1_CALIBRATION {B1["calibration_samples"]}\n')
    body = transform(source, variant)
    code = prefix + body
    require(code.removeprefix(prefix) == body, "Generated header")
    diff = "".join(difflib.unified_diff(source.splitlines(True), code.splitlines(True),
                                        "black_hole.cpp", "measured.cpp"))
    meta = dict(variant=variant, inputs=inputs, snapshots=hashes, build_id=build_id,
                generated_sha256=hash_bytes(code.encode()), diff_sha256=hash_bytes(diff.encode()))
    return code, diff, meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("variant", choices=SOURCES, nargs="?")
    parser.add_argument("out", type=Path, nargs="?")
    args = parser.parse_args()
    hashes = verify()
    if not args.check:
        if not args.variant or not args.out:
            parser.error("Expected variant and output directory")
        code, diff, meta = products(args.variant, hashes)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out/"measured.cpp").write_bytes(code.encode())
        (args.out/"changes.diff").write_bytes(diff.encode())
        write_json(args.out/"source.json", meta)
