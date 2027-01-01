"""Generate B0_initial or B0_euler in a private build directory, including source.json and changes.diff.
Example: python benchmarks/b0/generate.py build/generated/b1/initial
Inputs: verified B0 snapshot, rays.json and the corresponding probe specification.
"""
import argparse
import difflib
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.session import HERE, ROOT, SOURCES, digest, hash_bytes, identity, read_json, require, write_json
from core.files import RAYS, PROTOCOL
from core import initial_protocol
from core.initial_protocol import SPEC, SPEC_FILE
from b0_b1 import generate


def once(source, anchor, replacement):
    require(source.count(anchor) == 1, "Missing/duplicate anchor: "+anchor)
    return source.replace(anchor, replacement)


def ray_arrays(rays):
    def array(key):
        return ", ".join("vec3("+", ".join(str(float(v)) for v in ray[key])+")" for ray in rays)
    return f"""const vec3 origins[] = vec3[]({array('origin')});
const vec3 directions[] = vec3[]({array('direction')});"""


def stores(spec):
    expressions = dict(dx="dir.x", dy="dir.y", dz="dir.z", h="D_LAMBDA",
                       dt_dL="capturedTime", SagA_rs="SagA_rs")
    if spec is SPEC:
        expressions.update(x="pos.x", y="pos.y", z="pos.z")
    values = [expressions.get(k, "ray."+k) for k in spec["fp32"]]
    require(len(values) == 16, "SSBO layout")
    return "\n".join(f"    samples[base+{i//4}] = vec4({', '.join(values[i:i+4])});"
                     for i in range(0, 16, 4))


def shader(source, rays):
    declarations = f"""
layout(std430, binding = 0) writeonly buffer Initial {{ vec4 samples[]; }};
uniform int directed;
float capturedTime;
{ray_arrays(rays)}
void recordInitial(int id, vec3 pos, vec3 dir, Ray ray) {{
    int base = id * 5;
{stores(SPEC)}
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


def euler_shader(source, rays, spec):
    require(source.count("void main() {") == 1 and source.count("rk4Step(ray, D_LAMBDA);") == 1
            and source.count("geodesicRHS(ray, k1a, k1b);") == 1, "Euler anchors")
    # Preserve initRay, geodesicRHS and rk4Step byte-for-byte. No scene intersections.
    return source.partition("void main() {")[0] + f"""
layout(std430, binding = 0) writeonly buffer Euler {{ vec4 samples[]; }};
{ray_arrays(rays)}
const float ends[] = float[]({', '.join(str(float(r['end'])) for r in rays)});
const int stride = {spec['max_steps']+1};
void recordEuler(int id, int stepIndex, vec3 dir, Ray ray, bool reached) {{
    int base = (id * stride + stepIndex) * 5;
{stores(spec)}
    samples[base+4] = vec4(float(id+1), float(stepIndex), reached ? 1.0 : 0.0, 0.0);
}}
void main() {{
    int id = int(gl_GlobalInvocationID.x);
    if (gl_GlobalInvocationID.y != 0u || id >= origins.length()) return;
    vec3 dir = directions[id];
    Ray ray = initRay(origins[id] * SagA_rs, dir);
    recordEuler(id, 0, dir, ray, false);
    for (int i = 1; i < stride; ++i) {{
        rk4Step(ray, D_LAMBDA);
        bool reached = double(i) * double(D_LAMBDA) * double(ray.E)
                    >= double(ends[id]) * double(SagA_rs);
        recordEuler(id, i, dir, ray, reached);
        if (reached || intercept(ray, SagA_rs) || isnan(ray.r) || isinf(ray.r)) break;
    }}
}}
"""


def products(kind="initial"):
    if kind == "euler":
        from core import euler_protocol as protocol
    else:
        require(kind == "initial", "Unknown probe")
        protocol = initial_protocol
    spec = protocol.SPEC
    snapshots = generate.verify()
    folder = SOURCES["B0"]
    rays = read_json(RAYS, strict=True)
    require([r["case"] for r in rays] == ["radial", "circle", "inclined"], "Directed cases")
    inputs = {p.relative_to(ROOT).as_posix(): digest(p) for p in
              [Path(__file__), HERE/"b0"/kind/"capture.hpp", HERE/"b0/initial/probe.hpp", HERE/"targets.cmake",
               HERE/"common/session.py", HERE/"b0_b1/generate.py", HERE/"b0_b1/protocol.json", SPEC_FILE, RAYS, PROTOCOL,
               protocol.SPEC_FILE, Path(protocol.__file__), Path(initial_protocol.__file__)]}
    build_id = identity([snapshots, inputs])
    original = (folder/"black_hole.cpp").read_text(encoding="utf-8")
    source = once(original, "struct Engine {", "std::string loadedCompute;\nstruct Engine {")
    call = "glShaderSource(cs, 1, &src, nullptr);"
    source = once(source, call, "loadedCompute = src;\n        "+call)
    source = once(source, "window = glfwCreateWindow",
                  "glfwWindowHint(GLFW_VISIBLE, GLFW_FALSE);\n        window = glfwCreateWindow")
    size = (f"constexpr int stride = {spec['max_steps']+1};" if kind == "euler" else
            f"constexpr int widthPx = {SPEC['compute'][0]}, heightPx = {SPEC['compute'][1]};")
    require(source.count("int main() {") == 1, "Missing/duplicate main")
    source = source.partition("int main() {")[0] + f"""
constexpr char buildId[] = "{build_id}";
constexpr char schema[] = "{spec['version']}";
constexpr char header[] = "{','.join(protocol.HEADER)}";
{size}
constexpr const char* cases[] = {{{', '.join('"'+r['case']+'"' for r in rays)}}};
#include "{kind}/capture.hpp"
"""
    glsl = (folder/"geodesic.comp").read_text(encoding="utf-8")
    measured = euler_shader(glsl, rays, spec) if kind == "euler" else shader(glsl, rays)
    diff = ""
    for old, new, name, target in [(original, source, "black_hole.cpp", kind+".cpp"),
                                   (glsl, measured, "geodesic.comp", kind+".comp")]:
        diff += "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), name, target))
    files = {kind+".cpp": source.encode(), "geodesic.comp": measured.encode(), "changes.diff": diff.encode()}
    return files, dict(build_id=build_id, snapshots=snapshots, inputs=inputs,
                       generated={k: hash_bytes(v) for k, v in files.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--kind", choices=("initial", "euler"), default="initial")
    args = parser.parse_args()
    out = args.out
    files, meta = products(args.kind)
    out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out/name).write_bytes(content)
    write_json(out/"source.json", meta)
