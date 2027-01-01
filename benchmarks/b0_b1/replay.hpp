#pragma once
namespace b1bench {
static_assert(std::endian::native == std::endian::little);
static_assert(sizeof(float) == 4 && sizeof(unsigned) == 4 && sizeof(GLuint) == 4);

struct State {
    unsigned frame;
    Camera cam;
    bool gravity;
    std::vector<ObjectData> bodies;
};
std::vector<State> states;

// Encode one scalar at a time. Neither GLM alignment nor C++ bool padding
// is part of the replay format.
void writeFloat(std::ostream& stream, float value) {
    stream.write(reinterpret_cast<const char*>(&value), 4);
}

std::string encode(unsigned frame, const Camera& cam, bool gravity,
                   const std::vector<ObjectData>& bodies) {
    std::ostringstream stream;
    stream.write(reinterpret_cast<const char*>(&frame), 4);
    for (int i = 0; i < 3; ++i) writeFloat(stream, cam.target[i]);
    writeFloat(stream, cam.radius);
    writeFloat(stream, cam.azimuth);
    writeFloat(stream, cam.elevation);
    stream.put(cam.dragging);
    stream.put(cam.panning);
    stream.put(cam.moving);
    stream.put(gravity);
    unsigned count = static_cast<unsigned>(bodies.size());
    stream.write(reinterpret_cast<const char*>(&count), 4);
    for (const auto& obj : bodies) {
        for (int i = 0; i < 4; ++i) writeFloat(stream, obj.posRadius[i]);
        for (int i = 0; i < 4; ++i) writeFloat(stream, obj.color[i]);
        writeFloat(stream, obj.mass);
        for (int i = 0; i < 3; ++i) writeFloat(stream, obj.velocity[i]);
    }
    return stream.str();
}

unsigned readUint(std::istream& stream) {
    unsigned value = 0;
    stream.read(reinterpret_cast<char*>(&value), 4);
    check(stream.good(), "Truncated B1V1");
    return value;
}

float readFloat(std::istream& stream) {
    float value = std::bit_cast<float>(readUint(stream));
    check(std::isfinite(value), "Nonfinite B1V1 value");
    return value;
}

bool readFlag(std::istream& stream) {
    int value = stream.get();
    check(value == 0 || value == 1, "Invalid B1V1 flag");
    return value != 0;
}

void load(const fs::path& input) {
    std::ifstream stream(input, std::ios::binary);
    char magic[4]{};
    stream.read(magic, 4);
    check(std::string(magic, 4) == "B1V1", "Expected B1V1");
    unsigned count = readUint(stream);
    unsigned expected = scene == "diagnostic" ? 19 : (scene == "original" ? 3 : B1_FRAMES);
    check(count == expected, "B1V1 record count");
    states.resize(count);
    for (unsigned i = 0; i < count; ++i) {
        State& s = states[i];
        s.frame = readUint(stream);
        check(s.frame == i, "FRAME_ORDER");
        for (int j = 0; j < 3; ++j) s.cam.target[j] = readFloat(stream);
        s.cam.radius = readFloat(stream);
        s.cam.azimuth = readFloat(stream);
        s.cam.elevation = readFloat(stream);
        s.cam.dragging = readFlag(stream);
        s.cam.panning = readFlag(stream);
        s.cam.moving = readFlag(stream);
        s.gravity = readFlag(stream);
        check(!s.gravity, "Gravity must be disabled");
        unsigned size = readUint(stream);
        unsigned required = 3;
        if (scene == "diagnostic") {
            if (i == 13) required = 4;
            if (i == 15 || i == 16) required = 0;
        }
        check(size <= 16 && size == required, "Object count");
        s.bodies.resize(size);
        for (auto& obj : s.bodies) {
            for (int j = 0; j < 4; ++j) obj.posRadius[j] = readFloat(stream);
            for (int j = 0; j < 4; ++j) obj.color[j] = readFloat(stream);
            obj.mass = readFloat(stream);
            for (int j = 0; j < 3; ++j) obj.velocity[j] = readFloat(stream);
        }
    }
    check(stream.peek() == EOF, "Trailing B1V1 data");
    // Camera motion is enabled at frame zero only in the camera sweep.
    auto initial = states.front().cam;
    if (scene == "camera") initial.dragging = initial.moving = false;
    check(encode(0, camera, Gravity, objects) == encode(0, initial, false, states.front().bodies),
          "Snapshot initial state mismatch");
    objects.reserve(16);
    samples.resize(count);
}

void apply(unsigned frame) {
    const auto& s = states[frame];
    current = &samples[frame];
    current->id = s.frame;
    camera = s.cam;
    Gravity = s.gravity;
    objects = s.bodies;
}
} // namespace b1bench
