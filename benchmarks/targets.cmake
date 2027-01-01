set(b1_dir "${CMAKE_CURRENT_LIST_DIR}")
file(GLOB b1_inputs
    CONFIGURE_DEPENDS
    "${b1_dir}/common/*.hpp"
    "${b1_dir}/b0_b1/*.hpp"
    "${b1_dir}/b0_b1/generate.py"
    "${b1_dir}/common/session.py"
    "${b1_dir}/b0_b1/protocol.json"
    "src/blackhole-evaluation/configs/protocol.json"
    "src/baseline/*"
    "src/cpu_hotpath/*"
)

# Always inspect the complete trees, even if every generated file is up to date.
add_custom_target(b1_verify
    COMMAND Python3::Interpreter "${b1_dir}/b0_b1/generate.py" --check
    VERBATIM
)

# Opt in explicitly. Build only, in a fresh temporary tree, never run a renderer.
add_custom_target(b2_build_check
    COMMAND Python3::Interpreter "${b1_dir}/tests/check_build.py" "${CMAKE_COMMAND}"
    USES_TERMINAL
    VERBATIM
)

function(add_b1_variant variant snapshot)
    set(output "${CMAKE_BINARY_DIR}/generated/b1/${variant}")
    set(products
        "${output}/measured.cpp"
        "${output}/changes.diff"
        "${output}/source.json"
    )

    # generate.products() includes this CMake file in the embedded build_id.
    add_custom_command(OUTPUT ${products}
        COMMAND Python3::Interpreter "${b1_dir}/b0_b1/generate.py" ${variant} "${output}"
        DEPENDS
            ${b1_inputs}
            "${b1_dir}/targets.cmake"
            b1_verify
        VERBATIM
    )
    add_custom_target(${variant}_generate DEPENDS ${products})
    add_dependencies(${variant}_generate b1_verify)

    set(modes validation timing frame_only profile)
    if(variant STREQUAL "B1")
        list(APPEND modes negative_x)
    endif()

    foreach(mode IN LISTS modes)
        set(target "${variant}_${mode}")
        add_black_hole_executable(${target} "${output}/measured.cpp")
        add_black_hole_shaders(${target} ${snapshot})
        add_dependencies(${target} ${variant}_generate)
        target_include_directories(${target} PRIVATE "${b1_dir}/b0_b1" "${b1_dir}/common")

        string(TOUPPER "${mode}" flag)
        target_compile_definitions(${target} PRIVATE B1_${flag} B1_TARGET="${target}")
        # The B1 negative control must pass through the same validation path.
        if(mode STREQUAL "negative_x")
            target_compile_definitions(${target} PRIVATE B1_VALIDATION)
        endif()
    endforeach()
endfunction()

add_b1_variant(B0 src/baseline)
add_b1_variant(B1 src/cpu_hotpath)

# Private runtimes keep the probe shader and the frozen shader separate.
set(evaluation_dir "${CMAKE_CURRENT_SOURCE_DIR}/src/blackhole-evaluation")

function(add_b0_probe kind)
    set(target "B0_${kind}")
    set(output "${CMAKE_BINARY_DIR}/generated/b1/${kind}")
    set(runtime "${CMAKE_BINARY_DIR}/bin/$<CONFIG>/${target}")
    set(products
        "${output}/${kind}.cpp"
        "${output}/geodesic.comp"
        "${output}/source.json"
        "${output}/changes.diff"
    )

    add_custom_command(OUTPUT ${products}
        COMMAND Python3::Interpreter "${b1_dir}/b0/generate.py" "${output}" --kind ${kind}
        DEPENDS
            ${b1_inputs}
            b1_verify
            "${b1_dir}/targets.cmake"
            "${b1_dir}/b0/generate.py"
            "${b1_dir}/b0/initial/probe.hpp"
            "${b1_dir}/b0/${kind}/capture.hpp"
            "${evaluation_dir}/core/initial_protocol.py"
            "${evaluation_dir}/configs/initial.json"
            "${evaluation_dir}/core/${kind}_protocol.py"
            "${evaluation_dir}/configs/${kind}.json"
            "${evaluation_dir}/configs/rays.json"
        VERBATIM
    )

    add_custom_target(${target}_assets
        COMMAND ${CMAKE_COMMAND} -E make_directory "${runtime}"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${output}/geodesic.comp"
            "${CMAKE_CURRENT_SOURCE_DIR}/src/baseline/grid.vert"
            "${CMAKE_CURRENT_SOURCE_DIR}/src/baseline/grid.frag"
            "${runtime}"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${CMAKE_CURRENT_SOURCE_DIR}/src/baseline/geodesic.comp"
            "${runtime}/original.comp"
        DEPENDS ${products}
        VERBATIM
    )

    add_black_hole_executable(${target} "${output}/${kind}.cpp")
    target_include_directories(${target} PRIVATE "${b1_dir}/b0" "${b1_dir}/common")
    target_compile_definitions(${target} PRIVATE B0_CONFIGURATION="$<CONFIG>")
    add_dependencies(${target} ${target}_assets)
endfunction()

add_b0_probe(initial)
add_b0_probe(euler)
