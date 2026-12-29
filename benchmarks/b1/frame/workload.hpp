#pragma once
#include <cstdint>

namespace manual {
struct Totals {
    std::int64_t rays = 0, accepted = 0, rejected = 0, rhs = 0, sphereTests = 0;
    std::int64_t errors = 0, budget = 0;
    int spheres = -1;
};

// Match RayWork in geodesic.comp. No atomics, padding invocations or
// extrapolation from the step limit. Only workload allocates this buffer.
class Workload {
    struct RayWork {
        glm::ivec4 work;
        glm::ivec4 result;
    };
    static_assert(sizeof(RayWork) == 32);
    std::vector<RayWork> pixels;
    GLuint buffer = 0;
public:
    void allocate(int width, int height) {
        pixels.resize(width * height);
        glGenBuffers(1, &buffer);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glBufferData(GL_SHADER_STORAGE_BUFFER, pixels.size() * sizeof(RayWork), nullptr, GL_STREAM_READ);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 5, buffer);
    }

    void clear() const {
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glClearBufferData(GL_SHADER_STORAGE_BUFFER, GL_R32UI, GL_RED_INTEGER, GL_UNSIGNED_INT, nullptr);
    }

    Totals read() {
        glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, pixels.size() * sizeof(RayWork), pixels.data());
        Totals sum;
        for (const auto& pixel : pixels) {
            if (pixel.result.x != 1) continue;
            if (!sum.rays) sum.spheres = pixel.result.y;
            if (sum.spheres != pixel.result.y) sum.spheres = -1;
            ++sum.rays;
            sum.accepted += pixel.work.x;
            sum.rejected += pixel.work.y;
            sum.rhs += pixel.work.z;
            sum.sphereTests += pixel.work.w;
            sum.errors += pixel.result.z;
            sum.budget += pixel.result.w;
        }
        return sum;
    }
};
} // namespace manual
