#pragma once
#include <array>
#include <bit>
#include <filesystem>
#include <map>
#include <stdexcept>
#include <thread>

#if defined(B1_VALIDATION) || defined(B1_PROFILE)
#define B1_TRACE
#endif

namespace b1bench {
namespace fs = std::filesystem;
using Timer = std::chrono::steady_clock;
using Tick = long long;

inline Tick ns(Timer::duration duration) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(duration).count();
}

inline Tick elapsed(Timer::time_point start) {
    return ns(Timer::now() - start);
}

inline void check(bool valid, const std::string& reason) {
    if (!valid) throw std::runtime_error(reason);
}

// This header precedes the global Engine. Do not reset these in main.
constinit int startupLookups = 0;
constinit Tick startupNs = 0;
std::map<std::string, std::string> sources;
std::map<std::string, int> compilation, linkage;

void compiled(GLuint shader, const char* stage) {
    GLint ok = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    compilation[stage] = ok;
    if (!ok) {
        char log[8192]{};
        glGetShaderInfoLog(shader, sizeof(log), nullptr, log);
        std::cerr << stage << " compile: " << log << std::endl;
        std::exit(2);
    }
}

void linked(GLuint program, const char* name) {
    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    linkage[name] = ok;
    if (!ok) {
        char log[8192]{};
        glGetProgramInfoLog(program, sizeof(log), nullptr, log);
        std::cerr << name << " link: " << log << std::endl;
        std::exit(2);
    }
}

struct Sample {
    unsigned id = 0;
    int events = 0;
    Tick frame_ns = 0, grid_ns = 0;
#ifdef B1_TIMING
    bool rebuilt = false;
#endif
#ifdef B1_TRACE
    int rebuild = 0, init_calls = 0, changed_calls = 0, early_return = 0;
    int vbo_calls = 0, ebo_calls = 0, lookup_delta = 0, uniform_updates = 0;
    GLsizeiptr vbo_bytes = 0, ebo_bytes = 0;
#endif
#ifdef B1_PROFILE
    Tick objects_ns = 0, init_grid_ns = 0, changed_ns = 0, vbo_ns = 0, ebo_ns = 0;
    Tick matrix_ns = 0, lookup_ns = 0, draw_grid_ns = 0, dispatch_cpu_ns = 0;
    Tick quad_cpu_ns = 0, swap_ns = 0, poll_ns = 0;
#endif
};
std::vector<Sample> samples;
Sample* current = nullptr;
fs::path out;
std::string scene;
std::ostringstream info;

#ifdef B1_VALIDATION
GLint location = -1;
std::array<float, 16> sent{};
void sentMatrix(GLint loc, const glm::mat4& matrix) {
    check(loc >= 0, "viewProj location");
    location = loc;
    std::memcpy(sent.data(), glm::value_ptr(matrix), sizeof(sent));
}

void dispatch(int w, int h, GLuint x, GLuint y) {
    check(w == 200 && h == 150 && x == 13 && y == 10, "dispatch dimensions");
    if (current->id == 0)
        info << "compute=" << w << ',' << h << "\ngroups=" << x << ',' << y << ",1\n";
}
#endif
} // namespace b1bench

#ifdef B1_PROFILE
#include "gpu.hpp"
#endif
