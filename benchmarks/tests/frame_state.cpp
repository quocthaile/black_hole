// Standalone state-machine test. No GLFW, OpenGL, renderer or input automation.
#ifdef NDEBUG
#error Compile this test with assertions enabled
#endif
#include "../common/frame/state.hpp"
#include <cassert>

int main() {
    manual::State run;
    assert(std::string(run.title()) == "READY - F8");
    run.completeFrame();
    assert(run.count == 0 && !run.sampling());
    assert(!run.start(true, false)); // no focus
    assert(!run.start(false, true)); // release/repeat
    assert(run.start(true, true));
    assert(std::string(run.title()) == "WARMUP");
    assert(!run.start(true, true));  // another press cannot restart a run
    for (int i = 0; i < manual::total; ++i) {
        assert(run.count == i);
        assert(run.recording() == (i >= manual::warmup));
        if (i == 60) assert(std::string(run.title()) == "RECORDING");
        run.completeFrame();
    }
    run.completeFrame();
    assert(run.count == 360 && !run.sampling() && !run.done());
    assert(std::string(run.title()) == "READY TO SAVE - F9");
    run.save(true, false);
    assert(!run.confirmed);
    run.save(false, true);
    assert(!run.confirmed);
    run.save(true, true);
    assert(run.confirmed && run.done() && run.failure.empty());

    manual::State early;
    early.start(true, true);
    early.completeFrame();
    early.save(true, true);
    assert(!early.confirmed && early.failure == "EARLY_F9");
    manual::State missing;
    missing.save(true, true);
    assert(!missing.confirmed && missing.failure == "MISSING_F8");
    manual::State aborted;
    aborted.start(true, true);
    aborted.fail("ESC");
    aborted.save(true, true);
    assert(!aborted.confirmed && aborted.failure == "ESC");

    manual::State lost;
    lost.start(true, true);
    lost.fail("FOCUS_LOST");
    lost.completeFrame();
    lost.fail("MISSING_F9");
    assert(lost.count == 0 && !lost.sampling() && lost.failure == "FOCUS_LOST");
}
