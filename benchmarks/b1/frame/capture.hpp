#pragma once
// Engine, Camera and scene objects are defined by the development host.
#include "../preflight.hpp"
#include "../gpu.hpp"
#include "archive.hpp"
#include "workload.hpp"

namespace manual {
using b1bench::Timer;
using b1bench::Tick;

inline long long utcMs() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
}

struct Profile {
    Timer::time_point start;
    Tick objects, grid, matrix, drawGrid, dispatch, quad, swap, poll;
    bool rebuilt;

    void begin() { start = Timer::now(); }
    Tick end() const { return b1bench::elapsed(start); }
    void gpuBegin(unsigned stage) { b1bench::stamp(stage, 0); begin(); }
    void gpuEnd(unsigned stage, Tick& cpu) {
        cpu = end();
        b1bench::stamp(stage, 1);
    }
};

struct Frame {
    Tick duration = 0;
    int width, height, fbWidth, fbHeight, computeWidth, computeHeight;
    int events = 0, horizontalMoves = 0;
    float azimuth, elevation, radius;
    bool gravity;
    Profile cpu;
    Totals work;
};

// Check the bytes uploaded for the linked shader once, before READY.
// The sampling loop never reads back a UBO.
template<class Block>
Block readUniformBlock(GLuint buffer) {
    Block result{};
    glBindBuffer(GL_UNIFORM_BUFFER, buffer);
    glGetBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(Block), &result);
    return result;
}

inline void inspectScene(Engine& engine) {
    engine.uploadCameraUBO(camera, nullptr);
    engine.uploadDiskUBO(nullptr);
    engine.uploadObjectsUBO(objects, nullptr);
    auto cam = readUniformBlock<gpu_geodesic::CameraBlock>(engine.cameraUBO);
    auto disk = readUniformBlock<gpu_geodesic::DiskBlock>(engine.diskUBO);
    auto scene = readUniformBlock<gpu_geodesic::ObjectsBlock>(engine.objectsUBO);
    auto& s = engine.settings;
    check(cam.h == s.h && cam.maxSteps == s.maxSteps && cam.captureRadius == s.captureRadius &&
          cam.escapeRadius == s.escapeRadius && !cam.traceMode && !cam.adaptiveEnabled &&
          !cam.earlyTerminationEnabled && !cam.lodEnabled && scene.counts.x == 2, "Shader controls");
    b1bench::info << std::setprecision(17)
                  << "shader_camera=" << cam.h << ',' << cam.maxSteps << ',' << cam.captureRadius
                  << ',' << cam.escapeRadius << ',' << cam.traceMode << ',' << cam.adaptiveEnabled
                  << ',' << cam.earlyTerminationEnabled << ',' << cam.lodEnabled
                  << "\nshader_projection=" << cam.tanHalfFov << ',' << cam.aspect
                  << "\nshader_spheres=" << scene.counts.x
                  << "\nshader_disk=" << disk.inner << ',' << disk.outer << '\n';
}

// All input and sample data remain in RAM until the user stops the session.
class Capture {
    Archive archive;
    Workload workload;
    std::vector<Frame> frames;
    b1bench::Sample queryFrame;
    std::string lastTitle;
    long long opened = 0, f8 = 0, f9 = 0, completed = 0;
    int firstInterval = -1, lastInterval = -1;
    int horizontalMoves = 0;
    GLenum glError = GL_NO_ERROR;
    int glfwError = 0;

    void windowStatus(GLFWwindow* window) {
        if (glfwWindowShouldClose(window)) b1bench::events |= 1;
        if (glfwGetWindowAttrib(window, GLFW_ICONIFIED)) b1bench::events |= 2;
        if (!glfwGetWindowAttrib(window, GLFW_FOCUSED)) b1bench::events |= 8;
        if (!glfwGetWindowAttrib(window, GLFW_VISIBLE)) b1bench::events |= 16;
        if (b1bench::events & 1) state.fail("WINDOW_CLOSED");
        if (b1bench::events & 2) state.fail("MINIMIZED");
        if (b1bench::events & 4) state.fail("RESIZE");
        if (b1bench::events & 8) state.fail("FOCUS_LOST");
        if (b1bench::events & 16) state.fail("HIDDEN");
        if (Gravity) state.fail("GRAVITY");
        if (!glError) glError = glGetError();
        if (!glfwError) glfwError = glfwGetError(nullptr);
        if (glError) state.fail("GL_ERROR");
        if (glfwError) state.fail("GLFW_ERROR");
    }

    void showTitle(GLFWwindow* window) {
        if (lastTitle == state.title()) return;
        lastTitle = state.title();
        std::string title = "BlackHole3D B2/A 000 | " + plan.mode + " | " + plan.scene + " | " + lastTitle;
        glfwSetWindowTitle(window, title.c_str());
    }

public:
    Plan plan;
    State state;
    bool enabled = false;
    bool countsWork() const { return plan.mode == "workload"; }

    void open(const fs::path& path) {
        plan = archive.open(path);
        enabled = true;
        frames.resize(total);
    }

    void interrupted(const char* reason) const {
        if (!enabled) return;
        try {
            archive.interrupted(reason);
        } catch (const std::exception& error) {
            std::cerr << "Unable to record failure: " << error.what() << '\n';
        }
    }

    void ready(Engine& e) {
        using namespace b1bench;
        const auto& s = e.settings;
        check(s.h == 1.0f/32 && s.maxSteps == 8192 && s.captureRadius == 1.0625f &&
              s.escapeRadius == 40 && !s.adaptiveEnabled && !s.earlyTerminationEnabled && !s.lodEnabled &&
              e.COMPUTE_WIDTH == 200 && e.COMPUTE_HEIGHT == 150 && !Gravity, "B2/A configuration");
        preflight(e);
        inspectScene(e);
        glBindTexture(GL_TEXTURE_2D, e.texture);
        GLint w = 0, h = 0;
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_WIDTH, &w);
        glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, &h);
        check(w == e.COMPUTE_WIDTH && h == e.COMPUTE_HEIGHT, "Compute texture");
        info << std::setprecision(17) << "capture_id=" << plan.capture << "\nscene=" << plan.scene
             << "\nmode=" << plan.mode << "\nconfiguration=" << BLACK_HOLE_CONFIG
             << "\nhost_sha256=" << BLACK_HOLE_HOST_SHA256 << "\nsteady=" << Timer::is_steady
             << "\ncompute=" << w << ',' << h << "\nfov_deg=" << fieldOfView
             << "\nmaxObjects=" << gpu_geodesic::maxObjects << "\nmaxSteps=" << s.maxSteps
             << "\nh=" << s.h << "\ncaptureRadius=" << s.captureRadius << "\nescapeRadius=" << s.escapeRadius
             << "\nadaptiveEnabled=" << s.adaptiveEnabled << "\nlodEnabled=" << s.lodEnabled
             << "\nearlyTerminationEnabled=" << s.earlyTerminationEnabled
             << "\nrs_m=" << SagA.r_s << "\nobjects=" << objects.size()
             << "\nazimuth=" << camera.azimuth << "\nelevation=" << camera.elevation
             << "\nradius=" << camera.radius << "\ngravity=" << Gravity << '\n';
#ifdef BLACK_HOLE_FRAME_ID
        // Keep configuration and source ID in one literal so prepare can
        // distinguish a misplaced Debug/RelWithDebInfo EXE before launch.
        info << "build_id=" << BLACK_HOLE_FRAME_ID << "\nmsvc=" << _MSC_FULL_VER
             << "\nimage=manual-frame-v1/" BLACK_HOLE_CONFIG "/" BLACK_HOLE_FRAME_ID "\n";
#endif
        for (size_t i = 0; i < objects.size(); ++i) {
            const auto& obj = objects[i];
            info << "object." << i << '=' << obj.isBlackHole << ',' << obj.mass;
            for (int j = 0; j < 4; ++j) info << ',' << obj.posRadius[j];
            for (int j = 0; j < 4; ++j) info << ',' << obj.color[j];
            info << '\n';
        }
        if (countsWork()) workload.allocate(w, h);
        checkGL("manual configuration");
        if (plan.mode == "profile") prepareQueries(true, total);
        checkGL("manual startup");
        std::cout << "B2/A h=" << s.h << " budget=" << s.maxSteps << " 800x600 compute=" << w << 'x' << h
                  << " FOV=" << fieldOfView << " gravity=" << Gravity << '\n';
        showTitle(e.window);
        opened = utcMs();
    }

    // The normal interactive callbacks remain in place outside manual mode.
    // Constrain the orbit to horizontal movement and ignore zoom/pan.
    void mouseButton(GLFWwindow* window, int button, int action, int mods) {
        if (button == GLFW_MOUSE_BUTTON_RIGHT && action == GLFW_PRESS) state.fail("GRAVITY");
        if (button == GLFW_MOUSE_BUTTON_LEFT && state.recording() && plan.scene == "camera")
            camera.processMouseButton(button, action, mods, window);
    }

    void mouseMove(double x) {
        if (!state.recording() || plan.scene != "camera" || !camera.dragging) return;
        const float previous = camera.azimuth;
        camera.processMouseMove(x, camera.lastY);
        if (camera.azimuth != previous) ++horizontalMoves;
    }

    void key(GLFWwindow* window, int key, int action) {
        if (action != GLFW_PRESS) return;
        bool focused = glfwGetWindowAttrib(window, GLFW_FOCUSED) != 0;
        if (key == GLFW_KEY_ESCAPE) state.fail("ESC");
        if (key == GLFW_KEY_G) state.fail("GRAVITY");
        if (key == GLFW_KEY_F8 && state.start(true, focused)) f8 = utcMs();
        if (key == GLFW_KEY_F9 && focused && !state.done()) {
            f9 = utcMs();
            state.save(true, focused);
        }
    }

    // Called before glClearColor, outside the timed interval. Record the
    // camera used for dispatch, not the next one updated during pollEvents.
    Frame* begin(const Engine& e) {
        if (!state.sampling()) return nullptr;
        if (state.count == 0) {
            if (countsWork()) {
                GLint location = glGetUniformLocation(e.computeProgram, "recordWorkload");
                check(location >= 0, "Missing workload control");
                glProgramUniform1i(e.computeProgram, location, GL_TRUE);
            }
            b1bench::calibrate(b1bench::before);
        }
        auto& frame = frames[state.count];
        glfwGetWindowSize(e.window, &frame.width, &frame.height);
        glfwGetFramebufferSize(e.window, &frame.fbWidth, &frame.fbHeight);
        if (frame.width != 800 || frame.height != 600 || frame.fbWidth != 800 || frame.fbHeight != 600)
            b1bench::events |= 4;
        frame.computeWidth = e.COMPUTE_WIDTH;
        frame.computeHeight = e.COMPUTE_HEIGHT;
        frame.azimuth = camera.azimuth;
        frame.elevation = camera.elevation;
        frame.radius = camera.radius;
        frame.gravity = Gravity;
        frame.horizontalMoves = horizontalMoves;
        if (countsWork()) workload.clear();
        if (plan.mode == "profile") {
            queryFrame.id = state.count;
            b1bench::current = &queryFrame;
        }
        return &frame;
    }

    void after(GLFWwindow* window, Frame* frame) {
        using namespace b1bench;
        if (frame) {
            const int i = state.count;
            if (!i && getInterval) firstInterval = getInterval();
            if (countsWork()) frame->work = workload.read();
            if (plan.mode == "profile" && i >= 8) collect(i - 8, i);
            frame->events = events;
            state.completeFrame();
            if (state.count == total) {
                completed = utcMs();
                if (getInterval) lastInterval = getInterval();
                calibrate(b1bench::after);
            }
        }
        windowStatus(window);
        if (!state.done()) showTitle(window);
    }

    // Serialize after F9 or cancellation only. Preserve partial evidence with
    // an explicit reason, including a session closed before the first F8.
    int finish(GLFWwindow* window) {
        using namespace b1bench;
        windowStatus(window);
        if (!state.done()) state.fail("MISSING_F9");
        Files files;
        files["opened.txt"] = "INCOMPLETE until signed index\n" + plan.capture + "\n";
        for (const auto& [name, source] : sources) files["loaded/" + name] = source;
        std::ostringstream samples, clock, queries, actions;
        samples << "frame,warmup,width,height,fb_width,fb_height,compute_width,compute_height,"
                   "azimuth,elevation,radius,horizontal_moves,gravity,event_flags";
        if (plan.mode == "timing") samples << ",frame_ns";
        if (plan.mode == "profile")
            samples << ",objects_ns,grid_ns,matrix_ns,draw_grid_ns,dispatch_cpu_ns,quad_cpu_ns,swap_ns,poll_ns,rebuilt";
        if (countsWork()) samples << ",P,M,accepted,rejected,rhs,sphere_tests,errors,budget";
        samples << '\n' << std::setprecision(17);
        int changed = 0;
        for (int i = 0; i < state.count; ++i) {
            const auto& f = frames[i];
            if (i >= warmup && f.azimuth != frames[i-1].azimuth) ++changed;
            samples << i << ',' << (i < warmup) << ',' << f.width << ',' << f.height << ',' << f.fbWidth
                    << ',' << f.fbHeight << ',' << f.computeWidth << ',' << f.computeHeight << ','
                    << f.azimuth << ',' << f.elevation << ',' << f.radius << ',' << f.horizontalMoves
                    << ',' << f.gravity << ',' << f.events;
            if (plan.mode == "timing") samples << ',' << f.duration;
            if (plan.mode == "profile") {
                const auto& c = f.cpu;
                samples << ',' << c.objects << ',' << c.grid << ',' << c.matrix << ',' << c.drawGrid
                        << ',' << c.dispatch << ',' << c.quad << ',' << c.swap << ',' << c.poll << ',' << c.rebuilt;
            }
            if (countsWork()) {
                const auto& w = f.work;
                samples << ',' << w.rays << ',' << w.spheres << ',' << w.accepted << ',' << w.rejected
                        << ',' << w.rhs << ',' << w.sphereTests << ',' << w.errors << ',' << w.budget;
            }
            samples << '\n';
        }
        if (state.confirmed && plan.scene == "camera" && !changed) state.fail("NO_CAMERA_MOTION");
        files["frames.csv"] = samples.str();
        if (plan.mode == "profile") {
            writeQueries(state.count, queries);
            files["queries.csv"] = queries.str();
        }
        clock << "before,after\n";
        if (completed)
            for (size_t i = 0; i < before.size(); ++i) clock << before[i] << ',' << b1bench::after[i] << '\n';
        files["clock.csv"] = clock.str();
        actions << "event,utc_ms,frame_count\nREADY," << opened << ",0\n";
        if (f8) actions << "F8," << f8 << ",0\n";
        if (completed) actions << "READY_TO_SAVE," << completed << ',' << total << '\n';
        if (f9) actions << "F9," << f9 << ',' << state.count << '\n';
        actions << "END," << utcMs() << ',' << state.count << '\n';
        files["events.csv"] = actions.str();
        windowStatus(window);
        info << "changed_frames=" << changed << "\nevent_flags=" << events
             << "\nswap_first=" << firstInterval << "\nswap_last=" << lastInterval
             << "\nglfw_error=" << glfwError << "\ngl_error=" << glError << '\n';
        files["startup.txt"] = info.str();
        archive.finish(state, files);
        if (!state.failure.empty()) std::cerr << "INCOMPLETE " << state.failure << '\n';
        return state.failure.empty() ? 0 : 2;
    }
};

inline Capture capture;
} // namespace manual
