#include <GL/glew.h>
#include <GLFW/glfw3.h>
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdlib>
#include <glm/glm.hpp>
#include <glm/gtc/matrix_transform.hpp>
#include <glm/gtc/type_ptr.hpp>
#include <iostream>
#include <vector>
#define _USE_MATH_DEFINES
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <iomanip>
#include <sstream>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
using Clock = std::chrono::high_resolution_clock;
#include "development_settings.hpp"
#include "startup.hpp"
#include "gpu.hpp"
#ifndef B1_CALIBRATION
#define B1_CALIBRATION 10000
#endif
constexpr float fieldOfView = gpu_geodesic::fovDegrees;

// The CPU scene uses meters, kilograms and seconds.
double lastPrintTime = 0.0;
int framesCount = 0;
double c = 299792458.0;
double G = 6.67430e-11;
bool Gravity = false;

struct Camera
{
    glm::vec3 target = glm::vec3(0.0f, 0.0f, 0.0f); // Fixed orbit center in meters.
    float radius = gpu_geodesic::cameraRadius;
    float minRadius = 1e10f;
    float maxRadius = 1e12f;

    float azimuth = gpu_geodesic::cameraAzimuth;
    float elevation = gpu_geodesic::cameraElevation;

    float orbitSpeed = 0.01f;
    float panSpeed = 0.01f;
    double zoomSpeed = 25e9f;

    bool dragging = false;
    bool panning = false;
    double lastX = 0.0;
    double lastY = 0.0;

    // Orbit angles are in radians. Elevation is measured from +Y, azimuth in the X-Z plane.
    glm::vec3 position() const
    {
        float clampedElevation = glm::clamp(elevation, 0.01f, float(M_PI) - 0.01f);
        // cos(float(pi/2)) is slightly negative. Preserve the exact equatorial
        // launch so upward rays do not immediately re-enter the thin disk.
        float y;
        if (clampedElevation == float(M_PI / 2.0))
        {
            y = 0.0f;
        }
        else
        {
            y = radius * std::cos(clampedElevation);
        }

        return glm::vec3(radius * std::sin(clampedElevation) * std::cos(azimuth), y,
                         radius * std::sin(clampedElevation) * std::sin(azimuth));
    }

    // Keep the target at the black hole center after each input update.
    void update()
    {
        target = glm::vec3(0.0f, 0.0f, 0.0f);
    }

    // Convert cursor displacement into orbit angles, then remember the cursor position.
    void processMouseMove(double x, double y)
    {
        float dx = float(x - lastX);
        float dy = float(y - lastY);

        if (dragging && panning)
        {
            // Panning is disabled so the orbit center stays fixed.
        }
        else if (dragging && !panning)
        {
            // Both left and middle drag start an orbit.
            azimuth += dx * orbitSpeed;
            elevation -= dy * orbitSpeed;
            elevation = glm::clamp(elevation, 0.01f, float(M_PI) - 0.01f);
        }

        lastX = x;
        lastY = y;
        update();
    }

    // Handle orbit dragging and the original right-button gravity toggle.
    void processMouseButton(int button, int action, int mods, GLFWwindow* win)
    {
        if (button == GLFW_MOUSE_BUTTON_LEFT || button == GLFW_MOUSE_BUTTON_MIDDLE)
        {
            if (action == GLFW_PRESS)
            {
                dragging = true;
                // Disable panning so camera always orbits center
                panning = false;
                glfwGetCursorPos(win, &lastX, &lastY);
            }
            else if (action == GLFW_RELEASE)
            {
                dragging = false;
                panning = false;
            }
        }
        if (button == GLFW_MOUSE_BUTTON_RIGHT)
        {
            if (action == GLFW_PRESS)
            {
                Gravity = true;
            }
            else if (action == GLFW_RELEASE)
            {
                Gravity = false;
            }
        }
    }

    // Clamp zoom to the capture radius set in main. Horizontal scrolling is ignored.
    void processScroll(double xoffset, double yoffset)
    {
        radius -= yoffset * zoomSpeed;
        radius = glm::clamp(radius, minRadius, maxRadius);
        update();
    }

    // G toggles scene gravity without changing the ray equations.
    void processKey(int key, int scancode, int action, int mods)
    {
        if (action == GLFW_PRESS && key == GLFW_KEY_G)
        {
            Gravity = !Gravity;
            std::cout << "[INFO] Gravity turned " << (Gravity ? "ON" : "OFF") << std::endl;
        }
    }
};

Camera camera;

struct BlackHole
{
    glm::vec3 position;
    double mass;
    double radius;
    double r_s;

    // Compute the Schwarzschild radius from the original SI mass and constants.
    BlackHole(glm::vec3 pos, float m) : position(pos), mass(m)
    {
        r_s = 2.0 * G * mass / (c * c);
    }

    // Return whether the supplied Cartesian point lies inside the horizon sphere.
    bool Intercept(float px, float py, float pz) const
    {
        double dx = double(px) - double(position.x);
        double dy = double(py) - double(position.y);
        double dz = double(pz) - double(position.z);
        double dist2 = dx * dx + dy * dy + dz * dz;
        return dist2 < r_s * r_s;
    }
};

BlackHole SagA(glm::vec3(0.0f, 0.0f, 0.0f), 8.54e36); // Sagittarius A black hole

struct ObjectData
{
    glm::vec4 posRadius; // xyz = position, w = radius
    glm::vec4 color;     // RGB and the alpha used by sphere shading
    float mass;
    bool isBlackHole = false;
    glm::vec3 velocity = glm::vec3(0.0f, 0.0f, 0.0f); // Initial velocity
};

std::vector<ObjectData> objects = {
    {glm::vec4(4e11f, 0.0f, 0.0f, 4e10f), glm::vec4(1, 1, 0, 1), 1.98892e30},
    {glm::vec4(0.0f, 0.0f, 4e11f, 4e10f), glm::vec4(1, 0, 0, 1), 1.98892e30},
    {glm::vec4(0.0f, 0.0f, 0.0f, SagA.r_s), glm::vec4(0, 0, 0, 1), static_cast<float>(SagA.mass),
     true},
};

namespace gpu_geodesic
{
    // The scripted path is evaluated by frame index, never by wall time or mouse speed.
    // The two rotations are exact multiples of 1/128 radian, so the return is exact.
    void applyPath(Camera& cam, int frame)
    {
        const int outbound = std::clamp(frame - outboundStart, 0, pathSteps);
        const int inbound = std::clamp(frame - inboundStart, 0, pathSteps);
        cam.azimuth = cameraAzimuth + float(outbound - inbound) / pathDivisor;
    }

    // Mirror Camera, Disk and Objects at std140 bindings 1, 2 and 3.
    // Use 32-bit flags and explicit padding. Mass stays on the CPU for the scene and grid.
    struct CameraBlock
    {
        glm::vec4 pos;
        glm::vec4 right;
        glm::vec4 up;
        glm::vec4 forward;
        float tanHalfFov;
        float aspect;
        float h;
        int maxSteps;
        float captureRadius;
        float escapeRadius;
        int traceMode;
        float endLambda;
        int adaptiveEnabled;
        int earlyTerminationEnabled;
        int lodEnabled;
        int maxAttempts;
        glm::vec4 tolerances; // Absolute, relative, minimum h, maximum h.
        glm::vec4 controller; // Safety, shrink/growth limits, directed checkpoint spacing.
    };

    struct DiskBlock
    {
        float inner;
        float outer;
        float padding[2];
    };

    struct ObjectsBlock
    {
        glm::ivec4 counts;
        // The std140 arrays stay fixed even when a session uses a smaller object limit.
        static constexpr int capacity = 16;
        glm::vec4 posRadius[capacity];
        glm::vec4 color[capacity];
    };

    // History at binding 4 uses this std430 stride. Trials at binding 6 uses one vec4 per row.
    struct TraceRecord
    {
        glm::vec4 q;
        glm::vec4 dq;
        glm::vec4 color;
        glm::vec4 times;
        glm::ivec4 counts;
        glm::ivec4 status;
    };

    static_assert(sizeof(CameraBlock) == 144 && offsetof(CameraBlock, right) == 16);
    static_assert(offsetof(CameraBlock, up) == 32 && offsetof(CameraBlock, forward) == 48);
    static_assert(offsetof(CameraBlock, tanHalfFov) == 64 && offsetof(CameraBlock, maxSteps) == 76);
    static_assert(offsetof(CameraBlock, captureRadius) == 80 &&
                  offsetof(CameraBlock, traceMode) == 88);
    static_assert(offsetof(CameraBlock, maxAttempts) == 108 &&
                  offsetof(CameraBlock, tolerances) == 112);
    static_assert(offsetof(CameraBlock, controller) == 128);
    static_assert(sizeof(DiskBlock) == 16 && offsetof(DiskBlock, outer) == 4);
    static_assert(sizeof(ObjectsBlock) == 528 && offsetof(ObjectsBlock, posRadius) == 16);
    static_assert(offsetof(ObjectsBlock, color) == 272 && sizeof(glm::vec4) == 16);
    static_assert(sizeof(TraceRecord) == 96 && offsetof(TraceRecord, status) == 80);

    static_assert(sizeof(int) == 4 && sizeof(float) == 4 && sizeof(glm::ivec4) == 16);
    static_assert(offsetof(CameraBlock, adaptiveEnabled) == 96 &&
                  offsetof(CameraBlock, lodEnabled) == 104);

    // UBO arrays report their own stride. Fields of records[] report the outer SSBO stride.
    void checkMember(GLuint program, const char* name, GLint offset, GLint type, GLint stride = 0,
                     GLenum interfaceType = GL_UNIFORM)
    {
        GLuint index = glGetProgramResourceIndex(program, interfaceType, name);
        const GLenum properties[] = {
            GL_OFFSET,
            GL_TYPE,
            interfaceType == GL_UNIFORM ? GLenum(GL_ARRAY_STRIDE)
                                         : GLenum(GL_TOP_LEVEL_ARRAY_STRIDE)
        };
        GLint values[3]{};
        if (index != GL_INVALID_INDEX)
        {
            glGetProgramResourceiv(program, interfaceType, index, 3, properties, 3, nullptr,
                                   values);
        }
        if (index == GL_INVALID_INDEX || values[0] != offset || values[1] != type ||
            values[2] != stride)
        {
            throw std::runtime_error(std::string("Unexpected shader layout for ") + name);
        }
    }

    // Reject a mismatched host interface immediately after linking the staged shader.
    void checkLayout(GLuint program)
    {
        checkMember(program, "Camera.camPos", offsetof(CameraBlock, pos), GL_FLOAT_VEC4);
        checkMember(program, "Camera.camRight", offsetof(CameraBlock, right), GL_FLOAT_VEC4);
        checkMember(program, "Camera.camUp", offsetof(CameraBlock, up), GL_FLOAT_VEC4);
        checkMember(program, "Camera.camForward", offsetof(CameraBlock, forward), GL_FLOAT_VEC4);
        checkMember(program, "Camera.tanHalfFov", offsetof(CameraBlock, tanHalfFov), GL_FLOAT);
        checkMember(program, "Camera.aspect", offsetof(CameraBlock, aspect), GL_FLOAT);
        checkMember(program, "Camera.h", offsetof(CameraBlock, h), GL_FLOAT);
        checkMember(program, "Camera.maxSteps", offsetof(CameraBlock, maxSteps), GL_INT);
        checkMember(program, "Camera.captureRadius", offsetof(CameraBlock, captureRadius),
                    GL_FLOAT);
        checkMember(program, "Camera.escapeRadius", offsetof(CameraBlock, escapeRadius), GL_FLOAT);
        checkMember(program, "Camera.traceMode", offsetof(CameraBlock, traceMode), GL_INT);
        checkMember(program, "Camera.endLambda", offsetof(CameraBlock, endLambda), GL_FLOAT);
        checkMember(program, "Camera.adaptiveEnabled", offsetof(CameraBlock, adaptiveEnabled),
                    GL_INT);
        checkMember(program, "Camera.earlyTerminationEnabled",
                    offsetof(CameraBlock, earlyTerminationEnabled), GL_INT);
        checkMember(program, "Camera.lodEnabled", offsetof(CameraBlock, lodEnabled), GL_INT);
        checkMember(program, "Camera.maxAttempts", offsetof(CameraBlock, maxAttempts), GL_INT);
        checkMember(program, "Camera.tolerances", offsetof(CameraBlock, tolerances), GL_FLOAT_VEC4);
        checkMember(program, "Camera.controller", offsetof(CameraBlock, controller), GL_FLOAT_VEC4);
        checkMember(program, "disk_r1", offsetof(DiskBlock, inner), GL_FLOAT);
        checkMember(program, "disk_r2", offsetof(DiskBlock, outer), GL_FLOAT);
        checkMember(program, "counts", offsetof(ObjectsBlock, counts), GL_INT_VEC4);
        checkMember(program, "objPosRadius[0]", offsetof(ObjectsBlock, posRadius), GL_FLOAT_VEC4,
                    sizeof(glm::vec4));
        checkMember(program, "objColor[0]", offsetof(ObjectsBlock, color), GL_FLOAT_VEC4,
                    sizeof(glm::vec4));

        GLuint block = glGetProgramResourceIndex(program, GL_SHADER_STORAGE_BLOCK, "History");
        const GLenum prop = GL_BUFFER_BINDING;
        GLint binding = -1;
        if (block != GL_INVALID_INDEX)
        {
            glGetProgramResourceiv(program, GL_SHADER_STORAGE_BLOCK, block, 1, &prop, 1, nullptr,
                                   &binding);
        }
        if (binding != 4)
        {
            throw std::runtime_error("Unexpected History binding");
        }

        checkMember(program, "records[0].q", offsetof(TraceRecord, q), GL_FLOAT_VEC4,
                    sizeof(TraceRecord), GL_BUFFER_VARIABLE);
        checkMember(program, "records[0].dq", offsetof(TraceRecord, dq), GL_FLOAT_VEC4,
                    sizeof(TraceRecord), GL_BUFFER_VARIABLE);
        checkMember(program, "records[0].color", offsetof(TraceRecord, color), GL_FLOAT_VEC4,
                    sizeof(TraceRecord), GL_BUFFER_VARIABLE);
        checkMember(program, "records[0].times", offsetof(TraceRecord, times), GL_FLOAT_VEC4,
                    sizeof(TraceRecord), GL_BUFFER_VARIABLE);
        checkMember(program, "records[0].counts", offsetof(TraceRecord, counts), GL_INT_VEC4,
                    sizeof(TraceRecord), GL_BUFFER_VARIABLE);
        checkMember(program, "records[0].status", offsetof(TraceRecord, status), GL_INT_VEC4,
                    sizeof(TraceRecord), GL_BUFFER_VARIABLE);
    }

    // Validate the linked block before allocating and binding its host-sized buffer.
    void createBlock(GLuint program, const char* name, GLuint binding, GLint size, GLuint& buffer)
    {
        GLuint index = glGetUniformBlockIndex(program, name);
        if (index == GL_INVALID_INDEX)
        {
            throw std::runtime_error(std::string("Missing UBO ") + name);
        }

        GLint actualSize = 0;
        GLint actualBinding = 0;
        glGetActiveUniformBlockiv(program, index, GL_UNIFORM_BLOCK_DATA_SIZE, &actualSize);
        glGetActiveUniformBlockiv(program, index, GL_UNIFORM_BLOCK_BINDING, &actualBinding);
        if (actualSize != size || actualBinding != static_cast<GLint>(binding))
        {
            throw std::runtime_error(std::string("Unexpected UBO layout for ") + name);
        }

        glGenBuffers(1, &buffer);
        glBindBuffer(GL_UNIFORM_BUFFER, buffer);
        glBufferData(GL_UNIFORM_BUFFER, size, nullptr, GL_DYNAMIC_DRAW);
        glBindBufferBase(GL_UNIFORM_BUFFER, binding, buffer);
        std::cout << name << " binding " << binding << ", " << size << " bytes\n";
    }

    struct TraceCase
    {
        std::string name;
        Settings settings;
        float endLambda = 0;
        glm::vec3 origin{};
        glm::vec3 direction{};
        DiskBlock disk{};
        ObjectsBlock objects{};
    };

    // Directed traces take normalized lengths and explicit endpoints. The target
    // and the step budget are independent so budget exhaustion cannot become END.
    TraceCase readCase(const std::string& line, const Settings& defaults)
    {
        TraceCase test{};
        test.settings = defaults;
        std::istringstream input(line);
        int count;
        input >> test.name >> test.settings.h >> test.endLambda
              >> test.origin.x >> test.origin.y >> test.origin.z
              >> test.direction.x >> test.direction.y >> test.direction.z
              >> test.disk.inner >> test.disk.outer >> count;
        if (!input ||
            test.name.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_") !=
                std::string::npos ||
            !(test.settings.h > 0 && test.endLambda > 0 && test.disk.inner >= 0 &&
              test.disk.outer >= test.disk.inner) ||
            count < 0 || count > maxObjects)
        {
            throw std::runtime_error("Invalid trace settings or sphere count");
        }
        if (test.settings.adaptiveEnabled)
        {
            const glm::vec4& bounds = test.settings.tolerances;
            if (test.settings.h < bounds.z || test.settings.h > bounds.w)
            {
                throw std::runtime_error("Initial h outside adaptive limits");
            }

            // Only the three specified orbits have intermediate checkpoints.
            if (test.name == "radial" || test.name == "circle")
            {
                test.settings.controller.w = 1.0f / 32.0f;
            }
            if (test.name == "inclined")
            {
                test.settings.controller.w = 0.5f;
            }
        }
        else
        {
            const double steps = double(test.endLambda) / test.settings.h;
            if (!std::isfinite(steps) || steps != std::floor(steps))
            {
                throw std::runtime_error("Trace endpoint must be on the fixed grid");
            }
            test.settings.maxSteps = static_cast<int>(std::min(steps, double(defaults.maxSteps)));
        }

        test.objects.counts.x = count;
        for (int i = 0; i < count; ++i)
        {
            glm::vec4& sphere = test.objects.posRadius[i];
            input >> sphere.x >> sphere.y >> sphere.z >> sphere.w;
            if (!input || !(sphere.w > 0))
            {
                throw std::runtime_error("Invalid trace sphere");
            }
            test.objects.color[i] = glm::vec4(1, 1, 1, 1);
        }

        std::string extra;
        if (input >> extra)
        {
            throw std::runtime_error("Unexpected trace data");
        }
        return test;
    }

    // Both SSBOs have one row for the initial state and one for every trial.
    // A rejected row repeats the accepted state. Read actual RHS counts from the GPU.
    // The buffer update barrier makes the two shader writes visible to glGetBufferSubData.
    void writeTrace(std::ostream& output, std::ostream& attempts, const TraceCase& test,
                    GLuint history, GLuint trials)
    {
        // Indices match the stop and event codes in geodesic.comp.
        const char* reasons[] = {
            "running", "capture", "disk", "object", "escape", "budget",
            "bad_direction", "horizon", "pole", "nonfinite", "angular_step", "end",
            "error_too_large", "step_underflow", "no_progress", "attempt_budget",
            "invalid_parameters"
        };
        const Settings& settings = test.settings;
        const int capacity =
            (settings.adaptiveEnabled ? settings.maxAttempts : settings.maxSteps) + 1;
        std::vector<TraceRecord> records(capacity);
        std::vector<glm::vec4> decisions(capacity);
        glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, history);
        glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, records.size() * sizeof(TraceRecord),
                           records.data());
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, trials);
        glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, decisions.size() * sizeof(glm::vec4),
                           decisions.data());
        if (glGetError() != GL_NO_ERROR)
        {
            throw std::runtime_error("OpenGL trace dispatch or readback failed");
        }
        if (decisions[0].w != std::stoi(flagsFor(settings.configuration)))
        {
            throw std::runtime_error("Shader flag echo differs from the selected configuration");
        }

        output << std::setprecision(17);
        attempts << std::setprecision(17);
        for (int i = 0; i < capacity; ++i)
        {
            const TraceRecord& row = records[i];
            const glm::vec4& decision = decisions[i];
            const int stop = row.status.x;
            const int hit = row.status.y;
            if (stop < 0 || stop >= static_cast<int>(std::size(reasons)) || hit < 0 || hit > 4 ||
                !(row.times.z > 0) || (!settings.adaptiveEnabled && row.times.z != settings.h) ||
                row.times.w != test.endLambda)
            {
                throw std::runtime_error("Invalid trace record");
            }
            if (i != 0)
            {
                if (!(decision.w >= 0 && decision.w < std::size(reasons)) ||
                    (decision.y != 0 && decision.y != 1) || !(decision.z >= 0 && decision.z <= 7))
                {
                    throw std::runtime_error("Invalid trial record");
                }
                attempts << test.name << ',' << i << ',' << row.times.z << ',';
                if (decision.x >= 0.0f)
                {
                    attempts << decision.x;
                }
                attempts << ',' << decision.y << ',' << decision.z << ','
                         << reasons[static_cast<int>(decision.w)] << '\n';
            }
            output << test.name << ',' << row.times.z << ',' << row.times.w << ',' << row.times.x;
            for (int i = 0; i < 4; ++i)
            {
                output << ',' << row.q[i];
            }
            for (int i = 0; i < 4; ++i)
            {
                output << ',' << row.dq[i];
            }
            for (int i = 0; i < 4; ++i)
            {
                output << ',' << row.counts[i];
            }
            output << ',' << reasons[stop] << ',' << row.status.w << ',' << reasons[hit] << ','
                   << row.status.z << ',' << row.times.y;
            for (int i = 0; i < 4; ++i)
            {
                output << ',' << row.color[i];
            }
            output << '\n';
            if (stop != 0)
            {
                return;
            }
        }
        throw std::runtime_error("No terminal trace record");
    }

    // Save the back buffer after the grid and textured quad have been drawn.
    // OpenGL returns bottom-up rows, while binary PPM uses top-down rows.
    inline void saveFrame(const std::string& path, int width, int height)
    {
        std::vector<unsigned char> pixels(width * height * 3);
        glPixelStorei(GL_PACK_ALIGNMENT, 1);
        glReadPixels(0, 0, width, height, GL_RGB, GL_UNSIGNED_BYTE, pixels.data());
        if (glGetError() != GL_NO_ERROR)
        {
            throw std::runtime_error("OpenGL render or framebuffer readback failed");
        }

        std::ofstream output(path, std::ios::binary);
        output << "P6\n" << width << " " << height << "\n255\n";
        for (int y = height - 1; y >= 0; --y)
        {
            output.write(reinterpret_cast<const char*>(pixels.data() + y * width * 3), width * 3);
        }
        if (!output)
        {
            throw std::runtime_error("Cannot save snapshot");
        }
    }
} // namespace gpu_geodesic

struct Engine
{
    GLuint gridShaderProgram;
    GLFWwindow* window;
    GLuint quadVAO = 0;
    GLuint quadVBO = 0;

    // Allocate both textures once and use the same selection for compute and the quad.
    GLuint texture = 0; // Non-owning selection for the current dispatch and quad.
    GLuint fullTexture = 0;
    GLuint motionTexture = 0;

    GLuint trials = 0;
    GLuint imageEvidence = 0;
    glm::vec3 previousPose{};
    bool hasPreviousPose = false;
    GLuint shaderProgram;
    GLuint computeProgram = 0;
    GLuint history = 0;
    GLint groupSize[3]{};
    gpu_geodesic::Settings settings;
    std::string computeSource;
    bool workloadShader;
    bool imageShader;

    // std140 inputs for the compute program.
    GLuint cameraUBO = 0;
    GLuint diskUBO = 0;
    GLuint objectsUBO = 0;

    // Grid geometry and the objects used for the last upload.
    GLint gridViewProjLocation = -1;
    GLuint gridVAO = 0;
    GLuint gridVBO = 0;
    GLuint gridEBO = 0;
    int gridIndexCount = 0;
    std::vector<glm::vec3> gridVertices;
    std::vector<ObjectData> gridObjects;

    // The capture protocol requires an 800 x 600 window and framebuffer for both LODs.
    int WIDTH = gpu_geodesic::windowWidth;               // Window width
    int HEIGHT = gpu_geodesic::windowHeight;              // Window height
    int COMPUTE_WIDTH = gpu_geodesic::fullWidth;       // Compute resolution width
    int COMPUTE_HEIGHT = gpu_geodesic::fullHeight;      // Compute resolution height
    float width = 100000000000.0f; // Width of the viewport in meters
    float height = 75000000000.0f; // Height of the viewport in meters

    // Create the OpenGL 4.3 context, shader programs, UBOs, quad and both output textures.
    // Shader filenames resolve against the process working directory.
    Engine(bool hidden, const gpu_geodesic::Settings& controls, bool workload, bool images)
        : settings(controls), workloadShader(workload), imageShader(images)
    {
        if (!glfwInit())
        {
            std::cerr << "GLFW init failed\n";
            std::exit(EXIT_FAILURE);
        }
        glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 4);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
        glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
        glfwWindowHint(GLFW_VISIBLE, hidden ? GLFW_FALSE : GLFW_TRUE);
        window = glfwCreateWindow(WIDTH, HEIGHT, BLACK_HOLE_TARGET, nullptr, nullptr);
        if (window == nullptr)
        {
            std::cerr << "Failed to create GLFW window\n";
            glfwTerminate();
            std::exit(EXIT_FAILURE);
        }
        glfwMakeContextCurrent(window);
        glewExperimental = GL_TRUE;
        GLenum glewErr = glewInit();
        if (glewErr != GLEW_OK)
        {
            std::cerr << "Failed to initialize GLEW: " << (const char*)glewGetErrorString(glewErr)
                      << "\n";
            glfwTerminate();
            std::exit(EXIT_FAILURE);
        }
        std::cout << "OpenGL " << glGetString(GL_VERSION) << "\n";
        this->shaderProgram = CreateShaderProgram();
        gridShaderProgram = CreateShaderProgram("grid.vert", "grid.frag");
        // The uniform location stays valid until the program is linked again.
        gridViewProjLocation = glGetUniformLocation(gridShaderProgram, "viewProj");

        computeProgram = CreateComputeProgram("geodesic.comp");
        gpu_geodesic::checkLayout(computeProgram);
        gpu_geodesic::createBlock(computeProgram, "Camera", 1, sizeof(gpu_geodesic::CameraBlock),
                                  cameraUBO);
        gpu_geodesic::createBlock(computeProgram, "Disk", 2, sizeof(gpu_geodesic::DiskBlock),
                                  diskUBO);
        gpu_geodesic::createBlock(computeProgram, "Objects", 3, sizeof(gpu_geodesic::ObjectsBlock),
                                  objectsUBO);
        glGetProgramiv(computeProgram, GL_COMPUTE_WORK_GROUP_SIZE, groupSize);
        if (groupSize[0] != 16 || groupSize[1] != 16 || groupSize[2] != 1)
        {
            throw std::runtime_error("Unexpected compute work group");
        }

        if (workload)
        {
            // Binding 5 stores two ivec4 records per full-resolution ray.
            checkStorageSize(GLsizeiptr(COMPUTE_WIDTH) * COMPUTE_HEIGHT * 2 * sizeof(glm::ivec4));
        }

        // Keep bindings valid for every mode. Only trace() expands these two buffers.
        history = createStorage(4, sizeof(gpu_geodesic::TraceRecord));
        trials = createStorage(6, sizeof(glm::vec4));
        if (images)
        {
            imageEvidence = createStorage(7, COMPUTE_WIDTH * COMPUTE_HEIGHT * sizeof(glm::ivec4));
        }

        createQuad();
        fullTexture = createTexture(gpu_geodesic::fullWidth, gpu_geodesic::fullHeight);
        motionTexture = createTexture(gpu_geodesic::lodWidth, gpu_geodesic::lodHeight);
        texture = fullTexture;
        if (glGetError() != GL_NO_ERROR)
        {
            throw std::runtime_error("Cannot allocate render targets");
        }
    }

    ~Engine()
    {
        // Delete each owned texture once while the context is still current.
        const GLuint textures[] = {fullTexture, motionTexture};
        const GLuint buffers[] = {
            cameraUBO, diskUBO, objectsUBO, history, trials, imageEvidence,
            gridVBO, gridEBO, quadVBO
        };
        glDeleteTextures(std::size(textures), textures);
        glDeleteBuffers(std::size(buffers), buffers);
        glDeleteVertexArrays(1, &gridVAO);
        glDeleteVertexArrays(1, &quadVAO);
        glDeleteProgram(shaderProgram);
        glDeleteProgram(gridShaderProgram);
        glDeleteProgram(computeProgram);
        glfwDestroyWindow(window);
        glfwTerminate();
    }

    static void checkStorageSize(GLsizeiptr bytes)
    {
        GLint64 maximum = 0;
        glGetInteger64v(GL_MAX_SHADER_STORAGE_BLOCK_SIZE, &maximum);
        if (bytes > maximum)
        {
            throw std::runtime_error("Development capture exceeds GL_MAX_SHADER_STORAGE_BLOCK_SIZE");
        }
    }

    static GLuint createStorage(GLuint binding, GLsizeiptr bytes)
    {
        checkStorageSize(bytes);
        GLuint buffer = 0;
        glGenBuffers(1, &buffer);
        glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
        glBufferData(GL_SHADER_STORAGE_BUFFER, bytes, nullptr, GL_STREAM_READ);
        glBindBufferBase(GL_SHADER_STORAGE_BUFFER, binding, buffer);
        return buffer;
    }

    // E/F reduce sampling only when the orbit or zoom differs from the preceding pose.
    // The first frame and the first stationary frame both use the full texture.
    void selectResolution(const Camera& cam)
    {
        const glm::vec3 pose(cam.azimuth, cam.elevation, cam.radius);
        const bool moving = hasPreviousPose && pose != previousPose;
        previousPose = pose;
        hasPreviousPose = true;
        const bool reduce = settings.lodEnabled && moving;

        // Keep dispatch bounds, sampled texture and capture dimensions in sync.
        if (reduce)
        {
            COMPUTE_WIDTH = gpu_geodesic::lodWidth;
            COMPUTE_HEIGHT = gpu_geodesic::lodHeight;
            texture = motionTexture;
        }
        else
        {
            COMPUTE_WIDTH = gpu_geodesic::fullWidth;
            COMPUTE_HEIGHT = gpu_geodesic::fullHeight;
            texture = fullTexture;
        }
    }

    // Build the fixed X-Z coordinates and line connections once per Engine.
    void initGrid()
    {
        constexpr int gridSize = 25;
        constexpr float spacing = 1e10f; // meters

        // Both axes share 26 evenly spaced samples. Keep B0's integer division
        // so index 12 is zero and the range is [-12, 13] times spacing.
        std::array<float, gridSize + 1> gridAxis{};
        for (int i = 0; i <= gridSize; ++i)
        {
            gridAxis[i] = (i - gridSize / 2) * spacing;
        }

        gridVertices.reserve((gridSize + 1) * (gridSize + 1));
        for (int z = 0; z <= gridSize; ++z)
        {
            const float worldZ = gridAxis[z];
            for (int x = 0; x <= gridSize; ++x)
            {
                const float worldX = gridAxis[x];
                gridVertices.emplace_back(worldX, 0.0f, worldZ);
            }
        }

        // Each cell contributes two lines from i to its +X and +Z neighbors.
        // Stop before the last row and column to keep the original open edges.
        std::vector<GLuint> indices;
        indices.reserve(gridSize * gridSize * 4);
        for (int z = 0; z < gridSize; ++z)
        {
            for (int x = 0; x < gridSize; ++x)
            {
                int i = z * (gridSize + 1) + x;
                indices.push_back(i);
                indices.push_back(i + 1);

                indices.push_back(i);
                indices.push_back(i + gridSize + 1);
            }
        }

        // The VAO remembers the vertex layout and the index buffer across frames.
        glGenVertexArrays(1, &gridVAO);
        glGenBuffers(1, &gridVBO);
        glGenBuffers(1, &gridEBO);
        glBindVertexArray(gridVAO);

        glBindBuffer(GL_ARRAY_BUFFER, gridVBO);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, sizeof(glm::vec3), nullptr);

        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, gridEBO);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, indices.size() * sizeof(GLuint), indices.data(),
                     GL_STATIC_DRAW);
        gridIndexCount = static_cast<int>(indices.size());
        glBindVertexArray(0);
    }

    // Only X, Z and mass affect the height. Compare in the original summation order.
    bool gridChanged(const std::vector<ObjectData>& objects) const
    {
        if (objects.size() != gridObjects.size())
        {
            return true;
        }

        for (std::size_t i = 0; i < objects.size(); ++i)
        {
            const ObjectData& obj = objects[i];
            const ObjectData& previous = gridObjects[i];
            if (obj.posRadius.x != previous.posRadius.x ||
                obj.posRadius.z != previous.posRadius.z || obj.mass != previous.mass)
            {
                return true;
            }
        }
        return false;
    }

    // Rebuild the visual warp on first use or after a change to the ordered grid inputs.
    // Camera motion changes the view matrix without invalidating the mesh.
    bool generateGrid(const std::vector<ObjectData>& objects)
    {
        if (gridVAO == 0)
        {
            initGrid();
        }
        else if (!gridChanged(objects))
        {
            return false;
        }

        // Start from the flat grid so the previous frame's warp never accumulates.
        for (glm::vec3& vertex : gridVertices)
        {
            vertex.y = 0.0f;
        }

        // Compute the Schwarzschild radius once per object instead of once per vertex.
        // Each vertex still sums the same contributions in the same object order.
        for (const ObjectData& obj : objects)
        {
            const glm::vec3 objPos = glm::vec3(obj.posRadius);
            const double mass = obj.mass;
            const double r_s = 2.0 * G * mass / (c * c);

            for (glm::vec3& vertex : gridVertices)
            {
                const double dx = vertex.x - objPos.x;
                const double dz = vertex.z - objPos.z;
                const double dist = std::sqrt(dx * dx + dz * dz);

                // Outside r_s the height depends on distance in the X-Z plane.
                // At or inside r_s use B0's fixed height. Both branches subtract
                // the 3e10 m offset for each object before adding to the vertex.
                if (dist > r_s)
                {
                    const double deltaY = 2.0 * std::sqrt(r_s * (dist - r_s));
                    vertex.y += static_cast<float>(deltaY) - 3e10f;
                }
                else
                {
                    vertex.y += 2.0f * static_cast<float>(std::sqrt(r_s * r_s)) - 3e10f;
                }
            }
        }

        // Upload the updated positions. The line indices stay in gridEBO.
        glBindBuffer(GL_ARRAY_BUFFER, gridVBO);
        glBufferData(GL_ARRAY_BUFFER, gridVertices.size() * sizeof(glm::vec3), gridVertices.data(),
                     GL_DYNAMIC_DRAW);
        gridObjects = objects;
        return true;
    }

    // Draw even when generateGrid reused the mesh. Only glDrawElements is timestamped.
    void drawGrid(const glm::mat4& viewProj, const b1bench::Sample* gpu)
    {
        glUseProgram(gridShaderProgram);
        glUniformMatrix4fv(gridViewProjLocation, 1, GL_FALSE, glm::value_ptr(viewProj));
        glBindVertexArray(gridVAO);

        glDisable(GL_DEPTH_TEST);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);

        b1bench::gpuBegin(gpu, b1bench::GpuStage::grid);
        glDrawElements(GL_LINES, gridIndexCount, GL_UNSIGNED_INT, 0);
        b1bench::gpuEnd(gpu, b1bench::GpuStage::grid);

        glBindVertexArray(0);
        glEnable(GL_DEPTH_TEST);
    }

    // Blend the selected compute texture over the grid using the blend state from drawGrid.
    // The GPU interval covers only the six-vertex draw.
    void drawFullScreenQuad(const b1bench::Sample* gpu)
    {
        glUseProgram(shaderProgram); // fragment + vertex shader
        glBindVertexArray(quadVAO);

        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, texture);
        glUniform1i(glGetUniformLocation(shaderProgram, "screenTexture"), 0);

        glDisable(GL_DEPTH_TEST);
        b1bench::gpuBegin(gpu, b1bench::GpuStage::quad);
        glDrawArrays(GL_TRIANGLES, 0, 6);
        b1bench::gpuEnd(gpu, b1bench::GpuStage::quad);
        glEnable(GL_DEPTH_TEST);
    }

    // Build the embedded GLSL 330 screen pass and return its program handle.
    GLuint CreateShaderProgram()
    {
        const char* vertexShaderSource = R"(
        #version 330 core
        layout (location = 0) in vec2 aPos;  // Changed to vec2
        layout (location = 1) in vec2 aTexCoord;
        out vec2 TexCoord;
        void main() {
            gl_Position = vec4(aPos, 0.0, 1.0);  // Explicit z=0
            TexCoord = aTexCoord;
        })";

        const char* fragmentShaderSource = R"(
        #version 330 core
        in vec2 TexCoord;
        out vec4 FragColor;
        uniform sampler2D screenTexture;
        void main() {
            FragColor = texture(screenTexture, TexCoord);
        })";

        b1bench::sources["quad.vert"] = vertexShaderSource;
        b1bench::sources["quad.frag"] = fragmentShaderSource;
        // vertex shader
        GLuint vertexShader = glCreateShader(GL_VERTEX_SHADER);
        glShaderSource(vertexShader, 1, &vertexShaderSource, nullptr);
        glCompileShader(vertexShader);

        // fragment shader
        GLuint fragmentShader = glCreateShader(GL_FRAGMENT_SHADER);
        glShaderSource(fragmentShader, 1, &fragmentShaderSource, nullptr);
        glCompileShader(fragmentShader);

        GLuint shaderProgram = glCreateProgram();
        glAttachShader(shaderProgram, vertexShader);
        glAttachShader(shaderProgram, fragmentShader);
        glLinkProgram(shaderProgram);
        GLint linked = GL_FALSE;
        glGetProgramiv(shaderProgram, GL_LINK_STATUS, &linked);
        if (!linked)
        {
            throw std::runtime_error("Screen shader link failed");
        }

        glDeleteShader(vertexShader);
        glDeleteShader(fragmentShader);

        return shaderProgram;
    }

    // Load and compile both grid stages. A file, compiler or link error stops startup.
    GLuint CreateShaderProgram(const char* vertPath, const char* fragPath)
    {
        auto loadShader = [](const char* path, GLenum type) -> GLuint
        {
            std::ifstream in(path);
            if (!in.is_open())
            {
                std::cerr << "Failed to open shader: " << path << "\n";
                std::exit(EXIT_FAILURE);
            }
            std::stringstream ss;
            ss << in.rdbuf();
            std::string srcStr = ss.str();
            if (srcStr.find('\0') != std::string::npos)
            {
                throw std::runtime_error("NUL in grid shader");
            }
            b1bench::sources[path] = srcStr;
            const char* src = srcStr.c_str();

            GLuint shader = glCreateShader(type);
            glShaderSource(shader, 1, &src, nullptr);
            glCompileShader(shader);

            GLint success;
            glGetShaderiv(shader, GL_COMPILE_STATUS, &success);
            if (!success)
            {
                GLint logLen;
                glGetShaderiv(shader, GL_INFO_LOG_LENGTH, &logLen);
                std::vector<char> log(logLen);
                glGetShaderInfoLog(shader, logLen, nullptr, log.data());
                std::cerr << "Shader compile error (" << path << "):\n" << log.data() << "\n";
                std::exit(EXIT_FAILURE);
            }
            return shader;
        };

        GLuint vertShader = loadShader(vertPath, GL_VERTEX_SHADER);
        GLuint fragShader = loadShader(fragPath, GL_FRAGMENT_SHADER);

        GLuint program = glCreateProgram();
        glAttachShader(program, vertShader);
        glAttachShader(program, fragShader);
        glLinkProgram(program);

        GLint linkSuccess;
        glGetProgramiv(program, GL_LINK_STATUS, &linkSuccess);
        if (!linkSuccess)
        {
            GLint logLen;
            glGetProgramiv(program, GL_INFO_LOG_LENGTH, &logLen);
            std::vector<char> log(logLen);
            glGetProgramInfoLog(program, logLen, nullptr, log.data());
            std::cerr << "Shader link error:\n" << log.data() << "\n";
            std::exit(EXIT_FAILURE);
        }

        glDeleteShader(vertShader);
        glDeleteShader(fragShader);

        return program;
    }

    // Compile the geodesic compute file and return its linked program handle.
    GLuint CreateComputeProgram(const char* path)
    {
        // Read the source once so the compiler and the diagnostic archive see the same bytes.
        std::ifstream in(path);
        if (!in.is_open())
        {
            std::cerr << "Failed to open compute shader: " << path << "\n";
            std::exit(EXIT_FAILURE);
        }
        std::stringstream ss;
        ss << in.rdbuf();
        computeSource = ss.str();
        // Keep #version first. Timing, snapshots and directed traces compile
        // without the extra SSBO and without any workload writes.
        if (workloadShader)
        {
            computeSource.insert(computeSource.find('\n') + 1, "#define FRAME_WORKLOAD\n");
        }
        if (imageShader)
        {
            computeSource.insert(computeSource.find('\n') + 1, "#define FRAME_IMAGE\n");
        }
        b1bench::sources[path] = computeSource;
        if (computeSource.find('\0') != std::string::npos)
        {
            throw std::runtime_error("NUL in compute shader");
        }
        const char* src = computeSource.c_str();

        // Compile the selected variant and report the driver log on failure.
        GLuint cs = glCreateShader(GL_COMPUTE_SHADER);
        glShaderSource(cs, 1, &src, nullptr);
        glCompileShader(cs);
        GLint ok;
        glGetShaderiv(cs, GL_COMPILE_STATUS, &ok);
        if (!ok)
        {
            GLint logLen;
            glGetShaderiv(cs, GL_INFO_LOG_LENGTH, &logLen);
            std::vector<char> log(logLen);
            glGetShaderInfoLog(cs, logLen, nullptr, log.data());
            std::cerr << "Compute shader compile error:\n" << log.data() << "\n";
            std::exit(EXIT_FAILURE);
        }

        // Link before querying block layouts and workgroup dimensions.
        GLuint prog = glCreateProgram();
        glAttachShader(prog, cs);
        glLinkProgram(prog);
        glGetProgramiv(prog, GL_LINK_STATUS, &ok);
        if (!ok)
        {
            GLint logLen;
            glGetProgramiv(prog, GL_INFO_LOG_LENGTH, &logLen);
            std::vector<char> log(logLen);
            glGetProgramInfoLog(prog, logLen, nullptr, log.data());
            std::cerr << "Compute shader link error:\n" << log.data() << "\n";
            std::exit(EXIT_FAILURE);
        }

        glDeleteShader(cs);
        return prog;
    }

    // The active texture defines imageSize(). A trace launches one workgroup,
    // but only invocation (0, 0) marches the directed ray and writes the SSBOs.
    void dispatchCompute(const Camera& cam, const gpu_geodesic::TraceCase* test,
                         const b1bench::Sample* gpu)
    {
        glUseProgram(computeProgram);
        uploadCameraUBO(cam, test);
        uploadDiskUBO(test);
        uploadObjectsUBO(objects, test);
        glBindImageTexture(0, texture, 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA8);
        if (test != nullptr)
        {
            glUniform3fv(glGetUniformLocation(computeProgram, "traceDirection"), 1,
                         glm::value_ptr(test->direction));
            glDispatchCompute(1, 1, 1);
            return; // writeTrace synchronizes the SSBO for host readback.
        }

        // Round up to cover the active extent. The shader discards padded invocations.
        GLuint groupsX = (COMPUTE_WIDTH + groupSize[0] - 1) / groupSize[0];
        GLuint groupsY = (COMPUTE_HEIGHT + groupSize[1] - 1) / groupSize[1];

        // The GPU interval excludes the uploads above and the visibility barrier below.
        b1bench::gpuBegin(gpu, b1bench::GpuStage::compute);
        glDispatchCompute(groupsX, groupsY, 1);
        b1bench::gpuEnd(gpu, b1bench::GpuStage::compute);

        // Make imageStore writes visible to the quad sampler and subsequent image access.
        glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
    }

    // Keep the camera and grid in meters. Convert the black-hole-relative
    // position to units of r_s here. Trace origins are already normalized.
    void uploadCameraUBO(const Camera& cam, const gpu_geodesic::TraceCase* test)
    {
        glm::vec3 forward = glm::normalize(cam.target - cam.position());
        glm::vec3 right = glm::normalize(glm::cross(forward, glm::vec3(0, 1, 0)));
        glm::vec3 up = glm::cross(right, forward);
        glm::vec3 origin = (cam.position() - SagA.position) / static_cast<float>(SagA.r_s);
        if (test != nullptr)
        {
            origin = test->origin;
        }

        const gpu_geodesic::Settings& controls = test != nullptr ? test->settings : settings;
        gpu_geodesic::CameraBlock data{};
        data.pos = glm::vec4(origin, 0.0f);
        data.right = glm::vec4(right, 0.0f);
        data.up = glm::vec4(up, 0.0f);
        data.forward = glm::vec4(forward, 0.0f);
        data.tanHalfFov = std::tan(glm::radians(fieldOfView * 0.5f));
        data.aspect = float(COMPUTE_WIDTH) / float(COMPUTE_HEIGHT);
        data.h = controls.h;
        data.maxSteps = controls.maxSteps;
        data.captureRadius = controls.captureRadius;
        data.escapeRadius = controls.escapeRadius;

        if (test != nullptr)
        {
            data.traceMode = 1;
            data.endLambda = test->endLambda;
        }
        else
        {
            data.traceMode = 0;
            data.endLambda = 0.0f;
        }

        data.adaptiveEnabled = controls.adaptiveEnabled;
        data.earlyTerminationEnabled = controls.earlyTerminationEnabled;
        data.lodEnabled = controls.lodEnabled;
        data.maxAttempts = controls.maxAttempts;
        data.tolerances = controls.tolerances;
        data.controller = controls.controller;

        glBindBuffer(GL_UNIFORM_BUFFER, cameraUBO);
        glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(data), &data);
    }

    // Pack ordinary spheres into binding 3. The black hole still contributes
    // to the SI grid but capture is a separate, directional geodesic event.
    void uploadObjectsUBO(const std::vector<ObjectData>& objs, const gpu_geodesic::TraceCase* test)
    {
        gpu_geodesic::ObjectsBlock data{};
        if (test != nullptr)
        {
            data = test->objects;
        }
        else
        {
            for (const ObjectData& obj : objs)
            {
                if (obj.isBlackHole)
                {
                    continue;
                }
                int index = data.counts.x;
                if (index >= gpu_geodesic::maxObjects)
                {
                    throw std::runtime_error("Too many scene spheres");
                }
                // Subtract the center from xyz only, then divide both position and radius by r_s.
                glm::vec4 relative = obj.posRadius - glm::vec4(SagA.position, 0.0f);
                data.posRadius[index] = relative / static_cast<float>(SagA.r_s);
                data.color[index] = obj.color;
                ++data.counts.x;
            }
        }
        glBindBuffer(GL_UNIFORM_BUFFER, objectsUBO);
        glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(data), &data);
    }

    // The original thin disk has radii 2.2*rs and 5.2*rs.
    // Send their ratios directly to binding 2. Two zeros disable the disk.
    void uploadDiskUBO(const gpu_geodesic::TraceCase* test)
    {
        gpu_geodesic::DiskBlock data{2.2f, 5.2f};
        if (test != nullptr)
        {
            data = test->disk;
        }
        glBindBuffer(GL_UNIFORM_BUFFER, diskUBO);
        glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(data), &data);
    }

    // Persist the source passed to the compiler, including any diagnostic define.
    void writeStartup(const std::filesystem::path& folder, const std::string& captureId) const
    {
        if (!std::filesystem::is_directory(folder) ||
            std::filesystem::exists(folder / "startup.txt") ||
            std::filesystem::exists(folder / "loaded.comp"))
        {
            throw std::runtime_error("Use a fresh capture directory");
        }
        std::ofstream shader(folder / "loaded.comp", std::ios::binary);
        shader << computeSource << std::flush;
        std::ofstream info(folder / "startup.txt");
        info << "capture_id=" << captureId
             << "\nconfiguration=" << BLACK_HOLE_CONFIG
             << "\ntarget=" << BLACK_HOLE_TARGET
#ifdef BLACK_HOLE_FRAME_ID
             << "\nbuild_id=" << BLACK_HOLE_FRAME_ID
#endif
             << "\nhost_sha256=" << BLACK_HOLE_HOST_SHA256
             << "\ngl_renderer=" << glGetString(GL_RENDERER)
             << "\ngl_version=" << glGetString(GL_VERSION)
             << "\ngl_vendor=" << glGetString(GL_VENDOR)
             << "\nadaptiveEnabled=" << settings.adaptiveEnabled
             << "\nearlyTerminationEnabled=" << settings.earlyTerminationEnabled
             << "\nlodEnabled=" << settings.lodEnabled
             << "\nh=" << std::setprecision(17) << settings.h
             << "\nhalf_h=" << settings.h / 2.0f
             << "\npreset=" << settings.presetName
             << "\ncamera_path=" << gpu_geodesic::pathVersion
             << "\nfov_deg=" << fieldOfView
             << "\nwindow=" << WIDTH << ',' << HEIGHT
             << "\ncompute=" << COMPUTE_WIDTH << ',' << COMPUTE_HEIGHT
             << "\nlod_compute=" << gpu_geodesic::lodWidth << ',' << gpu_geodesic::lodHeight
             << "\nframes=" << gpu_geodesic::frameCount
             << "\ncamera_azimuth=" << camera.azimuth
             << "\ncamera_elevation=" << camera.elevation
             << "\ncamera_radius=" << camera.radius
             << "\nglsl_version=" << glGetString(GL_SHADING_LANGUAGE_VERSION)
             << "\nmaxSteps=" << settings.maxSteps
             << "\ncaptureRadius=" << settings.captureRadius
             << "\nescapeRadius=" << settings.escapeRadius
             << "\nrs_m=" << SagA.r_s
             << "\nmaxObjects=" << gpu_geodesic::maxObjects
             << "\nCamera=" << sizeof(gpu_geodesic::CameraBlock)
             << "\nDisk=" << sizeof(gpu_geodesic::DiskBlock)
             << "\nObjects=" << sizeof(gpu_geodesic::ObjectsBlock)
             << "\nHistory_stride=" << sizeof(gpu_geodesic::TraceRecord)
             << "\nconfig=" << settings.configuration
             << "\nflags=" << gpu_geodesic::flagsFor(settings.configuration)
             << "\nsolver=" << (settings.adaptiveEnabled ? "B3" : "B2")
             << "\nparameter_version=" << gpu_geodesic::parameterVersion
             << "\nlod_policy=" << gpu_geodesic::lodPolicy
             << "\nmaxAttempts=" << settings.maxAttempts
             << "\natol=" << settings.tolerances.x
             << "\nrtol=" << settings.tolerances.y
             << "\nh_min=" << settings.tolerances.z
             << "\nh_max=" << settings.tolerances.w
             << "\nsafety=" << settings.controller.x
             << "\nminFactor=" << settings.controller.y
             << "\nmaxFactor=" << settings.controller.z
             << "\n" << std::flush;
        if (!shader || !info)
        {
            throw std::runtime_error("Cannot save diagnostic metadata");
        }
    }

    // Reserve row zero plus one row per possible trial, including adaptive retries.
    void trace(const std::filesystem::path& folder, const std::string& captureId)
    {
        std::ifstream input(folder / "cases.txt");
        if (!input || std::filesystem::exists(folder / "steps.csv") ||
            std::filesystem::exists(folder / "attempts.csv"))
        {
            throw std::runtime_error("Use a fresh trace directory containing cases.txt");
        }
        writeStartup(folder, captureId);
        std::ofstream attempts(folder / "attempts.csv");
        attempts << "case,attempt,h,error,accepted,rhs,reason\n";
        std::ofstream output(folder / "steps.csv");
        output << "case,h,target,lambda,T,r,theta,phi,dT,dr,dtheta,dphi,accepted,rejected,rhs,"
                  "sphere_tests,reason,stage,event,object,event_lambda,red,green,blue,alpha\n";
        std::string line;
        int cases = 0;
        while (std::getline(input, line))
        {
            const gpu_geodesic::TraceCase test = gpu_geodesic::readCase(line, settings);
            const int rows =
                1 + (settings.adaptiveEnabled ? settings.maxAttempts : test.settings.maxSteps);
            checkStorageSize(rows * sizeof(gpu_geodesic::TraceRecord));
            glBindBuffer(GL_SHADER_STORAGE_BUFFER, history);
            glBufferData(GL_SHADER_STORAGE_BUFFER, rows * sizeof(gpu_geodesic::TraceRecord),
                         nullptr, GL_STREAM_READ);
            glBindBuffer(GL_SHADER_STORAGE_BUFFER, trials);
            glBufferData(GL_SHADER_STORAGE_BUFFER, rows * sizeof(glm::vec4), nullptr,
                         GL_STREAM_READ);
            if (glGetError() != GL_NO_ERROR)
            {
                throw std::runtime_error("Cannot allocate trace buffer");
            }
            dispatchCompute(camera, &test, nullptr);
            gpu_geodesic::writeTrace(output, attempts, test, history, trials);
            ++cases;
        }
        output.flush();
        attempts.flush();
        if (cases == 0 || !output || !attempts)
        {
            throw std::runtime_error("Empty or incomplete trace");
        }
        std::cout << "Traced " << cases << " rays\n";
    }

    static void writeBinary(const std::filesystem::path& file, const void* data, std::size_t bytes)
    {
        if (std::filesystem::exists(file))
        {
            throw std::runtime_error("Image evidence already exists");
        }
        std::ofstream output(file, std::ios::binary);
        output.write(static_cast<const char*>(data), bytes);
        output.flush();
        if (!output)
        {
            throw std::runtime_error("Cannot save image evidence");
        }
    }

    // The diagnostic shader writes RGBA and the event/ID map in the same invocation.
    // Keep OpenGL's bottom-up order for both files. Never enter this path for timing.
    void images(const std::filesystem::path& folder, const std::string& captureId)
    {
        if (std::filesystem::exists(folder / "frames.csv"))
        {
            throw std::runtime_error("Use a fresh image directory");
        }
        writeStartup(folder, captureId);
        std::ofstream frames(folder / "frames.csv");
        frames << "frame,azimuth,elevation,radius,width,height\n" << std::setprecision(17);
        for (const int frame : gpu_geodesic::imageFrames)
        {
            // The previous pose is frame-1, not the previous *saved* frame.
            if (frame > 0)
            {
                gpu_geodesic::applyPath(camera, frame - 1);
                selectResolution(camera);
            }
            gpu_geodesic::applyPath(camera, frame);
            selectResolution(camera);
            const std::size_t count = COMPUTE_WIDTH * COMPUTE_HEIGHT;
            std::vector<glm::ivec4> labels(count);
            std::vector<unsigned char> colors(4 * count);
            glBindBuffer(GL_SHADER_STORAGE_BUFFER, imageEvidence);
            // Mark every slot, including the inactive tail, before each dispatch.
            const GLint empty = -1;
            glClearBufferData(GL_SHADER_STORAGE_BUFFER, GL_R32I, GL_RED_INTEGER, GL_INT, &empty);
            dispatchCompute(camera, nullptr, nullptr);
            // CPU readback needs visibility for both texture and buffer updates.
            // Read only the active extent, even when the SSBO has room for the full grid.
            glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT | GL_BUFFER_UPDATE_BARRIER_BIT);
            glBindTexture(GL_TEXTURE_2D, texture);
            glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, colors.data());
            glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, count * sizeof(glm::ivec4),
                               labels.data());
            if (glGetError() != GL_NO_ERROR)
            {
                throw std::runtime_error("Image evidence readback failed");
            }
            for (const glm::ivec4& label : labels)
            {
                if (label.x < 0)
                {
                    throw std::runtime_error("Missing invocation in diagnostic grid");
                }
            }

            const auto name = std::to_string(frame);
            writeBinary(folder / (name + ".rgba"), colors.data(), colors.size());
            writeBinary(folder / (name + ".map"), labels.data(), count * sizeof(glm::ivec4));
            frames << frame << ',' << camera.azimuth << ',' << camera.elevation << ','
                   << camera.radius << ',' << COMPUTE_WIDTH << ',' << COMPUTE_HEIGHT << '\n';
        }
        frames.flush();
        if (!frames)
        {
            throw std::runtime_error("Incomplete image metadata");
        }
    }

    // Allocate screen geometry once. Both LOD levels use the same texture coordinates.
    void createQuad()
    {
        float quadVertices[] = {
            // positions   // texCoords
            -1.0f, 1.0f,  0.0f, 1.0f, // top left
            -1.0f, -1.0f, 0.0f, 0.0f, // bottom left
            1.0f,  -1.0f, 1.0f, 0.0f, // bottom right

            -1.0f, 1.0f,  0.0f, 1.0f, // top left
            1.0f,  -1.0f, 1.0f, 0.0f, // bottom right
            1.0f,  1.0f,  1.0f, 1.0f  // top right
        };

        glGenVertexArrays(1, &quadVAO);
        glGenBuffers(1, &quadVBO);
        glBindVertexArray(quadVAO);
        glBindBuffer(GL_ARRAY_BUFFER, quadVBO);
        glBufferData(GL_ARRAY_BUFFER, sizeof(quadVertices), quadVertices, GL_STATIC_DRAW);

        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), (void*)0);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float),
                              (void*)(2 * sizeof(float)));
        glEnableVertexAttribArray(1);
    }

    // Match the compute image format and the evaluator's clamped bilinear sampling.
    static GLuint createTexture(int width, int height)
    {
        GLuint texture;
        glGenTextures(1, &texture);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE,
                     nullptr);
        return texture;
    }
};

// The collector reads Engine fields, so its definitions require the complete type.
#include "frame/capture.hpp"

// Capture handles its own input. Otherwise the GLFW user pointer refers to the shared camera.
void setupCameraCallbacks(GLFWwindow* window)
{
    glfwSetWindowUserPointer(window, &camera);

    glfwSetMouseButtonCallback(window,
        [](GLFWwindow* win, int button, int action, int mods)
        {
            if (manual::capture.enabled)
            {
                return manual::capture.mouseButton(win, button, action, mods);
            }
            Camera* cam = static_cast<Camera*>(glfwGetWindowUserPointer(win));
            cam->processMouseButton(button, action, mods, win);
        });

    glfwSetCursorPosCallback(window,
        [](GLFWwindow* win, double x, double y)
        {
            if (manual::capture.enabled)
            {
                return manual::capture.mouseMove(x);
            }
            Camera* cam = static_cast<Camera*>(glfwGetWindowUserPointer(win));
            cam->processMouseMove(x, y);
        });

    glfwSetScrollCallback(window,
        [](GLFWwindow* win, double xoffset, double yoffset)
        {
            if (manual::capture.enabled)
            {
                return;
            }
            Camera* cam = static_cast<Camera*>(glfwGetWindowUserPointer(win));
            cam->processScroll(xoffset, yoffset);
        });

    glfwSetKeyCallback(window,
        [](GLFWwindow* win, int key, int scancode, int action, int mods)
        {
            if (manual::capture.enabled)
            {
                return manual::capture.key(win, key, action);
            }
            Camera* cam = static_cast<Camera*>(glfwGetWindowUserPointer(win));
            cam->processKey(key, scancode, action, mods);
        });
}

int main(int argc, char** argv)
try
{
    constexpr auto usage =
        "Usage: " BLACK_HOLE_TARGET " [--config A|B|C|D|E|F] [--tolerance loose|default|tight]\n"
        "  [--trace directory capture_id | --images directory capture_id | --snapshot frame.ppm]\n"
        "  Alternative to --config: --adaptiveEnabled 0|1 --earlyTerminationEnabled 0|1 --lodEnabled 0|1\n"
        "  Default A (000). Tolerance overrides are for adaptive traces only.\n"
        "  " BLACK_HOLE_TARGET " --manual-frame absolute_session_path\n"
        "  Manual Release: F8 start, F9 save after READY TO SAVE, Esc abort. Plan selects configuration.\n";
    if (argc == 2 && std::string(argv[1]) == "--help")
    {
        std::cout << usage;
        return 0;
    }

    manual::Capture& capture = manual::capture;
    gpu_geodesic::Settings controls;
    std::string label;
    std::string bits = "---";
    std::string tolerance;
    int arg = 1;
    while (arg < argc)
    {
        const std::string option = argv[arg];
        if (option == "--trace" || option == "--images" || option == "--snapshot")
        {
            break;
        }
        if (arg + 1 >= argc)
        {
            throw std::runtime_error(usage);
        }
        const std::string value = argv[arg + 1];
        if (option == "--manual-frame")
        {
            // Reject any conflicting arguments before opening the one-use ticket.
            if (arg != 1 || argc != 3)
            {
                throw std::runtime_error(usage);
            }
            capture.open(argv[arg + 1]);
            label = capture.plan.configuration;
        }
        else if (option == "--config" && label.empty() && !value.empty())
        {
            label = value;
        }
        else if (option == "--tolerance" && tolerance.empty() && !value.empty())
        {
            tolerance = value;
        }
        else
        {
            int index;
            if (option == "--adaptiveEnabled")
            {
                index = 0;
            }
            else if (option == "--earlyTerminationEnabled")
            {
                index = 1;
            }
            else if (option == "--lodEnabled")
            {
                index = 2;
            }
            else
            {
                throw std::runtime_error(usage);
            }
            if (bits[index] != '-' || (value != "0" && value != "1"))
            {
                throw std::runtime_error("Each flag must be supplied once, as 0 or 1");
            }
            bits[index] = value[0];
        }
        arg += 2;
    }
    if (bits != "---")
    {
        if (!label.empty())
        {
            throw std::runtime_error("Use either --config or all three flags");
        }
        label = gpu_geodesic::labelFor(bits);
    }
    // Named configurations and explicit flag triples share the generated A-F table.
    controls.select(label.empty() ? "A" : label);
    const int remaining = argc - arg;
    const bool trace = remaining == 3 && std::string(argv[arg]) == "--trace";
    const bool images = remaining == 3 && std::string(argv[arg]) == "--images";
    const bool snapshot = remaining == 2 && std::string(argv[arg]) == "--snapshot";
    if (remaining != 0 && !trace && !images && !snapshot)
    {
        throw std::runtime_error(usage);
    }
    if (!tolerance.empty())
    {
        if (!trace || !controls.adaptiveEnabled)
        {
            throw std::runtime_error(usage);
        }
        controls.selectTolerance(tolerance);
    }

    Engine engine(trace || images || snapshot, controls, capture.countsWork(), images);
    if (trace || images)
    {
        if (trace)
        {
            engine.trace(argv[arg + 1], argv[arg + 2]);
        }
        else
        {
            engine.images(argv[arg + 1], argv[arg + 2]);
        }
        return 0;
    }
    camera.minRadius = static_cast<float>(SagA.r_s * engine.settings.captureRadius);
    setupCameraCallbacks(engine.window);
    if (capture.enabled)
    {
        capture.ready(engine);
    }

    auto t0 = Clock::now();
    lastPrintTime = std::chrono::duration<double>(t0.time_since_epoch()).count();

    double lastTime = glfwGetTime();
    while (!glfwWindowShouldClose(engine.window) && !capture.state.done())
    {
        // Freeze the last image and samples until an explicit save or abort.
        if (capture.state.count == manual::total)
        {
            glfwWaitEvents();
            capture.after(engine.window, nullptr);
            continue;
        }
        if (capture.enabled && capture.state.sampling() && capture.plan.scene == "path")
        {
            gpu_geodesic::applyPath(camera, capture.state.count);
        }

        // The collector must see the same texture dimensions used by the dispatch.
        engine.selectResolution(camera);

        manual::Frame* sample = nullptr;
        manual::Profile* profile = nullptr;
        const b1bench::Sample* gpu = nullptr;
        if (capture.enabled)
        {
            sample = capture.begin(engine);
        }

        // READY still renders. Only an active profile sample owns this frame's query ID.
        if (sample != nullptr && capture.plan.mode == "profile")
        {
            profile = &sample->cpu;
        }
        if (profile != nullptr)
        {
            gpu = &profile->gpu;
        }

        // Frame timing spans clear through poll. Collection happens outside that interval.
        const bool timing = sample != nullptr && capture.plan.mode == "timing";
        b1bench::Timer::time_point frameStart;
        if (timing)
        {
            frameStart = b1bench::Timer::now();
        }
        glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

        double now = glfwGetTime();
        double dt = now - lastTime; // seconds since last frame
        lastTime = now;

        // Preserve the original pair order. Gravity gates the in-place updates,
        // which are applied per interaction without multiplying by frame time.
        if (profile != nullptr)
        {
            profile->begin();
        }
        for (ObjectData& obj : objects)
        {
            for (ObjectData& obj2 : objects)
            {
                if (&obj == &obj2)
                {
                    continue; // skip self-interaction
                }
                float dx = obj2.posRadius.x - obj.posRadius.x;
                float dy = obj2.posRadius.y - obj.posRadius.y;
                float dz = obj2.posRadius.z - obj.posRadius.z;
                float distance = std::sqrt(dx * dx + dy * dy + dz * dz);
                if (distance > 0)
                {
                    std::vector<double> direction = {dx / distance, dy / distance, dz / distance};
                    double Gforce = (G * obj.mass * obj2.mass) / (distance * distance);

                    double acc1 = Gforce / obj.mass;
                    std::vector<double> acc = {direction[0] * acc1, direction[1] * acc1,
                                               direction[2] * acc1};
                    if (Gravity)
                    {
                        obj.velocity.x += acc[0];
                        obj.velocity.y += acc[1];
                        obj.velocity.z += acc[2];

                        obj.posRadius.x += obj.velocity.x;
                        obj.posRadius.y += obj.velocity.y;
                        obj.posRadius.z += obj.velocity.z;
                        std::cout << "velocity: " << obj.velocity.x << ", " << obj.velocity.y
                                  << ", " << obj.velocity.z << std::endl;
                    }
                }
            }
        }

        // Update the mesh only if its inputs changed.
        if (profile != nullptr)
        {
            profile->objects = profile->end();
            profile->begin();
        }
        bool rebuilt = engine.generateGrid(objects);
        if (profile != nullptr)
        {
            profile->grid = profile->end();
            profile->rebuilt = rebuilt;
            profile->begin();
        }

        // Recompute the view even when the grid vertices were reused.
        glm::mat4 view = glm::lookAt(camera.position(), camera.target, glm::vec3(0, 1, 0));
        glm::mat4 proj =
            glm::perspective(glm::radians(fieldOfView),
                             float(engine.COMPUTE_WIDTH) / engine.COMPUTE_HEIGHT, 1e9f, 1e14f);
        glm::mat4 viewProj = proj * view;
        if (profile != nullptr)
        {
            profile->matrix = profile->end();
            // CPU timing includes the entire helper and both GPU query submissions.
            profile->begin();
        }

        engine.drawGrid(viewProj, gpu);
        if (profile != nullptr)
        {
            profile->drawGrid = profile->end();
        }

        // The viewport stays at display resolution and outside the dispatch timer.
        glViewport(0, 0, engine.WIDTH, engine.HEIGHT);
        if (profile != nullptr)
        {
            profile->begin();
        }
        engine.dispatchCompute(camera, nullptr, gpu);
        if (profile != nullptr)
        {
            profile->dispatch = profile->end();
            profile->begin();
        }

        engine.drawFullScreenQuad(gpu);
        if (profile != nullptr)
        {
            profile->quad = profile->end();
        }

        if (snapshot)
        {
            gpu_geodesic::saveFrame(argv[arg + 1], engine.WIDTH, engine.HEIGHT);
            break;
        }

        // Present before processing input for the next frame.
        if (profile != nullptr)
        {
            profile->begin();
        }
        glfwSwapBuffers(engine.window);
        if (profile != nullptr)
        {
            profile->swap = profile->end();
            profile->begin();
        }

        glfwPollEvents();
        if (timing)
        {
            sample->duration = b1bench::elapsed(frameStart);
        }
        if (profile != nullptr)
        {
            profile->poll = profile->end();
        }

        if (capture.enabled)
        {
            capture.after(engine.window, sample);
        }
    }

    if (capture.enabled)
    {
        return capture.finish(engine.window);
    }
    return 0;
}
catch (const std::exception& error)
{
    manual::capture.interrupted(error.what());
    std::cerr << error.what() << '\n';
    glfwTerminate();
    return EXIT_FAILURE;
}
