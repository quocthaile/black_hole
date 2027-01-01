// FIXTURE: exercise the production workload reducer without a renderer,
// driver, F8/F9, or session. Compile as a standalone C++20 executable.
#ifdef NDEBUG
#error Compile this test with assertions enabled
#endif
#include <algorithm>
#include <cassert>
#include <cstring>
#include <sstream>
#include <stdexcept>
#include <vector>

#define BLACK_HOLE_AF
using GLuint = unsigned;
using GLint = int;
enum { GL_SHADER_STORAGE_BUFFER, GL_STREAM_READ, GL_BUFFER_SIZE, GL_R32UI, GL_RED_INTEGER,
       GL_UNSIGNED_INT, GL_BUFFER_UPDATE_BARRIER_BIT };

namespace gpu_geodesic {
struct Settings {
    int maxSteps = 8192;
    int maxAttempts = 16384;
    int earlyTerminationEnabled = 1;
    int adaptiveEnabled = 1;
};
} // namespace gpu_geodesic

namespace glm {
struct ivec4 { int x, y, z, w; };
}

namespace fake {
struct Ray { glm::ivec4 work, result; };
std::vector<Ray> storage;
bool synchronized = false;
std::size_t bytesRead = 0;
} // namespace fake

namespace b1bench {
void check(bool valid, const char* reason) {
    if (!valid) throw std::runtime_error(reason);
}
} // namespace b1bench

namespace manual {
void check(bool valid, const char* reason) { b1bench::check(valid, reason); }
} // namespace manual

void glGenBuffers(int count, GLuint* buffer) {
    assert(count == 1);
    *buffer = 1;
}
void glBindBuffer(int, GLuint buffer) { assert(buffer == 1); }
void glBindBufferBase(int, GLuint index, GLuint buffer) { assert(index == 5 && buffer == 1); }
void glBufferData(int, std::size_t bytes, const void*, int) {
    assert(bytes % sizeof(fake::Ray) == 0);
    fake::storage.resize(bytes / sizeof(fake::Ray));
}
void glGetBufferParameteriv(int, int key, GLint* size) {
    assert(key == GL_BUFFER_SIZE);
    *size = static_cast<GLint>(fake::storage.size() * sizeof(fake::Ray));
}
void glClearBufferData(int, int, int, int, const void* value) {
    assert(value == nullptr);
    std::fill(fake::storage.begin(), fake::storage.end(), fake::Ray{});
}
void glMemoryBarrier(int bits) {
    assert(bits == GL_BUFFER_UPDATE_BARRIER_BIT);
    fake::synchronized = true;
}
void glGetBufferSubData(int, int offset, std::size_t bytes, void* data) {
    assert(fake::synchronized && offset == 0 && bytes <= fake::storage.size() * sizeof(fake::Ray));
    fake::synchronized = false;
    fake::bytesRead = bytes;
    std::memcpy(data, fake::storage.data(), bytes);
}
void glDeleteBuffers(int count, const GLuint* buffer) {
    assert(count == 1 && *buffer == 1);
    fake::storage.clear();
}

#include "../common/frame/workload.hpp"

void expectFailure(manual::Workload& workload, int width, int height) {
    try {
        workload.read(width, height, false);
        assert(false && "Accepted invalid GPU evidence");
    } catch (const std::runtime_error&) {
        // Any check failure must invalidate the sample rather than count a stale ray.
    }
}

int main() {
    manual::Workload workload;
    gpu_geodesic::Settings settings;
    workload.configure(settings);
    workload.allocate(200, 150);
    assert(fake::storage.size() == 30000);

    // One accepted trial, one retry which failed after three RHS calls.
    const fake::Ray ray{{1, 1, 10, 4}, {3, 2, 0, 0}};
    std::fill(fake::storage.begin(), fake::storage.end(), ray);
    assert(workload.read(200, 150, false).rays == 30000);
    workload.clear();
    assert(fake::storage.back().result.x == 0);
    std::fill_n(fake::storage.begin(), 7500, ray);
    fake::storage[7500] = {{-1, -1, -1, -1}, {99, -1, -1, -1}}; // Must not be read.
    const auto coarse = workload.read(100, 75, true);
    assert(fake::bytesRead == 7500 * sizeof(fake::Ray));
    assert(coarse.rays == 7500 && coarse.rhs == 75000 && coarse.stops[3] == 7500);
    assert(workload.distribution() == "counter,value,rays\naccepted,1,7500\nrhs,10,7500\n");

    workload.clear();
    std::fill_n(fake::storage.begin(), 29999, ray);
    expectFailure(workload, 200, 150); // Missing final invocation after restoration.
    expectFailure(workload, 208, 160); // Padding workgroups exceed capacity.
    fake::storage.back() = ray;
    assert(workload.read(200, 150, false).rays == 30000);
    fake::storage[0].work.z = 7; // Rejected attempt cannot be free on a successful ray.
    expectFailure(workload, 200, 150);
    fake::storage[0] = {{1, 1, 7, 4}, {14, 2, 1, 0}}; // No-progress reject before k1.
    assert(workload.read(200, 150, false).errors == 1);
    fake::storage[0] = {{1, 1, 14, 4}, {15, 2, 0, 1}};
    expectFailure(workload, 200, 150); // Attempt budget was not exhausted.

    settings.adaptiveEnabled = 0;
    workload.configure(settings);
    expectFailure(workload, 200, 150);
    std::fill(fake::storage.begin(), fake::storage.end(), fake::Ray{{1, 0, 6, 4}, {4, 2, 0, 0}});
    fake::storage[0] = {{1, 0, 8, 4}, {7, 2, 1, 0}}; // Partial failed fixed-step stage.
    assert(workload.read(200, 150, false).rhs == 180002);
    fake::storage[0].work.y = 1;
    expectFailure(workload, 200, 150);
    workload.release();
    assert(fake::storage.empty());
}
