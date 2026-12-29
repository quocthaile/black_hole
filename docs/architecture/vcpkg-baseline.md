# vcpkg Baseline and Dependency Management

## 1. Overview

[vcpkg](https://github.com/microsoft/vcpkg) is Microsoft's C++ package manager. In **manifest mode**, a project declares dependencies in `vcpkg.json`; vcpkg resolves and installs them for that project. CMake loads vcpkg integration through its toolchain file.

`builtin-baseline` identifies a Git commit in the Microsoft vcpkg registry. It establishes a registry-wide minimum version floor during dependency resolution; it does not necessarily lock every dependency to one exact version. A shared baseline helps keep dependency selection consistent for benchmark comparisons, but does not guarantee identical binaries or benchmark results.

## 2. Dependency Configuration

The current project manifest is:

```json
{
  "dependencies": [
    "glfw3",
    "glm",
    "glew"
  ],
  "builtin-baseline": "3855d4d6b52353ee2e2f73044327e59d01a18c84"
}
```

| Field | Description |
|---|---|
| `dependencies` | Direct dependencies required by the project. |
| `builtin-baseline` | Git commit used as the registry baseline. |

| Name | Role |
|---|---|
| `VCPKG_ROOT` | Environment variable pointing to a local vcpkg installation. |
| `CMAKE_TOOLCHAIN_FILE` | CMake setting that loads vcpkg's CMake integration; this project sets it from `VCPKG_ROOT` in `CMakePresets.json`. |
| `VCPKG_TARGET_TRIPLET` | Selects target platform and linkage configuration; this project's preset uses `x64-windows`. |
| `vcpkg.json` | Project manifest listing dependencies and versioning configuration. |
| `builtin-baseline` | Registry commit used for dependency version resolution. |

## 3. Dependency Versions

The versions below were checked against Microsoft's vcpkg registry at the project's baseline commit.

| Dependency | Baseline version | Purpose |
|---|---|---|
| GLFW (`glfw3`) | `3.4#1` | Window creation, OpenGL context and input handling |
| GLEW (`glew`) | `2.3.1` | OpenGL extension loading |
| GLM (`glm`) | `1.0.3` | Vector, matrix and mathematical operations |

In `3.4#1`, `3.4` is the upstream GLFW version and `#1` is the vcpkg port-version, a vcpkg packaging revision. The baseline gives the package version; per-port version metadata gives the port-version. See [`versions/baseline.json`](https://github.com/microsoft/vcpkg/blob/3855d4d6b52353ee2e2f73044327e59d01a18c84/versions/baseline.json) at commit `3855d4d6b52353ee2e2f73044327e59d01a18c84`.

OpenGL is a graphics API supplied through the platform and graphics driver. It is not a direct dependency declared in this project's `vcpkg.json`.

## 4. How `builtin-baseline` Is Generated

The Microsoft vcpkg Git repository contains registry version information, including `versions/baseline.json`. A Git commit SHA identifies one repository state. The project records that SHA in `vcpkg.json`, and vcpkg uses the referenced registry state to resolve dependency versions.

```mermaid
flowchart LR
    A[Microsoft vcpkg Git repository] --> B[Git commit SHA]
    B --> C[Registry version information and versions/baseline.json]
    C --> D[Project vcpkg.json builtin-baseline]
    D --> E[vcpkg dependency resolution]
```

Git generates commit identifiers as commits are created. The project author selects an appropriate accessible registry commit and records it as the baseline; the SHA is not generated from dependency names.

## 5. Creating an Initial Baseline

For a new project, begin with a manifest listing dependencies:

```json
{
  "dependencies": [
    "glfw3",
    "glm",
    "glew"
  ]
}
```

From the project root in PowerShell, ask vcpkg to add an initial baseline:

```powershell
& "$env:VCPKG_ROOT\vcpkg.exe" x-update-baseline --add-initial-baseline
```

The resulting manifest has the same dependencies and a generated baseline, for example:

```json
{
  "dependencies": [
    "glfw3",
    "glm",
    "glew"
  ],
  "builtin-baseline": "<generated-commit-sha>"
}
```

The generated SHA depends on registry configuration and the vcpkg checkout being used. Existing project users should use the committed manifest; cloning does not require regenerating its baseline.

## 6. Creating a Baseline Manually

For a standalone Git checkout of vcpkg, retrieve its current commit SHA:

```powershell
git -C "$env:VCPKG_ROOT" rev-parse HEAD
```

Insert the resulting SHA into `builtin-baseline` in `vcpkg.json`. It must identify a valid, accessible vcpkg registry commit. Do not use an arbitrary hash.

## 7. Inspecting the Current Baseline

Inspect the vcpkg installation directory:

```powershell
$env:VCPKG_ROOT
```

Inspect the local vcpkg Git commit:

```powershell
git -C "$env:VCPKG_ROOT" rev-parse HEAD
```

Inspect the project's baseline:

```powershell
$baseline = (Get-Content .\vcpkg.json -Raw | ConvertFrom-Json).'builtin-baseline'
$baseline
```

If the commit exists in the local vcpkg Git repository, inspect it:

```powershell
git -C "$env:VCPKG_ROOT" show -s $baseline
```

The current vcpkg checkout and project `builtin-baseline` may identify different commits.

## 8. Updating an Existing Baseline

Preview baseline changes:

```powershell
& "$env:VCPKG_ROOT\vcpkg.exe" x-update-baseline --dry-run
```

For a standalone vcpkg Git checkout, update its local registry when intentionally upgrading dependencies:

```powershell
git -C "$env:VCPKG_ROOT" pull --ff-only
```

Update the project's baseline and review the change:

```powershell
& "$env:VCPKG_ROOT\vcpkg.exe" x-update-baseline
git diff -- vcpkg.json
```

Reconfigure and rebuild, then test dependency changes before committing the update:

```powershell
cmake --fresh --preset msvc-vs2026
cmake --build --preset msvc-release
```

## 9. Version Management Strategies

| Mechanism | Purpose | Scope |
|---|---|---|
| `builtin-baseline` | Registry-wide version floor | Dependency graph |
| `version>=` | Minimum required version | Individual dependency |
| `overrides` | Explicit version selection | Individual dependency |

Use `builtin-baseline` to select the registry state for the graph. Add `version>=` when an individual dependency needs at least a given version. Use `overrides` when an explicit version is required. Constraints and overrides can affect what resolves above the baseline floor.

If `builtin-baseline` is removed, selection may depend on the configured registry and vcpkg installation, so users may resolve different versions. A standalone vcpkg Git checkout provides a local built-in registry. Some distributions or registry configurations require an explicit registry baseline; follow the requirements of the distribution and registry in use.

## 10. Dependency Baseline vs Simulation Baseline

| Baseline | Purpose |
|---|---|
| `builtin-baseline` | Dependency version management |
| B0 | Historical simulation implementation |
| B1 | CPU Hot Path Optimization snapshot |
| B2 | Corrected Fixed-step DP5 snapshot in `BlackHole3D_fixed_step_dp5` |
| B3 | Planned Adaptive Geodesic Marching in the development target `BlackHole3D` |

These concepts are independent. Updating simulation source code does not automatically require updating `builtin-baseline`.

## 11. Reproducibility Guidelines

For research and benchmark records:

- Keep the same dependency baseline when comparing simulation implementations.
- Record the actual installed dependency versions.
- Record the project Git commit.
- Record compiler and CMake versions.
- Record GPU and graphics driver information.
- Avoid unintentional dependency upgrades during benchmarks.
- Review and validate intentional dependency upgrades.

`builtin-baseline` controls registry version selection, but alone does not guarantee a fully reproducible binary or identical benchmark results. Toolchain versions, platform, graphics drivers and hardware, build settings, and runtime conditions also matter.

## 12. References

- [Microsoft vcpkg versioning](https://learn.microsoft.com/en-us/vcpkg/users/versioning)
- [`vcpkg.json` reference](https://learn.microsoft.com/en-us/vcpkg/reference/vcpkg-json)
- [`x-update-baseline` command](https://learn.microsoft.com/en-us/vcpkg/commands/update-baseline)
- [vcpkg CMake integration](https://learn.microsoft.com/en-us/vcpkg/users/buildsystems/cmake-integration)
- [Microsoft vcpkg repository](https://github.com/microsoft/vcpkg)
- [Registry `versions/baseline.json` at the project's verified commit](https://github.com/microsoft/vcpkg/blob/3855d4d6b52353ee2e2f73044327e59d01a18c84/versions/baseline.json)
