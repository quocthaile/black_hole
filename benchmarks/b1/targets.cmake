set(b1_dir "${CMAKE_CURRENT_LIST_DIR}")
file(GLOB b1_inputs CONFIGURE_DEPENDS "${b1_dir}/*.hpp" "${b1_dir}/generate.py"
    "${b1_dir}/common.py" "${b1_dir}/protocol.json"
    "src/blackhole-evaluation/configs/protocol.json" "src/baseline/*" "src/cpu_hotpath/*")

# Always inspect the complete trees, even if every generated file is up to date.
add_custom_target(b1_verify
    COMMAND Python3::Interpreter "${b1_dir}/generate.py" --check VERBATIM)

function(add_b1_variant variant snapshot)
    set(output "${CMAKE_BINARY_DIR}/generated/b1/${variant}")
    set(products "${output}/measured.cpp" "${output}/changes.diff" "${output}/source.json")
    add_custom_command(OUTPUT ${products}
        COMMAND Python3::Interpreter "${b1_dir}/generate.py" ${variant} "${output}"
        DEPENDS ${b1_inputs} b1_verify VERBATIM)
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
        target_include_directories(${target} PRIVATE "${b1_dir}")
        string(TOUPPER "${mode}" flag)
        target_compile_definitions(${target} PRIVATE B1_${flag} B1_TARGET="${target}")
        if(mode STREQUAL "negative_x")
            target_compile_definitions(${target} PRIVATE B1_VALIDATION)
        endif()
    endforeach()
endfunction()

add_b1_variant(B0 src/baseline)
add_b1_variant(B1 src/cpu_hotpath)

# A separate runtime prevents the regular B0 shader copy from replacing the probe.
set(initial_dir "${CMAKE_BINARY_DIR}/generated/b1/initial")
set(initial_runtime "${CMAKE_BINARY_DIR}/bin/$<CONFIG>/B0_initial")
set(evaluation_dir "${CMAKE_CURRENT_SOURCE_DIR}/src/blackhole-evaluation")
add_custom_command(
    OUTPUT "${initial_dir}/initial.cpp" "${initial_dir}/geodesic.comp"
           "${initial_dir}/source.json" "${initial_dir}/changes.diff"
    COMMAND Python3::Interpreter "${b1_dir}/initial_generate.py" "${initial_dir}"
    DEPENDS ${b1_inputs} b1_verify "${b1_dir}/initial_generate.py" "${b1_dir}/initial/capture.hpp"
            "${b1_dir}/targets.cmake" "${evaluation_dir}/core/initial_protocol.py"
            "${evaluation_dir}/configs/initial.json" "${evaluation_dir}/configs/rays.json"
    VERBATIM)
add_custom_target(B0_initial_assets
    COMMAND ${CMAKE_COMMAND} -E make_directory "${initial_runtime}"
    COMMAND ${CMAKE_COMMAND} -E copy_if_different "${initial_dir}/geodesic.comp"
            "${CMAKE_CURRENT_SOURCE_DIR}/src/baseline/grid.vert"
            "${CMAKE_CURRENT_SOURCE_DIR}/src/baseline/grid.frag" "${initial_runtime}"
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${CMAKE_CURRENT_SOURCE_DIR}/src/baseline/geodesic.comp" "${initial_runtime}/original.comp"
    DEPENDS "${initial_dir}/initial.cpp" "${initial_dir}/geodesic.comp" VERBATIM)
add_black_hole_executable(B0_initial "${initial_dir}/initial.cpp")
target_include_directories(B0_initial PRIVATE "${b1_dir}")
add_dependencies(B0_initial B0_initial_assets)
