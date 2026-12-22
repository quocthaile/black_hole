cmake_minimum_required(VERSION 4.2)

project(BlackHoleSim LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Load the graphics libraries used by both implementations.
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

# B1 development
add_black_hole_executable(BlackHole3D src/black_hole.cpp)
add_black_hole_shaders(BlackHole3D shaders)

# B0 historical baseline
add_black_hole_executable(BlackHole3D_baseline src/baseline/black_hole.cpp)
add_black_hole_shaders(BlackHole3D_baseline src/baseline)


if(CMAKE_GENERATOR MATCHES "^Visual Studio")
    set_property(DIRECTORY PROPERTY VS_STARTUP_PROJECT BlackHole3D)
endif()
