set(b1_dir "${CMAKE_CURRENT_LIST_DIR}")
file(GLOB b1_inputs CONFIGURE_DEPENDS "${b1_dir}/*.hpp" "${b1_dir}/generate.py"
    "${b1_dir}/common.py" "${b1_dir}/protocol.json"
    "src/r0/configs/protocol.json" "src/baseline/*" "src/cpu_hotpath/*")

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
