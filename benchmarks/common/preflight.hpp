#pragma once
// Shared GL checks and clock calibration. Include after Engine is defined.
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
#ifdef BLACK_HOLE_AF
    check(w == gpu_geodesic::windowWidth && h == gpu_geodesic::windowHeight &&
          fw == w && fh == h && integer(GL_DOUBLEBUFFER), "Framebuffer");
#else
    check(w == 800 && h == 600 && fw == w && fh == h && integer(GL_DOUBLEBUFFER), "Framebuffer");
#endif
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

} // namespace b1bench
