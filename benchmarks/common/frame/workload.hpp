#pragma once
#include <array>
#include <cstdint>

namespace manual {
#ifdef BLACK_HOLE_AF
// Indexed by the GLSL stop code. A zero in a cleared slot means no invocation
// wrote the ray. END and ERROR_TOO_LARGE are trace/trial states, not frame stops.
inline constexpr const char* stopNames[] = {
    "running", "capture", "disk", "object", "escape", "budget", "bad_direction",
    "horizon", "pole", "nonfinite", "angular_step", "end", "error_too_large",
    "step_underflow", "no_progress", "attempt_budget", "invalid_parameters"
};
#endif

struct Totals {
    std::int64_t rays = 0, accepted = 0, rejected = 0, rhs = 0, sphereTests = 0;
    std::int64_t errors = 0, budget = 0;
    int spheres = -1;
#ifdef BLACK_HOLE_AF
    std::array<int, std::size(stopNames)> stops{};
#endif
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
#ifdef BLACK_HOLE_AF
    // Histogram bins are counts of real rays in scored frames only. Keeping
    // them in memory avoids file I/O during rendering and bounds RAM use.
    std::vector<std::int64_t> stepCounts, rhsCounts;
    gpu_geodesic::Settings settings;

    void validateRay(const RayWork& pixel) const {
        const int stop = pixel.result.x;
        const int spheres = pixel.result.y;
        check(stop >= 1 && stop < int(std::size(stopNames)) && stop != 11 && stop != 12,
              "Missing ray or invalid stop reason");
        const bool budget = stop == 5 || stop == 15;
        const bool error = stop > 4 && !budget;
        check(pixel.result.z == int(error) && pixel.result.w == int(budget) && spheres == 2,
              "Ray status or scene mismatch");
        check(settings.earlyTerminationEnabled || (stop != 2 && stop != 3), "Unexpected early stop");

        const int accepted = pixel.work.x;
        const int rejected = pixel.work.y;
        const int rhs = pixel.work.z;
        check(accepted >= 0 && accepted <= settings.maxSteps && rejected >= 0 && rhs >= 0 &&
              rejected <= settings.maxAttempts - accepted, "Invalid ray step counts");
        check(stop != 5 || accepted == settings.maxSteps, "Early step budget");
        // Each accepted segment tests every sphere. At the origin a safety
        // boundary or containment can end that search early.
        check(pixel.work.w >= spheres * accepted && pixel.work.w <= spheres * (accepted + 1),
              "Invalid sphere test count");
        if (!settings.adaptiveEnabled) {
            check(stop <= 10 && rejected == 0 && rhs >= 6 * accepted &&
                  rhs <= 6 * (accepted + int(error)), "Invalid fixed-step work");
            return;
        }
        check(stop != 15 || accepted + rejected == settings.maxAttempts, "Early attempt budget");
        // A complete DP5(4) attempt costs seven calls; a failed stage can
        // consume fewer. Only a terminal failure may reject before k1.
        const int extraCalls = rhs - 7 * accepted;
        check(rhs >= 7 * accepted && extraCalls >= rejected - int(error) &&
              extraCalls <= 7 * rejected, "Invalid adaptive work");
    }
#endif

public:
#ifdef BLACK_HOLE_AF
    void configure(const gpu_geodesic::Settings& controls) {
        settings = controls;
        stepCounts.resize(settings.maxSteps + 1);
        rhsCounts.resize(7 * settings.maxAttempts + 1);
    }

    std::string distribution() const {
        std::ostringstream output;
        output << "counter,value,rays\n";
        for (std::size_t i = 0; i < stepCounts.size(); ++i)
            if (stepCounts[i]) output << "accepted," << i << ',' << stepCounts[i] << '\n';
        for (std::size_t i = 0; i < rhsCounts.size(); ++i)
            if (rhsCounts[i]) output << "rhs," << i << ',' << rhsCounts[i] << '\n';
        return output.str();
    }
#endif

    void allocate(int width, int height) {
        pixels.resize(width * height);
        glGenBuffers(1, &buffer);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glBufferData(GL_SHADER_STORAGE_BUFFER, pixels.size() * sizeof(RayWork), nullptr, GL_STREAM_READ);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 5, buffer);
#ifdef BLACK_HOLE_AF
        GLint bytes = 0;
        glGetBufferParameteriv(GL_SHADER_STORAGE_BUFFER, GL_BUFFER_SIZE, &bytes);
        check(bytes == pixels.size() * sizeof(RayWork), "Invalid workload SSBO size");
#endif
    }

    void clear() const {
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glClearBufferData(GL_SHADER_STORAGE_BUFFER, GL_R32UI, GL_RED_INTEGER, GL_UNSIGNED_INT, nullptr);
    }

    Totals read(int width, int height, bool scored) {
        // The allocation is for the full grid and is cleared in its entirety.
        // Coarse frames never read or count the unused tail.
        const std::size_t count = std::size_t(width) * height;
        check(count > 0 && count <= pixels.size(), "Workload grid exceeds SSBO capacity");
        glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, count * sizeof(RayWork), pixels.data());
        Totals sum;
        for (std::size_t i = 0; i < count; ++i) {
            const RayWork& pixel = pixels[i];
#ifdef BLACK_HOLE_AF
            validateRay(pixel);
            ++sum.stops[pixel.result.x];
            if (scored) {
                ++stepCounts[pixel.work.x];
                ++rhsCounts[pixel.work.z];
            }
#else
            if (pixel.result.x != 1) continue;
#endif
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

    // Capture is global; waiting for its destructor would outlive the GL context.
    void release() {
        if (buffer) glDeleteBuffers(1, &buffer);
        buffer = 0;
    }
};
} // namespace manual
