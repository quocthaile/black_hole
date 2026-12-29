cmake_minimum_required(VERSION 4.2)

project(BlackHoleSim LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Load the graphics libraries shared by all three targets.
find_package(OpenGL REQUIRED)
find_package(GLEW CONFIG REQUIRED)
find_package(glfw3 CONFIG REQUIRED)
find_package(glm CONFIG REQUIRED)

function(add_black_hole_executable target source)
    add_executable(${target} ${source})
    target_link_libraries(${target} PRIVATE OpenGL::GL GLEW::GLEW glfw glm::glm)

    if(MSVC)
        target_compile_options(${target} PRIVATE /utf-8)
    endif()

    set_target_properties(${target} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin/$<CONFIG>/${target}"
        VS_DEBUGGER_WORKING_DIRECTORY "$<TARGET_FILE_DIR:${target}>"
    )
endfunction()

function(add_black_hole_shaders target directory)
    set(shaders
        "${CMAKE_CURRENT_SOURCE_DIR}/${directory}/geodesic.comp"
        "${CMAKE_CURRENT_SOURCE_DIR}/${directory}/grid.vert"
        "${CMAKE_CURRENT_SOURCE_DIR}/${directory}/grid.frag"
    )
    set(runtime_dir "${CMAKE_BINARY_DIR}/bin/$<CONFIG>/${target}")

    # A shader dependency refreshes runtime files even when C++ does not relink.
    add_custom_target(${target}_shaders
        COMMAND ${CMAKE_COMMAND} -E make_directory "${runtime_dir}"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different ${shaders} "${runtime_dir}"
        DEPENDS ${shaders}
        VERBATIM
    )
    add_dependencies(${target} ${target}_shaders)
endfunction()

# B0: historical baseline.
add_black_hole_executable(BlackHole3D_baseline src/baseline/black_hole.cpp)
add_black_hole_shaders(BlackHole3D_baseline src/baseline)

# B1: CPU Hot Path Optimization snapshot, with the original Euler shader.
add_black_hole_executable(BlackHole3D_cpu_hotpath src/cpu_hotpath/black_hole.cpp)
add_black_hole_shaders(BlackHole3D_cpu_hotpath src/cpu_hotpath)

# Active development: keep the original target name for tools and presets.
add_black_hole_executable(BlackHole3D src/black_hole.cpp)
add_black_hole_shaders(BlackHole3D shaders)
# Bind trace captures to the host source even in a locally modified checkout.
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS src/black_hole.cpp)
file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/src/black_hole.cpp" BLACK_HOLE_HOST_SHA256)
target_compile_definitions(BlackHole3D PRIVATE
    BLACK_HOLE_HOST_SHA256="${BLACK_HOLE_HOST_SHA256}" BLACK_HOLE_CONFIG="$<CONFIG>")

# The manual collector lives on the development target. A changed header,
# protocol or shader must invalidate even an incremental Release build.
if(MSVC AND WIN32)
    file(GLOB frame_headers CONFIGURE_DEPENDS RELATIVE "${CMAKE_CURRENT_SOURCE_DIR}"
        "benchmarks/b1/frame/*.hpp")
    set(frame_inputs ${frame_headers} src/black_hole.cpp CMakeLists.txt
        benchmarks/b1/startup.hpp benchmarks/b1/preflight.hpp benchmarks/b1/gpu.hpp
        benchmarks/b1/protocol.json src/blackhole-evaluation/configs/protocol.json
        src/blackhole-evaluation/configs/b2.json shaders/geodesic.comp shaders/grid.vert shaders/grid.frag)
    list(SORT frame_inputs)
    set(frame_hashes "")
    foreach(source IN LISTS frame_inputs)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${source}")
        file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${source}" hash)
        string(APPEND frame_hashes "${hash}")
    endforeach()
    string(SHA256 frame_id "${frame_hashes}")
    file(READ "benchmarks/b1/protocol.json" protocol)
    string(JSON calibration GET "${protocol}" calibration_samples)
    target_compile_definitions(BlackHole3D PRIVATE BLACK_HOLE_FRAME_ID="${frame_id}"
        BLACK_HOLE_REPO="${CMAKE_CURRENT_SOURCE_DIR}" B1_CALIBRATION=${calibration} NOMINMAX)
    target_link_libraries(BlackHole3D PRIVATE bcrypt)
endif()

option(BLACK_HOLE_B1_BENCHMARK "Build instrumented copies of the frozen snapshots" OFF)
if(BLACK_HOLE_B1_BENCHMARK)
    find_package(Python3 3.10 REQUIRED COMPONENTS Interpreter)
    include(benchmarks/b1/targets.cmake)
endif()

if(CMAKE_GENERATOR MATCHES "^Visual Studio")
    set_property(DIRECTORY PROPERTY VS_STARTUP_PROJECT BlackHole3D)
endif()
