"""Generate only B0_initial in a private build directory, including source.json and changes.diff.
Example: python benchmarks/b1/initial_generate.py build/generated/b1/initial
Inputs: verified B0 snapshot and the initial.json/rays.json specifications.
"""
import argparse
import difflib
from pathlib import Path

from common import HERE, ROOT, SOURCES, digest, hash_bytes, identity, read_json, require, write_json
from core.files import RAYS
from core.initial_protocol import SPEC, SPEC_FILE, HEADER
import generate


def once(source, anchor, replacement):
    require(source.count(anchor) == 1, "Missing/duplicate anchor: "+anchor)
    return source.replace(anchor, replacement)


def shader(source, rays):
    def array(key):
        return ", ".join("vec3("+", ".join(str(float(v)) for v in ray[key])+")" for ray in rays)

    # Each invocation owns five vec4s: 16 FP32 fields plus a nonzero write marker.
    expressions = dict(x="pos.x", y="pos.y", z="pos.z", dx="dir.x", dy="dir.y", dz="dir.z",
                       dt_dL="capturedTime", SagA_rs="SagA_rs")
    values = [expressions.get(k, "ray."+k) for k in SPEC["fp32"]]
    require(len(values) == 16, "SSBO layout")
    stores = "\n".join(f"    samples[base+{i//4}] = vec4({', '.join(values[i:i+4])});"
                       for i in range(0, 16, 4))
    declarations = f"""
layout(std430, binding = 0) writeonly buffer Initial {{ vec4 samples[]; }};
uniform int directed;
float capturedTime;
const vec3 origins[] = vec3[]({array('origin')});
const vec3 directions[] = vec3[]({array('direction')});
void recordInitial(int id, vec3 pos, vec3 dir, Ray ray) {{
    int base = id * 5;
{stores}
    samples[base+4] = vec4(float(id+1), 0.0, 0.0, 0.0);
}}
"""
    anchor = "Ray initRay(vec3 pos, vec3 dir) {"
    source = once(source, anchor, declarations+anchor)
    anchor = "ray.E = f * dt_dL;"
    source = once(source, anchor, anchor+"\n    capturedTime = dt_dL;")
    anchor = "Ray ray = initRay(cam.camPos, dir);"
    source = once(source, anchor, """if (directed != 0) {
        if (pix.y != 0 || pix.x >= origins.length()) return;
        vec3 origin = origins[pix.x] * SagA_rs;
        vec3 direction = directions[pix.x];
        Ray probe = initRay(origin, direction);
        recordInitial(pix.x, origin, direction, probe);
        return;
    }
    """+anchor+"""
    recordInitial(pix.y * WIDTH + pix.x, cam.camPos, dir, ray);""")
    require(source.index("recordInitial(pix.y") < source.index("rk4Step(ray, D_LAMBDA);"),
            "Initial capture must precede Euler")
    return source


def products():
    snapshots = generate.verify()
    folder = SOURCES["B0"]
    rays = read_json(RAYS)
    require([r["case"] for r in rays] == ["radial", "circle", "inclined"], "Directed cases")
    inputs = {p.relative_to(ROOT).as_posix(): digest(p) for p in
              [Path(__file__), HERE/"initial/capture.hpp", HERE/"targets.cmake", SPEC_FILE, RAYS,
               SPEC_FILE.parents[1]/"core/initial_protocol.py"]}
    build_id = identity([snapshots, inputs])
    original = (folder/"black_hole.cpp").read_text(encoding="utf-8")
    source = once(original, "struct Engine {", "std::string loadedCompute;\nstruct Engine {")
    call = "glShaderSource(cs, 1, &src, nullptr);"
    source = once(source, call, "loadedCompute = src;\n        "+call)
    require(source.count("int main() {") == 1, "Missing/duplicate main")
    source = source.partition("int main() {")[0] + f"""
constexpr char buildId[] = "{build_id}";
constexpr char schema[] = "{SPEC['version']}";
constexpr char header[] = "{','.join(HEADER)}";
constexpr int widthPx = {SPEC['compute'][0]}, heightPx = {SPEC['compute'][1]};
constexpr const char* cases[] = {{{', '.join('"'+r['case']+'"' for r in rays)}}};
#include "initial/capture.hpp"
"""
    glsl = (folder/"geodesic.comp").read_text(encoding="utf-8")
    measured = shader(glsl, rays)
    diff = ""
    for old, new, name, target in [(original, source, "black_hole.cpp", "initial.cpp"),
                                   (glsl, measured, "geodesic.comp", "initial.comp")]:
        diff += "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), name, target))
    files = {"initial.cpp": source.encode(), "geodesic.comp": measured.encode(), "changes.diff": diff.encode()}
    return files, dict(build_id=build_id, snapshots=snapshots, inputs=inputs,
                       generated={k: hash_bytes(v) for k, v in files.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    files, meta = products()
    out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out/name).write_bytes(content)
    write_json(out/"source.json", meta)
