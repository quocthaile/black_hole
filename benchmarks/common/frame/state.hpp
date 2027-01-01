#pragma once
#include <string>

namespace manual {
constexpr int warmup = 60;
#ifdef BLACK_HOLE_AF
constexpr int total = gpu_geodesic::frameCount;
#else
constexpr int total = 360;
#endif

// Only completeFrame advances the counter. A key delivered by pollEvents
// cannot turn the frame already on screen into sample zero.
struct State {
    int count = 0;
    bool started = false;
    bool confirmed = false;
    std::string failure;

    bool done() const { return confirmed || !failure.empty(); }
    bool sampling() const { return started && !done() && count < total; }
    bool recording() const { return sampling() && count >= warmup; }

    void fail(const char* reason) {
        if (failure.empty()) failure = reason;
    }

    bool start(bool press, bool focused) {
        if (!press || !focused || started || done()) return false;
        started = true;
        return true;
    }

    void completeFrame() {
        if (sampling()) ++count;
    }

    void save(bool press, bool focused) {
        if (!press || !focused || done()) return;
        if (!started) fail("MISSING_F8");
        else if (count != total) fail("EARLY_F9");
        else confirmed = true;
    }

    const char* title() const {
        if (!started) return "READY - F8";
        if (count < warmup) return "WARMUP";
        if (count < total) return "RECORDING";
        return "READY TO SAVE - F9";
    }
};
} // namespace manual
