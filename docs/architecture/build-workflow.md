## Build Workflow

### Build Process

The configure preset creates the Visual Studio build tree and runs dependency discovery. In vcpkg manifest mode, configuration also resolves and installs the declared packages. Choose a build configuration and build any of the four simulation targets independently. Each target stages three GLSL source files beside its executable. OpenGL compiles them at runtime.

```mermaid
flowchart TD
    A["Clone repository"] --> B["Install development tools"]
    B --> C["Install and bootstrap vcpkg"]
    C --> D["Set VCPKG_ROOT"]
    D --> E["Open project"]
    E --> F{"Workflow"}
    F -->|"IDE"| G["Visual Studio 2026"]
    F -->|"Command line"| H["Developer PowerShell"]
    G --> I["Configure: msvc-vs2026"]
    H --> I
    I --> J["Resolve and install dependencies"]
    J --> K{"Configuration"}
    K -->|"Debug"| L["MSVC-Debug"]
    K -->|"Release"| M["MSVC-Release"]
    K -->|"RelWithDebInfo"| U["MSVC-RelWithDebInfo"]
    L --> N{"Select target"}
    M --> N
    U --> N
    N -->|"Development"| O["BlackHole3D"]
    N -->|"B0"| P["BlackHole3D_baseline"]
    N -->|"B1"| Q["BlackHole3D_cpu_hotpath"]
    N -->|"B2"| B2["BlackHole3D_fixed_step_dp5"]
    B2 --> B2S["Stage shaders from src/fixed_step_dp5/"]
    B2S --> V
    O --> R["Stage shaders from shaders/"]
    P --> S["Stage shaders from src/baseline/"]
    Q --> T["Stage shaders from src/cpu_hotpath/"]
    R --> V["Run from the target directory"]
    S --> V
    T --> V
```

### Build System Architecture

`CMakePresets.json` supplies the Visual Studio 18 2026 generator, x64 architecture, vcpkg toolchain path, triplet and build configurations. During CMake configure, `CMakeLists.txt` discovers OpenGL and the vcpkg-provided GLFW, GLEW and GLM packages, and defines the executable and shader-staging targets. The `builtin-baseline` is dependency registry metadata; it is independent of the B0 simulation baseline.

```mermaid
flowchart TD
    subgraph Configuration
        A["CMakePresets.json: generator, x64, toolchain, triplet, presets"]
        B["CMakeLists.txt: requirements, targets, links, staging rules"]
        C["VCPKG_ROOT environment variable"]
        D["CMAKE_TOOLCHAIN_FILE"]
        E["VCPKG_TARGET_TRIPLET: x64-windows"]
    end

    subgraph Dependency_management
        F["vcpkg.cmake"]
        G["vcpkg.json"]
        H["builtin-baseline: registry version information"]
        I["vcpkg registry resolution and installation"]
        J["GLFW, GLEW, GLM"]
        K["OpenGL platform and driver"]
        L["find_package() and imported targets"]
    end

    subgraph Build_system
        M["CMake Configure"]
        N["CMake Generate"]
        O["Visual Studio 18 2026 generator"]
        P["MSBuild"]
        Q["MSVC compiler: C++ source files"]
        R["Linker: application executables"]
    end

    subgraph Runtime_assets
        S["Development shaders in shaders/"]
        DP["B2 shaders in src/fixed_step_dp5/"]
        Y["B1 shaders in src/cpu_hotpath/"]
        T["B0: src/baseline/geodesic.comp, grid.vert, grid.frag"]
        U["CMake shader staging rules"]
        V["OpenGL compiles GLSL at runtime"]
    end

    subgraph Application_targets
        B2["BlackHole3D_fixed_step_dp5"]
        W["BlackHole3D"]
        X["BlackHole3D_baseline"]
        Z["BlackHole3D_cpu_hotpath"]
    end

    C --> D
    A --> D
    A --> E
    D --> F
    E --> I
    G --> H
    G --> I
    H --> I
    F --> I
    I --> J
    B --> M
    A --> M
    F --> M
    J --> L
    K --> L
    L --> M
    M --> N
    N --> O
    O --> P
    P --> Q
    Q --> R
    R --> W
    R --> X
    R --> Z
    R --> B2
    DP --> U
    U --> B2
    B2 --> V
    B --> U
    S --> U
    T --> U
    Y --> U
    U --> W
    U --> X
    U --> Z
    W --> V
    X --> V
    Z --> V
```

See the [four targets and shader paths](../../README.md#versions).
The [frozen B2 solver](../design/B2_design.md) and development target currently
use fixed-step DP5. The default Visual Studio startup target is still BlackHole3D.
Select BlackHole3D_fixed_step_dp5 explicitly for B2; do not substitute the development executable.

### Build Configuration Summary

| Component | Configuration | Purpose |
|---|---|---|
| Build system | CMake | Configure and generate native build files |
| Generator | Visual Studio 18 2026 | Generate Visual Studio projects |
| Native build tool | MSBuild | Execute generated build rules |
| Compiler | MSVC | Compile C++ source files |
| Language standard | C++20 | C++ language requirements |
| Architecture | x64 | Target architecture |
| Package manager | vcpkg manifest mode | Resolve and install external dependencies |
| Triplet | `x64-windows` | Select target package configuration |
| Graphics API | OpenGL 4.3 or later | Rendering and compute shaders |
| Shader language | GLSL | GPU programming, compiled at runtime through OpenGL |

### Build File Responsibilities

| File | Responsibility |
|---|---|
| `CMakeLists.txt` | Project requirements, executable targets, linking and shader staging |
| `CMakePresets.json` | Generator, architecture, toolchain, triplet and configure/build presets |
| `vcpkg.json` | Dependency declarations and registry baseline |
| `vcpkg.cmake` | CMake integration supplied by the external vcpkg installation |
| `CMakeCache.txt` | Locally generated cached CMake configuration; do not commit it |
