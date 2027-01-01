cmake_minimum_required(VERSION 4.2)

project(BlackHoleSim LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Shared by all simulation targets and the optional B0/B1 probes.
find_package(OpenGL REQUIRED)
find_package(GLEW CONFIG REQUIRED)
find_package(glfw3 CONFIG REQUIRED)
find_package(glm CONFIG REQUIRED)

function(add_black_hole_executable target source)
    add_executable(${target} ${source})
    target_link_libraries(${target}
        PRIVATE
            OpenGL::GL
            GLEW::GLEW
            glfw
            glm::glm
    )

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

# The snapshot and development host share instrumentation, not source files.
function(add_dp5_target target host shader_dir)
    add_black_hole_executable(${target} ${host})
    add_black_hole_shaders(${target} ${shader_dir})

    if(target STREQUAL "BlackHole3D")
        # Only development consumes the A-F matrix. Keep the snapshot's inputs independent.
        set(af_spec "src/blackhole-evaluation/configs/development.json")
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${af_spec}")
        file(READ "${af_spec}" af_json)

        foreach(label IN ITEMS A B C D E F)
            string(JSON bits GET "${af_json}" flags "${label}")
            string(APPEND af_rows "    {\"${label}\", \"${bits}\"},\n")
        endforeach()

        foreach(key IN ITEMS
            h maxSteps captureRadius escapeRadius maxObjects
            fov_deg camera_radius camera_azimuth camera_elevation
            path_outbound path_inbound path_steps path_divisor frames
            atol rtol
            h_min h_max
            minFactor maxFactor safety maxAttempts
            parameter_version lod_policy path_version
        )
            string(JSON ${key} GET "${af_json}" "${key}")
        endforeach()

        foreach(size IN ITEMS window compute lod_compute)
            string(JSON ${size}_width GET "${af_json}" "${size}" 0)
            string(JSON ${size}_height GET "${af_json}" "${size}" 1)
        endforeach()
        foreach(preset IN ITEMS default loose tight)
            string(JSON scale_${preset} GET "${af_json}" presets "${preset}")
        endforeach()
        if(maxObjects LESS 1 OR maxObjects GREATER 16)
            message(FATAL_ERROR "Development maxObjects must fit the 16-slot GLSL Objects block")
        endif()
        if(maxSteps LESS 1 OR maxAttempts LESS maxSteps OR maxAttempts GREATER 306783378)
            message(FATAL_ERROR "Development step and attempt limits exceed workload counter bounds")
        endif()
        foreach(size IN ITEMS window compute lod_compute)
            foreach(axis IN ITEMS width height)
                if(NOT "${${size}_${axis}}" MATCHES "^[1-9][0-9]*$")
                    message(FATAL_ERROR "Invalid development ${size} ${axis}")
                endif()
            endforeach()
            math(EXPR pixels "${${size}_width} * ${${size}_height}")
            if(pixels GREATER 2147483647)
                message(FATAL_ERROR "Development ${size} exceeds 32-bit pixel indexing")
            endif()
        endforeach()
        if(lod_compute_width GREATER compute_width OR lod_compute_height GREATER compute_height)
            message(FATAL_ERROR "Development LOD dimensions exceed the full-resolution buffer")
        endif()

        string(JSON count LENGTH "${af_json}" image_frames)
        set(previous -1)
        if(count LESS 1 OR frames LESS_EQUAL 60 OR path_divisor LESS_EQUAL 0)
            message(FATAL_ERROR "Invalid development frame count, image schedule or camera divisor")
        endif()
        math(EXPR last "${count} - 1")
        foreach(index RANGE ${last})
            string(JSON frame GET "${af_json}" image_frames ${index})
            if(NOT frame MATCHES "^[0-9]+$" OR frame LESS_EQUAL previous OR frame GREATER_EQUAL frames)
                message(FATAL_ERROR "Invalid development image frame ${frame}")
            endif()
            list(APPEND frame_indices "${frame}")
            set(previous "${frame}")
        endforeach()

        # The template expects comma-separated frame indices, not a JSON array.
        list(JOIN frame_indices "," image_frames)
        configure_file(src/development_settings.hpp.in generated/development_settings.hpp @ONLY)
        target_include_directories(${target} PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/generated")
        target_compile_definitions(${target} PRIVATE BLACK_HOLE_AF)
    endif()

    target_include_directories(${target} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/benchmarks/common")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${host}")
    file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${host}" host_hash)
    target_compile_definitions(${target}
        PRIVATE
            BLACK_HOLE_TARGET="${target}"
            BLACK_HOLE_HOST_SHA256="${host_hash}"
            BLACK_HOLE_CONFIG="$<CONFIG>"
    )

    # Only the Windows/MSVC collector uses the signed frame protocol.
    if(NOT (MSVC AND WIN32))
        return()
    endif()

    file(GLOB frame_headers
        CONFIGURE_DEPENDS
        RELATIVE "${CMAKE_CURRENT_SOURCE_DIR}"
        "benchmarks/common/frame/*.hpp"
    )
    set(frame_inputs
        ${frame_headers}
        ${host}
        CMakeLists.txt
        benchmarks/common/startup.hpp
        benchmarks/common/preflight.hpp
        benchmarks/common/gpu.hpp
        benchmarks/b0_b1/protocol.json
        src/blackhole-evaluation/configs/protocol.json
        src/blackhole-evaluation/configs/b2.json
        ${shader_dir}/geodesic.comp
        ${shader_dir}/grid.vert
        ${shader_dir}/grid.frag
    )
    if(target STREQUAL "BlackHole3D")
        list(APPEND frame_inputs
            ${af_spec}
            src/development_settings.hpp.in
            src/blackhole-evaluation/configs/rays.json
            CMakePresets.json
            vcpkg.json
        )
    endif()

    # Match b2_build.py and af_build.py: target, then sorted path:digest lines, including final LF.
    # Even byte-identical hosts must not accept each other's session tickets.
    list(SORT frame_inputs)
    set(frame_hashes "${target}\n")
    foreach(source IN LISTS frame_inputs)
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${source}")
        file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${source}" hash)
        string(APPEND frame_hashes "${source}:${hash}\n")
    endforeach()
    string(SHA256 frame_id "${frame_hashes}")

    file(READ "benchmarks/b0_b1/protocol.json" protocol)
    string(JSON calibration GET "${protocol}" calibration_samples)
    target_compile_definitions(${target}
        PRIVATE
            BLACK_HOLE_FRAME_ID="${frame_id}"
            BLACK_HOLE_REPO="${CMAKE_CURRENT_SOURCE_DIR}"
            B1_CALIBRATION=${calibration}
            NOMINMAX
    )
    target_link_libraries(${target} PRIVATE bcrypt)
endfunction()

add_dp5_target(BlackHole3D_fixed_step_dp5 src/fixed_step_dp5/black_hole.cpp src/fixed_step_dp5)
target_compile_definitions(BlackHole3D_fixed_step_dp5 PRIVATE BLACK_HOLE_VARIANT="B2")

# Keep this as the startup target. A-F run in the same executable.
add_dp5_target(BlackHole3D src/black_hole.cpp shaders)
target_compile_definitions(BlackHole3D PRIVATE BLACK_HOLE_VARIANT="development")

option(BLACK_HOLE_B1_BENCHMARK "Build instrumented copies of the frozen snapshots" OFF)
if(BLACK_HOLE_B1_BENCHMARK)
    find_package(Python3 3.10 REQUIRED COMPONENTS Interpreter)
    include(benchmarks/targets.cmake)
endif()

if(CMAKE_GENERATOR MATCHES "^Visual Studio")
    set_property(DIRECTORY PROPERTY VS_STARTUP_PROJECT BlackHole3D)
endif()
