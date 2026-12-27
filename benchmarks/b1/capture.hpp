#pragma once
#include "replay.hpp"

namespace b1bench {
GLint integer(GLenum name) {
    GLint value = 0;
    glGetIntegerv(name, &value);
    return value;
}
} // namespace b1bench
#ifdef B1_VALIDATION
#include "readback.hpp"
#endif

namespace b1bench {
int events = 0;
using GetInterval = int (APIENTRY*)();
GetInterval getInterval = nullptr;
std::array<Tick, B1_CALIBRATION> before{}, after{};

void calibrate(std::array<Tick, B1_CALIBRATION>& values) {
    for (auto& value : values) {
        auto first = Timer::now();
        auto last = Timer::now();
        value = ns(last - first);
    }
}

void checkGL(const char* where) {
    GLenum error = glGetError();
    check(error == GL_NO_ERROR, std::string(where) + " GL error " + std::to_string(error));
}

// Query the linked program. Unused std140 fields can affect the block size
// reported by a driver even when the shader never evaluates them.
void inspectBlocks(GLuint program) {
    GLint old = integer(GL_UNIFORM_BUFFER_BINDING);
    GLint count = 0;
    glGetProgramiv(program, GL_ACTIVE_UNIFORM_BLOCKS, &count);
    check(count == 3, "Unexpected UBO count");
    for (int block = 0; block < count; ++block) {
        GLint required, binding, buffer, allocated, members;
        glGetActiveUniformBlockiv(program, block, GL_UNIFORM_BLOCK_BINDING, &binding);
        glGetActiveUniformBlockiv(program, block, GL_UNIFORM_BLOCK_DATA_SIZE, &required);
        glGetIntegeri_v(GL_UNIFORM_BUFFER_BINDING, binding, &buffer);
        glBindBuffer(GL_UNIFORM_BUFFER, buffer);
        glGetBufferParameteriv(GL_UNIFORM_BUFFER, GL_BUFFER_SIZE, &allocated);
        info << "ubo" << binding << '=' << required << ',' << allocated << '\n';
        glGetActiveUniformBlockiv(program, block, GL_UNIFORM_BLOCK_ACTIVE_UNIFORMS, &members);
        std::vector<GLint> indices(members);
        glGetActiveUniformBlockiv(program, block, GL_UNIFORM_BLOCK_ACTIVE_UNIFORM_INDICES, indices.data());
        for (GLuint index : indices) {
            char name[256]{};
            GLint offset, stride;
            glGetActiveUniformName(program, index, sizeof(name), nullptr, name);
            glGetActiveUniformsiv(program, 1, &index, GL_UNIFORM_OFFSET, &offset);
            glGetActiveUniformsiv(program, 1, &index, GL_UNIFORM_ARRAY_STRIDE, &stride);
            info << "layout." << name << '=' << offset << ',' << stride << '\n';
        }
    }
    glBindBuffer(GL_UNIFORM_BUFFER, old);
}

void preflight(const Engine& e) {
    auto window = e.window;
    check(glfwGetCurrentContext() == window && GLEW_VERSION_4_3 &&
          glfwGetWindowAttrib(window, GLFW_OPENGL_PROFILE) == GLFW_OPENGL_CORE_PROFILE, "GL context");
    checkGL("constructor");
    int w, h, fw, fh, viewport[4]{}, local[3]{};
    glfwGetWindowSize(window, &w, &h);
    glfwGetFramebufferSize(window, &fw, &fh);
    glGetIntegerv(GL_VIEWPORT, viewport);
    glGetProgramiv(e.computeProgram, GL_COMPUTE_WORK_GROUP_SIZE, local);
    info << "window=" << w << ',' << h << "\nframebuffer=" << fw << ',' << fh
         << "\nviewport=" << viewport[0] << ',' << viewport[1] << ',' << viewport[2] << ',' << viewport[3]
         << "\nlocal_size=" << local[0] << ',' << local[1] << ',' << local[2]
         << "\ngl_vendor=" << glGetString(GL_VENDOR) << "\ngl_renderer=" << glGetString(GL_RENDERER)
         << "\ngl_version=" << glGetString(GL_VERSION) << "\nglsl_version=" << glGetString(GL_SHADING_LANGUAGE_VERSION)
         << "\nstride=" << sizeof(glm::vec3) << "\nsamples=" << integer(GL_SAMPLES)
         << "\ndouble_buffer=" << integer(GL_DOUBLEBUFFER) << '\n';
    for (GLenum key : {GL_FRAMEBUFFER_ATTACHMENT_RED_SIZE, GL_FRAMEBUFFER_ATTACHMENT_GREEN_SIZE,
                       GL_FRAMEBUFFER_ATTACHMENT_BLUE_SIZE, GL_FRAMEBUFFER_ATTACHMENT_ALPHA_SIZE,
                       GL_FRAMEBUFFER_ATTACHMENT_DEPTH_SIZE}) {
        GLint bits = 0;
        GLenum attachment = key == GL_FRAMEBUFFER_ATTACHMENT_DEPTH_SIZE ? GL_DEPTH : GL_BACK_LEFT;
        glGetFramebufferAttachmentParameteriv(GL_FRAMEBUFFER, attachment, key, &bits);
        info << "pixel." << key << '=' << bits << '\n';
    }
    check(w == 800 && h == 600 && fw == w && fh == h && integer(GL_DOUBLEBUFFER), "Framebuffer");
    check(!viewport[0] && !viewport[1] && viewport[2] == w && viewport[3] == h, "Initial viewport");
    check(local[0] == 16 && local[1] == 16 && local[2] == 1, "Workgroup");
    inspectBlocks(e.computeProgram);
    checkGL("preflight");

    glfwSwapInterval(0);
    if (glfwExtensionSupported("WGL_EXT_swap_control"))
        getInterval = reinterpret_cast<GetInterval>(glfwGetProcAddress("wglGetSwapIntervalEXT"));
    info << "swap_requested=0\nswap_error=" << glfwGetError(nullptr) << '\n';
    // Record transient changes even if a second event restores the window.
    glfwSetWindowCloseCallback(window, [](GLFWwindow*) { events |= 1; });
    glfwSetWindowIconifyCallback(window, [](GLFWwindow*, int minimized) { if (minimized) events |= 2; });
    glfwSetFramebufferSizeCallback(window, [](GLFWwindow*, int, int) { events |= 4; });
    glfwSetWindowSizeCallback(window, [](GLFWwindow*, int, int) { events |= 4; });
    glfwSetWindowFocusCallback(window, [](GLFWwindow*, int focus) { if (!focus) events |= 8; });
    if (!glfwGetWindowAttrib(window, GLFW_FOCUSED)) events |= 8;
    if (!glfwGetWindowAttrib(window, GLFW_VISIBLE)) events |= 16;
}

void begin(int argc, char** argv, const Engine& e) {
    std::map<std::string, std::string> args;
    for (int i = 1; i < argc; i += 2) {
        check(i + 1 < argc && !args.contains(argv[i]), "Invalid or duplicate argument");
        args[argv[i]] = argv[i+1];
    }
    out = args.at("--out");
    scene = args.at("--scene");
    check(out.is_absolute() && fs::path(args.at("--input")).is_absolute(), "Expected absolute paths");
    check(!args.at("--run-id").empty(), "Missing run id");
#ifdef B1_VALIDATION
    check(scene == "diagnostic" || scene == "original", "Validation suite");
#else
    check(scene == "static" || scene == "camera" || scene == "mass10" ||
          scene == "mass50" || scene == "mass100", "Timing scene");
#endif
    fs::create_directories(out / "loaded");
    load(args.at("--input"));
    info << "target=" << B1_TARGET << "\nbuild_id=" << B1_BUILD_ID
         << "\nrun_id=" << args.at("--run-id") << "\nscene=" << scene
         << "\nlookup_startup=" << startupLookups << "\nperiod=" << Timer::period::num
         << ',' << Timer::period::den << "\nsteady=" << Timer::is_steady << '\n';
#ifdef _MSC_VER
    info << "msvc=" << _MSC_FULL_VER << '\n';
#endif
    for (auto& [stage, source] : sources) {
        std::ofstream file(out / "loaded" / stage, std::ios::binary);
        file << source;
        check(file.good(), "Shader evidence");
        info << "compile." << stage << '=' << compilation.at(stage) << '\n';
    }
    for (auto& [program, ok] : linkage) info << "link." << program << '=' << ok << '\n';
    preflight(e);
    // Keep startup evidence even if the render loop fails or is interrupted.
    std::ofstream(out / "preflight.txt") << info.str();
#ifdef B1_PROFILE
    std::string gpu = args.contains("--gpu") ? args.at("--gpu") : "off";
    check(gpu == "off" || gpu == "on", "Expected --gpu off|on");
    info << "gpu=" << gpu << '\n';
    if (startupLookups) info << "lookup_ns=" << startupNs << '\n';
    prepareQueries(gpu == "on", static_cast<unsigned>(states.size()));
#else
    check(!args.contains("--gpu"), "GPU queries require profile");
#endif
#ifndef B1_VALIDATION
    calibrate(before);
#endif
}

void afterFrame(unsigned frame, const Engine& e) {
    if (frame == 0) info << "swap_first=" << (getInterval ? getInterval() : -1) << '\n';
    current->events = events;
    if (glfwWindowShouldClose(e.window)) throw std::runtime_error("Window closed");
#ifdef B1_PROFILE
    if (frame >= 8) collect(frame - 8, frame);
#endif
#ifdef B1_VALIDATION
    checkGL("validation");
#endif
}

void flush(const Engine& e) {
#ifndef B1_VALIDATION
    calibrate(after);
    std::ofstream calibration(out / "clock.csv");
    calibration << "before,after\n";
    for (size_t i = 0; i < before.size(); ++i) calibration << before[i] << ',' << after[i] << '\n';
    check(calibration.good(), "clock.csv");
#endif
    info << "swap_last=" << (getInterval ? getInterval() : -1)
         << "\nglfw_error=" << glfwGetError(nullptr) << '\n';
#ifdef B1_PROFILE
    finishQueries(static_cast<int>(states.size()));
#endif
    checkGL("end");
    std::ofstream startup(out / "startup.txt");
    startup << info.str();
    std::ofstream file(out / "samples.csv");
    file << "frame,record_id,event_flags,frame_ns,grid_ns,rebuilt";
#ifdef B1_TRACE
    file << ",rebuild,init_calls,changed_calls,early_return,vbo_calls,ebo_calls,vbo_bytes,ebo_bytes"
            ",lookup_delta,lookup_cumulative,uniform_updates";
#endif
#ifdef B1_PROFILE
    file << ",objects_ns,init_grid_ns,changed_ns,vbo_ns,ebo_ns,matrix_ns,lookup_ns,"
            "draw_grid_ns,dispatch_cpu_ns,quad_cpu_ns,swap_ns,poll_ns";
#endif
    file << '\n';
    int cumulative = startupLookups;
    unsigned frame = 0;
    for (const auto& s : samples) {
        file << frame++ << ',' << s.id << ',' << s.events << ',' << s.frame_ns << ',';
#ifdef B1_FRAME_ONLY
        file << ',';
#elif defined(B1_TIMING)
        file << s.grid_ns << ',' << s.rebuilt;
#else
        cumulative += s.lookup_delta;
        file << s.grid_ns << ',' << (s.vbo_calls > 0) << ',' << s.rebuild << ',' << s.init_calls
             << ',' << s.changed_calls << ',' << s.early_return << ',' << s.vbo_calls << ',' << s.ebo_calls
             << ',' << s.vbo_bytes << ',' << s.ebo_bytes << ',' << s.lookup_delta << ',' << cumulative
             << ',' << s.uniform_updates;
#endif
#ifdef B1_PROFILE
        file << ',' << s.objects_ns << ',';
        if (s.init_calls) file << s.init_grid_ns;
        file << ',';
        if (s.changed_calls) file << s.changed_ns;
        file << ',';
        if (s.vbo_calls) file << s.vbo_ns;
        file << ',';
        if (s.ebo_calls) file << s.ebo_ns;
        file << ',' << s.matrix_ns << ',';
        if (s.lookup_delta) file << s.lookup_ns;
        file << ',' << s.draw_grid_ns << ',' << s.dispatch_cpu_ns << ',' << s.quad_cpu_ns
             << ',' << s.swap_ns << ',' << s.poll_ns;
#endif
        file << '\n';
    }
    check(file.good() && startup.good(), "Collector output");
}
} // namespace b1bench
