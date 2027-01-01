#pragma once

namespace b1bench {
// Both render paths use the same stage order in memory and in queries.csv.
// Changing the boundary of a stage requires a new scope, not just a new name.
inline constexpr const char* gpuScope = "gl_command_v1";
enum class GpuStage : size_t { grid, compute, quad, count };
inline constexpr std::array gpuStageNames{"grid", "compute", "quad"};
static_assert(gpuStageNames.size() == static_cast<size_t>(GpuStage::count));
inline constexpr int queryDelay = 8;

// Every (issue frame, stage) owns two names. Never recycle a pending name.
struct Interval {
    GLuint names[2]{};
    GLuint64 start = 0, stop = 0;
    unsigned issued = 0;
    int readFrame = -1;
};
using FrameQueries = std::array<Interval, gpuStageNames.size()>;
std::vector<FrameQueries> queries;
GLint counterBits = 0;
const char* disabledReason = "GPU_OFF";

void releaseQueries() {
    for (const auto& frame : queries) {
        for (const auto& q : frame) {
            if (q.names[0] || q.names[1]) glDeleteQueries(2, q.names);
        }
    }
    queries.clear();
}

void prepareQueries(bool requested, unsigned count) {
    releaseQueries();
    counterBits = 0;
    disabledReason = "GPU_OFF";
    if (!requested) return;
    disabledReason = "GPU_UNSUPPORTED";
    if (!glQueryCounter || !glGetQueryObjectui64v) return;
    glGetQueryiv(GL_TIMESTAMP, GL_QUERY_COUNTER_BITS, &counterBits);
    if (counterBits < 1 || counterBits > 64) {
        counterBits = 0;
        return;
    }
    queries.resize(count);
    for (auto& frame : queries) {
        for (auto& q : frame) {
            glGenQueries(2, q.names);
            if (glGetError() != GL_NO_ERROR || !q.names[0] || !q.names[1]) {
                disabledReason = "GPU_ALLOCATION_FAILED";
                releaseQueries();
                return;
            }
        }
    }
}

// READY can already own query names. Only the caller knows whether this
// particular draw belongs to an active profile sample.
void stamp(const Sample* sample, GpuStage stage, unsigned endpoint) {
    if (!sample || sample->id >= queries.size()) return;
    auto index = static_cast<size_t>(stage);
    if (index >= gpuStageNames.size()) return;
    auto& q = queries[sample->id][index];
    if (endpoint >= 2 || endpoint != q.issued) return; // duplicate or out of order
    glQueryCounter(q.names[endpoint], GL_TIMESTAMP);
    ++q.issued;
}

void gpuBegin(const Sample* sample, GpuStage stage) {
    stamp(sample, stage, 0);
}

void gpuEnd(const Sample* sample, GpuStage stage) {
    stamp(sample, stage, 1);
}

// Ask for results only when BOTH timestamps are ready. A command skipped by
// an interrupted frame has no result to wait for, even during the tail drain.
bool collect(int through, int readFrame) {
    bool done = true;
    for (int frame = 0; frame <= through && frame < static_cast<int>(queries.size()); ++frame) {
        for (auto& q : queries[frame]) {
            if (q.issued != 2 || q.readFrame >= 0) continue;
            GLint first = 0, last = 0;
            glGetQueryObjectiv(q.names[0], GL_QUERY_RESULT_AVAILABLE, &first);
            glGetQueryObjectiv(q.names[1], GL_QUERY_RESULT_AVAILABLE, &last);
            if (!first || !last) {
                done = false;
                continue;
            }
            glGetQueryObjectui64v(q.names[0], GL_QUERY_RESULT, &q.start);
            glGetQueryObjectui64v(q.names[1], GL_QUERY_RESULT, &q.stop);
            q.readFrame = readFrame;
        }
    }
    return done;
}

void collectDelayed(int frame) {
    if (frame >= queryDelay) collect(frame - queryDelay, frame);
}

void writeInterval(const Interval& q, std::ostream& file) {
    if (q.readFrame < 0) {
        file << ",,,0,," << (q.issued == 2 ? "GPU_PENDING" : "GPU_MISSING") << '\n';
        return;
    }

    // Keep raw endpoints for diagnosis, but never subtract across a wrap.
    file << q.start << ',' << q.stop << ',';
    if (counterBits < 64 && (q.start >= (1ULL << counterBits) || q.stop >= (1ULL << counterBits)))
        file << ",0," << q.readFrame << ",GPU_OVERFLOW\n";
    else if (q.stop < q.start)
        file << ",0," << q.readFrame << ",GPU_REVERSED\n";
    else
        file << q.stop - q.start << ",1," << q.readFrame << ",\n";
}

void writeQueries(int count, std::ostream& file) {
    // This bounded wait is outside every timed interval. read_frame == count
    // identifies a result read after the last sampled frame (including abort).
    auto limit = Timer::now() + std::chrono::seconds(2);
    while (Timer::now() < limit && !collect(count - 1, count))
        std::this_thread::sleep_for(std::chrono::milliseconds(1));

    file << "frame,stage,start_ns,stop_ns,elapsed_ns,available,read_frame,reason\n";
    check(queries.empty() || count <= static_cast<int>(queries.size()), "Query frame count");
    for (int frame = 0; frame < count; ++frame) {
        for (size_t stage = 0; stage < gpuStageNames.size(); ++stage) {
            file << frame << ',' << gpuStageNames[stage] << ',';
            if (queries.empty()) file << ",,,0,," << disabledReason << '\n';
            else writeInterval(queries[frame][stage], file);
        }
    }
    releaseQueries();
    info << "counter_bits=" << counterBits << '\n';
    check(file.good(), "queries.csv");
}

void finishQueries(int count) {
    std::ofstream file(out / "queries.csv");
    writeQueries(count, file);
}
} // namespace b1bench
