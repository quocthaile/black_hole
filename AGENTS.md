## B3 development coding style

Apply these rules only to future authorized edits in the development target
BlackHole3D, limited to the following paths.

- src/black_hole.cpp
- src/af_settings.hpp.in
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
