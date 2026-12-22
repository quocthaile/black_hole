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
#include <iomanip>
#include <sstream>
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
using Clock = std::chrono::high_resolution_clock;

// VARS
double lastPrintTime = 0.0;
int framesCount = 0;
double c = 299792458.0;
double G = 6.67430e-11;
struct Ray;
bool Gravity = false;

struct Camera
{
    // Center the camera orbit on the black hole at (0, 0, 0)
    glm::vec3 target = glm::vec3(0.0f, 0.0f, 0.0f); // Always look at the black hole center
    float radius = 6.34194e10f;
    float minRadius = 1e10f, maxRadius = 1e12f;

    float azimuth = 0.0f;
    float elevation = M_PI / 2.0f;

    float orbitSpeed = 0.01f;
    float panSpeed = 0.01f;
    double zoomSpeed = 25e9f;

    bool dragging = false;
    bool panning = false;
    bool moving = false; // For compute shader optimization
    double lastX = 0.0, lastY = 0.0;

    // Calculate camera position in world space
    glm::vec3 position() const
    {
        float clampedElevation = glm::clamp(elevation, 0.01f, float(M_PI) - 0.01f);
        // Orbit around (0,0,0) always
        return glm::vec3(radius * std::sin(clampedElevation) * std::cos(azimuth),
                         radius * std::cos(clampedElevation),
                         radius * std::sin(clampedElevation) * std::sin(azimuth));
    }
    // Refresh orbit state after input; the target remains the black hole center.
    void update()
    {
        // Always keep target at black hole center
        target = glm::vec3(0.0f, 0.0f, 0.0f);
        if (dragging | panning)
        {
            moving = true;
        }
        else
        {
            moving = false;
        }
    }

    // Convert cursor displacement into orbit angles, then remember the cursor position.
    void processMouseMove(double x, double y)
    {
        float dx = float(x - lastX);
        float dy = float(y - lastY);

        if (dragging && panning)
        {
            // Pan: Shift + Left or Middle Mouse
            // Disable panning to keep camera centered on black hole
        }
        else if (dragging && !panning)
        {
            // Orbit: Left mouse only
            azimuth += dx * orbitSpeed;
            elevation -= dy * orbitSpeed;
            elevation = glm::clamp(elevation, 0.01f, float(M_PI) - 0.01f);
        }

        lastX = x;
        lastY = y;
        update();
    }
    // Handle orbit dragging and the original right-button gravity toggle.
    void processMouseButton(int button, int action, int mods, GLFWwindow *win)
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
    // Change orbit radius within the original limits; xoffset is intentionally unused.
    void processScroll(double xoffset, double yoffset)
    {
        radius -= yoffset * zoomSpeed;
        radius = glm::clamp(radius, minRadius, maxRadius);
        update();
    }
    // Toggle scene gravity on a G press; this does not change the ray equations.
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
    BlackHole(glm::vec3 pos, float m) : position(pos), mass(m) { r_s = 2.0 * G * mass / (c * c); }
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
    glm::vec4 color;     // rgb = color, a = unused
    float mass;
    glm::vec3 velocity = glm::vec3(0.0f, 0.0f, 0.0f); // Initial velocity
};

std::vector<ObjectData> objects = {
    {glm::vec4(4e11f, 0.0f, 0.0f, 4e10f), glm::vec4(1, 1, 0, 1), 1.98892e30},
    {glm::vec4(0.0f, 0.0f, 4e11f, 4e10f), glm::vec4(1, 0, 0, 1), 1.98892e30},
    {glm::vec4(0.0f, 0.0f, 0.0f, SagA.r_s), glm::vec4(0, 0, 0, 1), static_cast<float>(SagA.mass)},
};

struct Engine
{
    GLuint gridShaderProgram;
    // -- Quad & Texture render -- //
    GLFWwindow *window;
    GLuint quadVAO;
    GLuint texture;
    GLuint shaderProgram;
    GLuint computeProgram = 0;
    // -- UBOs -- //
    GLuint cameraUBO = 0;
    GLuint diskUBO = 0;
    GLuint objectsUBO = 0;
    // -- Grid geometry and the objects used for the last upload -- //
    GLint gridViewProjLocation = -1;
    GLuint gridVAO = 0;
    GLuint gridVBO = 0;
    GLuint gridEBO = 0;
    int gridIndexCount = 0;
    std::vector<glm::vec3> gridVertices;
    std::vector<ObjectData> gridObjects;

    int WIDTH = 800;               // Window width
    int HEIGHT = 600;              // Window height
    int COMPUTE_WIDTH = 200;       // Compute resolution width
    int COMPUTE_HEIGHT = 150;      // Compute resolution height
    float width = 100000000000.0f; // Width of the viewport in meters
    float height = 75000000000.0f; // Height of the viewport in meters

    // Create the OpenGL 4.3 context, shader programs, UBOs, quad and output texture.
    // Shader filenames resolve against the process working directory.
    Engine()
    {
        if (!glfwInit())
        {
            std::cerr << "GLFW init failed\n";
            std::exit(EXIT_FAILURE);
        }
        glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 4);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 3);
        glfwWindowHint(GLFW_OPENGL_PROFILE, GLFW_OPENGL_CORE_PROFILE);
        window = glfwCreateWindow(WIDTH, HEIGHT, "Black Hole", nullptr, nullptr);
        if (!window)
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
            std::cerr << "Failed to initialize GLEW: " << (const char *)glewGetErrorString(glewErr)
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
        glGenBuffers(1, &cameraUBO);
        glBindBuffer(GL_UNIFORM_BUFFER, cameraUBO);
        glBufferData(GL_UNIFORM_BUFFER, 128, nullptr, GL_DYNAMIC_DRAW); // alloc ~128 bytes
        glBindBufferBase(GL_UNIFORM_BUFFER, 1, cameraUBO); // binding = 1 matches shader
        // Disk UBO
        glGenBuffers(1, &diskUBO);
        glBindBuffer(GL_UNIFORM_BUFFER, diskUBO);
        glBufferData(GL_UNIFORM_BUFFER, sizeof(float) * 4, nullptr,
                     GL_DYNAMIC_DRAW);
        glBindBufferBase(GL_UNIFORM_BUFFER, 2, diskUBO); // binding = 2 matches compute shader
        // Objects UBO
        glGenBuffers(1, &objectsUBO);
        glBindBuffer(GL_UNIFORM_BUFFER, objectsUBO);
        // allocate space for 16 objects:
        // sizeof(int) + padding + 16×(vec4 posRadius + vec4 color)
        GLsizeiptr objUBOSize = sizeof(int) + 3 * sizeof(float) +
                                16 * (sizeof(glm::vec4) + sizeof(glm::vec4)) +
                                16 * sizeof(float); // 16 floats for mass
        glBufferData(GL_UNIFORM_BUFFER, objUBOSize, nullptr, GL_DYNAMIC_DRAW);
        glBindBufferBase(GL_UNIFORM_BUFFER, 3, objectsUBO); // binding = 3 matches shader

        auto result = QuadVAO();
        this->quadVAO = result[0];
        this->texture = result[1];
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
            gridAxis[i] = (i - gridSize / 2) * spacing;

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
    bool gridChanged(const std::vector<ObjectData> &objects) const
    {
        if (objects.size() != gridObjects.size())
            return true;

        for (std::size_t i = 0; i < objects.size(); ++i)
        {
            const auto &obj = objects[i];
            const auto &previous = gridObjects[i];
            if (obj.posRadius.x != previous.posRadius.x ||
                obj.posRadius.z != previous.posRadius.z ||
                obj.mass != previous.mass)
                return true;
        }
        return false;
    }

    // Update B0's visual approximation of the warp. Camera motion only affects drawGrid.
    void generateGrid(const std::vector<ObjectData> &objects)
    {
        if (gridVAO == 0)
            initGrid();
        else if (!gridChanged(objects))
            return;

        // Start from the flat grid so the previous frame's warp never accumulates.
        for (auto &vertex : gridVertices)
            vertex.y = 0.0f;

        // Compute the Schwarzschild radius once per object instead of once per vertex.
        // Each vertex still sums the same contributions in the same object order.
        for (const auto &obj : objects)
        {
            const glm::vec3 objPos = glm::vec3(obj.posRadius);
            const double mass = obj.mass;
            const double r_s = 2.0 * G * mass / (c * c);

            for (auto &vertex : gridVertices)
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
    }

    // Update the camera matrix every frame and draw all grid lines in one call.
    void drawGrid(const glm::mat4 &viewProj)
    {
        glUseProgram(gridShaderProgram);
        glUniformMatrix4fv(gridViewProjLocation, 1, GL_FALSE, glm::value_ptr(viewProj));
        glBindVertexArray(gridVAO);

        glDisable(GL_DEPTH_TEST);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);

        glDrawElements(GL_LINES, gridIndexCount, GL_UNSIGNED_INT, 0);

        glBindVertexArray(0);
        glEnable(GL_DEPTH_TEST);
    }
    // Sample the compute output texture and blend it over the previously drawn grid.
    void drawFullScreenQuad()
    {
        glUseProgram(shaderProgram); // fragment + vertex shader
        glBindVertexArray(quadVAO);

        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, texture);
        glUniform1i(glGetUniformLocation(shaderProgram, "screenTexture"), 0);

        glDisable(GL_DEPTH_TEST);              // draw as background
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 6); // 2 triangles
        glEnable(GL_DEPTH_TEST);
    }
    // Build the embedded GLSL 330 screen pass and return its program handle.
    // The original screen pass does not check compilation/link status.
    GLuint CreateShaderProgram()
    {
        const char *vertexShaderSource = R"(
        #version 330 core
        layout (location = 0) in vec2 aPos;  // Changed to vec2
        layout (location = 1) in vec2 aTexCoord;
        out vec2 TexCoord;
        void main() {
            gl_Position = vec4(aPos, 0.0, 1.0);  // Explicit z=0
            TexCoord = aTexCoord;
        })";

        const char *fragmentShaderSource = R"(
        #version 330 core
        in vec2 TexCoord;
        out vec4 FragColor;
        uniform sampler2D screenTexture;
        void main() {
            FragColor = texture(screenTexture, TexCoord);
        })";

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

        glDeleteShader(vertexShader);
        glDeleteShader(fragmentShader);

        return shaderProgram;
    };
    // Load and compile the two grid shader files; exit on a load/compile/link error.
    GLuint CreateShaderProgram(const char *vertPath, const char *fragPath)
    {
        auto loadShader = [](const char *path, GLenum type) -> GLuint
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
            const char *src = srcStr.c_str();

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
    GLuint CreateComputeProgram(const char *path)
    {
        // 1) read GLSL source
        std::ifstream in(path);
        if (!in.is_open())
        {
            std::cerr << "Failed to open compute shader: " << path << "\n";
            std::exit(EXIT_FAILURE);
        }
        std::stringstream ss;
        ss << in.rdbuf();
        std::string srcStr = ss.str();
        const char *src = srcStr.c_str();

        // 2) compile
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

        // 3) link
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
    // Upload scene inputs, allocate the image and dispatch the original 200 x 150 rays.
    // Preserve the original image-access barrier; texture-fetch visibility needs a
    // separate future synchronization audit, not an algorithm change in M0.
    void dispatchCompute(const Camera &cam)
    {
        // determine target compute‐res
        int cw = cam.moving ? COMPUTE_WIDTH : 200;
        int ch = cam.moving ? COMPUTE_HEIGHT : 150;

        // 1) reallocate the texture if needed
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexImage2D(GL_TEXTURE_2D,
                     0,        // mip
                     GL_RGBA8, // internal format
                     cw,       // width
                     ch,       // height
                     0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);

        // 2) bind compute program & UBOs
        glUseProgram(computeProgram);
        uploadCameraUBO(cam);
        uploadDiskUBO();
        uploadObjectsUBO(objects);

        // 3) bind it as image unit 0
        glBindImageTexture(0, texture, 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA8);

        // 4) dispatch grid
        GLuint groupsX = (GLuint)std::ceil(cw / 16.0f);
        GLuint groupsY = (GLuint)std::ceil(ch / 16.0f);
        glDispatchCompute(groupsX, groupsY, 1);

        // 5) sync
        glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
    }
    // Pack the camera basis/FOV for binding 1. Original padding and bool layout remain.
    void uploadCameraUBO(const Camera &cam)
    {
        struct UBOData
        {
            glm::vec3 pos;
            float _pad0;
            glm::vec3 right;
            float _pad1;
            glm::vec3 up;
            float _pad2;
            glm::vec3 forward;
            float _pad3;
            float tanHalfFov;
            float aspect;
            bool moving;
            int _pad4;
        } data;
        glm::vec3 fwd = glm::normalize(cam.target - cam.position());
        glm::vec3 up = glm::vec3(0, 1, 0); // y axis is up, so disk is in x-z plane
        glm::vec3 right = glm::normalize(glm::cross(fwd, up));
        up = glm::cross(right, fwd);

        data.pos = cam.position();
        data.right = right;
        data.up = up;
        data.forward = fwd;
        data.tanHalfFov = std::tan(glm::radians(60.0f * 0.5f));
        data.aspect = float(WIDTH) / float(HEIGHT);
        data.moving = cam.dragging || cam.panning;

        glBindBuffer(GL_UNIFORM_BUFFER, cameraUBO);
        glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(UBOData), &data);
    }
    // Copy up to 16 objects to binding 3 using the historical CPU buffer layout.
    // Its scalar-array std140 stride must be validated before using it as a reference.
    void uploadObjectsUBO(const std::vector<ObjectData> &objs)
    {
        struct UBOData
        {
            int numObjects;
            float _pad0, _pad1, _pad2; // <-- pad out to 16 bytes
            glm::vec4 posRadius[16];
            glm::vec4 color[16];
            float mass[16];
        } data;

        std::size_t count = std::min(objs.size(), std::size_t(16));
        data.numObjects = static_cast<int>(count);

        for (std::size_t i = 0; i < count; ++i)
        {
            data.posRadius[i] = objs[i].posRadius;
            data.color[i] = objs[i].color;
            data.mass[i] = objs[i].mass;
        }

        // Upload
        glBindBuffer(GL_UNIFORM_BUFFER, objectsUBO);
        glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(data), &data);
    }
    // Upload the original disk radii and parameters to binding 2 (four floats).
    void uploadDiskUBO()
    {
        // disk
        float r1 = SagA.r_s * 2.2f; // inner radius just outside the event horizon
        float r2 = SagA.r_s * 5.2f; // outer radius of the disk
        float num = 2.0;            // number of rays
        float thickness = 1e9f;     // padding for std140 alignment
        float diskData[4] = {r1, r2, num, thickness};

        glBindBuffer(GL_UNIFORM_BUFFER, diskUBO);
        glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(diskData), diskData);
    }

    // Allocate screen geometry and an RGBA8 texture; return {VAO, texture} handles.
    std::vector<GLuint> QuadVAO()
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

        GLuint VAO, VBO;
        glGenVertexArrays(1, &VAO);
        glGenBuffers(1, &VBO);

        glBindVertexArray(VAO);
        glBindBuffer(GL_ARRAY_BUFFER, VBO);
        glBufferData(GL_ARRAY_BUFFER, sizeof(quadVertices), quadVertices, GL_STATIC_DRAW);

        glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), (void *)0);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float),
                              (void *)(2 * sizeof(float)));
        glEnableVertexAttribArray(1);

        GLuint texture;
        glGenTextures(1, &texture);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexImage2D(GL_TEXTURE_2D,
                     0,        // mip
                     GL_RGBA8, // internal format
                     COMPUTE_WIDTH, COMPUTE_HEIGHT, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
        std::vector<GLuint> VAOtexture = {VAO, texture};
        return VAOtexture;
    }
    // Legacy screen-only draw/present helper; main uses the grid/compute path instead.
    void renderScene()
    {
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        glUseProgram(shaderProgram);
        glBindVertexArray(quadVAO);
        // make sure your fragment shader samples from texture unit 0:
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, texture);
        glDrawArrays(GL_TRIANGLES, 0, 6);
        glfwSwapBuffers(window);
        glfwPollEvents();
    };
};
Engine engine;
// Route GLFW events to the shared Camera through the window user pointer.
void setupCameraCallbacks(GLFWwindow *window)
{
    glfwSetWindowUserPointer(window, &camera);

    glfwSetMouseButtonCallback(window,
                               [](GLFWwindow *win, int button, int action, int mods)
                               {
                                   Camera *cam = (Camera *)glfwGetWindowUserPointer(win);
                                   cam->processMouseButton(button, action, mods, win);
                               });

    glfwSetCursorPosCallback(window,
                             [](GLFWwindow *win, double x, double y)
                             {
                                 Camera *cam = (Camera *)glfwGetWindowUserPointer(win);
                                 cam->processMouseMove(x, y);
                             });

    glfwSetScrollCallback(window,
                          [](GLFWwindow *win, double xoffset, double yoffset)
                          {
                              Camera *cam = (Camera *)glfwGetWindowUserPointer(win);
                              cam->processScroll(xoffset, yoffset);
                          });

    glfwSetKeyCallback(window,
                       [](GLFWwindow *win, int key, int scancode, int action, int mods)
                       {
                           Camera *cam = (Camera *)glfwGetWindowUserPointer(win);
                           cam->processKey(key, scancode, action, mods);
                       });
}

// -- MAIN -- //
// Run the original scene loop: gravity work, CPU grid, compute rays, quad, presentation.
// M0 timing is external so neither this loop nor B0 gains timing instrumentation.
int main()
{
    setupCameraCallbacks(engine.window);
    std::vector<unsigned char> pixels(engine.WIDTH * engine.HEIGHT * 3);

    auto t0 = Clock::now();
    lastPrintTime = std::chrono::duration<double>(t0.time_since_epoch()).count();

    double lastTime = glfwGetTime();
    int renderW = 800, renderH = 600, numSteps = 80000;
    while (!glfwWindowShouldClose(engine.window))
    {
        glClearColor(0.0f, 0.0f, 0.0f, 1.0f); // optional, but good practice
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);

        double now = glfwGetTime();
        double dt = now - lastTime; // seconds since last frame
        lastTime = now;

        // Gravity
        for (auto &obj : objects)
        {
            for (auto &obj2 : objects)
            {
                if (&obj == &obj2)
                    continue; // skip self-interaction
                float dx = obj2.posRadius.x - obj.posRadius.x;
                float dy = obj2.posRadius.y - obj.posRadius.y;
                float dz = obj2.posRadius.z - obj.posRadius.z;
                float distance = std::sqrt(dx * dx + dy * dy + dz * dz);
                if (distance > 0)
                {
                    std::vector<double> direction = {dx / distance, dy / distance, dz / distance};
                    // distance *= 1000;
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

        // ---------- GRID ------------- //
        // Update the mesh only if its inputs changed.
        engine.generateGrid(objects);
        // Draw the bent grid before the ray-traced image.
        glm::mat4 view = glm::lookAt(camera.position(), camera.target, glm::vec3(0, 1, 0));
        glm::mat4 proj = glm::perspective(
            glm::radians(60.0f), float(engine.COMPUTE_WIDTH) / engine.COMPUTE_HEIGHT, 1e9f, 1e14f);
        glm::mat4 viewProj = proj * view;
        engine.drawGrid(viewProj);

        // ---------- RUN RAYTRACER ------------- //
        glViewport(0, 0, engine.WIDTH, engine.HEIGHT);
        engine.dispatchCompute(camera);
        engine.drawFullScreenQuad();

        // 6) present to screen
        glfwSwapBuffers(engine.window);
        glfwPollEvents();
    }

    glfwDestroyWindow(engine.window);
    glfwTerminate();
    return 0;
}
