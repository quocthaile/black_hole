// Standalone test of the real GPU query collector. No GL context, driver or renderer.
// Optional argument: a NEW temporary CSV for the Python reader test.
#ifdef NDEBUG
#error Compile this test with assertions enabled
#endif
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include "../common/frame/state.hpp"

using GLuint = unsigned;
using GLint = int;
using GLuint64 = std::uint64_t;
enum { GL_NO_ERROR, GL_TIMESTAMP, GL_QUERY_COUNTER_BITS, GL_QUERY_RESULT_AVAILABLE, GL_QUERY_RESULT };

namespace fake {
struct Query {
    GLuint64 value = 0;
    bool issued = false;
    bool ready = true;
    bool polled = false;
    bool read = false;
    bool deleted = false;
};

std::vector<Query> objects(1); // name zero is reserved
std::vector<GLuint> order;
int bits = 64;
int error = GL_NO_ERROR;

void reset() {
    for (size_t i = 1; i < objects.size(); ++i) assert(objects[i].deleted);
    objects.resize(1);
    order.clear();
    bits = 64;
    error = GL_NO_ERROR;
}
} // namespace fake

void glGenQueries(int count, GLuint* names) {
    assert(count == 2);
    for (int i = 0; i < count; ++i) {
        names[i] = static_cast<GLuint>(fake::objects.size());
        fake::objects.emplace_back();
    }
}

int glGetError() { return fake::error; }

void glGetQueryiv(int target, int key, GLint* result) {
    assert(target == GL_TIMESTAMP && key == GL_QUERY_COUNTER_BITS);
    *result = fake::bits;
}

void glDeleteQueries(int count, const GLuint* names) {
    for (int i = 0; i < count; ++i) {
        auto& q = fake::objects.at(names[i]);
        assert(!q.deleted);
        q.deleted = true;
    }
}

void issue(GLuint name, int target) {
    auto& q = fake::objects.at(name);
    assert(target == GL_TIMESTAMP && !q.issued && !q.deleted);
    q.issued = true;
    q.value = (1ULL << 40) + name;
    fake::order.push_back(name);
}
auto glQueryCounter = &issue;

void glGetQueryObjectiv(GLuint name, int key, GLint* result) {
    auto& q = fake::objects.at(name);
    assert(key == GL_QUERY_RESULT_AVAILABLE && q.issued && !q.deleted && !q.read);
    q.polled = true;
    *result = q.ready;
}

void readResult(GLuint name, int key, GLuint64* result) {
    auto& q = fake::objects.at(name);
    const auto& other = fake::objects.at(name % 2 ? name + 1 : name - 1);
    assert(key == GL_QUERY_RESULT && !q.read && !q.deleted);
    assert(q.polled && q.ready && other.polled && other.ready);
    *result = q.value;
    q.read = true;
}
auto glGetQueryObjectui64v = &readResult;

namespace b1bench {
struct Sample { unsigned id; };
std::filesystem::path out;
std::ostringstream info;
void check(bool valid, const char*) { assert(valid); }
struct Timer {
    // A deterministic clock exercises the two-second deadline without a real delay.
    static auto now() {
        static int ticks = 0;
        return std::chrono::milliseconds(500 * ++ticks);
    }
};
} // namespace b1bench
#include "../common/gpu.hpp"

using namespace b1bench;

void draw(const Sample* frame) {
    for (auto stage : {GpuStage::grid, GpuStage::compute, GpuStage::quad}) {
        gpuBegin(frame, stage);
        gpuEnd(frame, stage);
    }
}

std::string drain(int count) {
    std::ostringstream csv;
    writeQueries(count, csv);
    assert(queries.empty());
    return csv.str();
}

std::string profile() {
    manual::State state;
    prepareQueries(true, manual::total);
    draw(nullptr); // READY: allocated, but F8 has not been pressed
    Sample outside{manual::total};
    draw(&outside);
    Sample first{0};
    gpuBegin(&first, GpuStage::count);
    gpuEnd(&first, GpuStage::grid); // end before start
    assert(fake::order.empty());

    assert(state.start(true, true));
    fake::objects[2].ready = false; // only the start of grid is ready
    fake::objects[3].ready = false; // only the end of compute is ready
    while (state.sampling()) {
        const int i = state.count;
        Sample frame{static_cast<unsigned>(i)};
        draw(&frame);
        assert(fake::order.size() == 6 * (i + 1));
        if (i == 9) fake::objects[2].ready = true;
        if (i == 10) fake::objects[3].ready = true;
        collectDelayed(i);
        if (i < 8) assert(!fake::objects[1].polled);
        if (i == 8) {
            assert(!fake::objects[1].read && !fake::objects[4].read);
            assert(fake::objects[5].read && fake::objects[6].read);
        }
        state.completeFrame();
    }
    draw(&first); // stale sample cannot overwrite frame zero
    draw(nullptr); // READY TO SAVE
    assert(fake::order.size() == 6 * manual::total);
    for (size_t i = 0; i < fake::order.size(); ++i) assert(fake::order[i] == i + 1);
    assert(!fake::objects.back().polled);
    state.save(true, true);
    assert(state.confirmed);
    std::string csv = drain(state.count);
    assert(csv.find("0,grid,1099511627777,1099511627778,1,1,9,\n") != std::string::npos);
    assert(csv.find("0,compute,1099511627779,1099511627780,1,1,10,\n") != std::string::npos);
    assert(csv.ends_with(",1,1,360,\n"));
    for (size_t i = 1; i < fake::objects.size(); ++i) assert(fake::objects[i].read);
    fake::reset();
    return csv;
}

void unavailable(bool request, const std::string& reason) {
    prepareQueries(request, 1);
    Sample frame{0};
    draw(&frame);
    assert(fake::order.empty());
    assert(drain(1).find("0,grid,,,,0,," + reason + "\n") != std::string::npos);
    fake::reset();
}

void invalidResults() {
    fake::bits = 8;
    prepareQueries(true, 2);
    Sample first{0}, second{1};
    draw(&first);
    gpuBegin(&second, GpuStage::grid); // missing stop; compute and quad never issued
    fake::objects[1].value = 9;
    fake::objects[2].value = 2;
    fake::objects[3].value = 256;
    fake::objects[4].value = 0;
    fake::objects[6].ready = false; // never becomes ready, even at the deadline
    std::string csv = drain(2);
    assert(csv.find("0,grid,9,2,,0,2,GPU_REVERSED\n") != std::string::npos);
    assert(csv.find("0,compute,256,0,,0,2,GPU_OVERFLOW\n") != std::string::npos);
    assert(csv.find("0,quad,,,,0,,GPU_PENDING\n") != std::string::npos);
    assert(csv.find("1,grid,,,,0,,GPU_MISSING\n") != std::string::npos);
    assert(!fake::objects[5].read && !fake::objects[7].polled);
    fake::reset();
}

int main(int argc, char** argv) {
    assert(argc == 1 || argc == 2);
    auto csv = profile();
    invalidResults();
    unavailable(false, "GPU_OFF");
    glQueryCounter = nullptr;
    unavailable(true, "GPU_UNSUPPORTED");
    glQueryCounter = &issue;
    fake::bits = 0;
    unavailable(true, "GPU_UNSUPPORTED");
    fake::error = 1;
    unavailable(true, "GPU_ALLOCATION_FAILED");

    if (argc == 2) {
        assert(!std::filesystem::exists(argv[1]));
        std::ofstream file(argv[1]);
        file << csv << std::flush;
        assert(file.good());
    }
}
