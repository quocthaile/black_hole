## B3 development coding style

Apply these rules only to future authorized edits in the development target
BlackHole3D, limited to the following paths.

- src/black_hole.cpp
- src/development_settings.hpp.in
- shaders/geodesic.comp
- shaders/grid.vert
- shaders/grid.frag

Never start a formatting pass merely because these rules exist. Keep B0, B1,
B2, shared instrumentation and evaluation code outside this style scope.

### Option D — Allman and explicit control flow

- Use four spaces per indentation level. Aim for 100 columns where practical.
- Put opening and closing braces on their own lines for namespaces, types,
  functions, lambdas and control blocks. Align braces with their owning block.
  Put else and catch on separate lines. Preserve else-if chains and guard clauses.
- Use braces even for a single statement in if, else, for, while and do bodies.
  Expand dense one-line functions and separate independent declarations.
- In C++, write Type* p and const Type& value. Use explicit nullptr comparisons
  for raw pointers and natural Boolean conditions for bool. Use explicit types
  where they clarify data flow. Keep auto when it preserves semantics or clarity.
- Expand dense conditional expressions only when evaluation order, short-circuit
  behavior, initialization, lifetimes, references and side effects stay intact.
  Keep established names, namespace qualifications and function signatures.

### Level 4 — Technical comments and research integrity

- Write concise English comments for non-obvious decisions. Explain physical
  units, coordinate conventions, affine parameter, DP5(4) error estimation,
  accepted and rejected trials, event priority, motion LOD, CPU/GPU timing
  scopes and synchronization where relevant. Avoid restating individual lines.
- Preserve the algorithm, coefficients, floating-point evaluation order,
  precision, stopping conditions, counters, API, data layouts, bindings,
  query boundaries, barriers, include order, embedded shaders, GLSL #version
  position and CMake @...@ placeholders. Keep the A–F mapping unchanged.
- Review these rules manually when editing. Never infer numerical equivalence
  or performance from the presence of an editor configuration.

## Python evaluation coding style

Apply these rules only to authorized edits in the following paths.

- src/blackhole-evaluation/blackhole_evaluation.py
- src/blackhole-evaluation/core/*.py
- src/blackhole-evaluation/core/development/*.py
- src/blackhole-evaluation/tests/*.py

Follow PEP 8 and PEP 257. Use four spaces per indentation level. The project
target is at most 99 columns for Python code and 72 for prose comments and
docstrings where practical. Preserve exact commands, identifiers and data.

- Prefer explicit control flow over nested conditional expressions. Break
  long calls and validation conditions inside parentheses, with one logical
  argument or condition per line when it improves readability.
- Preserve short-circuit evaluation, argument evaluation order, exceptions,
  diagnostic identifiers, CLI flags, exit codes, paths and output schemas.
  Keep existing public names and established mathematical notation.
- Give new scripts a module docstring describing purpose, required inputs,
  outputs, relevant CLI arguments and a reproducible invocation. Document
  meaningful failure conditions and use the existing validation helpers.
  Preserve user-facing messages and CLI help when editing documentation.
- Use the standard library for simple I/O and validation where appropriate.
  Keep the existing scientific dependencies and test framework.

### Scientific Python and numerical documentation

Use NumPy-style docstrings for nontrivial scientific functions. Include a
short summary and the relevant Parameters, Returns, Raises and Notes sections.
Add Examples or References when they help reproduce or verify a calculation.
Document array shapes, dtype, state ordering, units, coordinate conventions,
affine parameter, tolerances, domain restrictions and failure conditions
where applicable. Keep short helpers concise.

Explain non-obvious numerical decisions in English. Preserve solver choice,
initial conditions, precision, operator grouping, floating-point evaluation
order, array axes, checkpoint order, event priority, counters and thresholds.
Keep reference calculations independent of the implementation under test.
Never adjust an acceptance criterion or fixture to make a style edit pass.

## CMake coding style

Scope these rules to the root CMakeLists.txt and benchmarks/targets.cmake.

- Preserve the existing target-based Modern CMake design. Use four spaces,
  lowercase command names and a practical target of 100 columns.
- Wrap long commands by logical argument group. Keep target names and scope
  keywords visible. Put long lists of libraries, definitions, properties or
  dependencies on separate lines and align the closing parenthesis with the
  opening command for multiline calls.
- Explain a non-obvious function's purpose, arguments, generated outputs,
  dependencies or configuration constraints in concise English comments.
- Preserve argument boundaries, quoting, list expansion, variable scope,
  generator expressions, target visibility, command order, build flags and
  configure_file placeholders. Keep target names, shader staging, runtime
  directories and build identity inputs unchanged during readability work.

## JSON configuration style

Apply these rules only to the hand-maintained configuration files listed here.

- src/blackhole-evaluation/configs/development.json
- src/blackhole-evaluation/configs/b2.json
- src/blackhole-evaluation/configs/protocol.json
- src/blackhole-evaluation/configs/rays.json
- benchmarks/b0_b1/protocol.json
- CMakePresets.json
- vcpkg.json

Use strict JSON with four-space indentation, one property per line in
multiline objects and readable arrays. Use double quotes for keys and
strings. Do not add comments, trailing commas or duplicate keys.

Preserve key spelling and order, array order, schema, data types, numeric
literal precision and representation, and leading zeros in strings.
Keep the A–F flags exactly as defined, including "000". Never apply these
rules to generated data, raw captures, manifests, lock files, reports,
fixtures, build products or environment directories.

## Research integrity for evaluation and build files

These conventions govern future explicitly requested changes. They do not
authorize a formatting pass, refactoring or any edits to frozen snapshots.
Keep src/baseline/, src/cpu_hotpath/ and src/fixed_step_dp5/ immutable.

On Windows/MSVC, CMakeLists.txt and selected configuration files contribute
to BLACK_HOLE_FRAME_ID. The evaluator records digests of its entry point and
core Python modules. Even whitespace or comments can change recorded hashes.
For future authorized edits, identify affected artifacts and validate them
under the applicable project protocol. Keep historical evidence intact.
Never infer numerical equivalence, unchanged provenance or a speedup from
a style change alone.
