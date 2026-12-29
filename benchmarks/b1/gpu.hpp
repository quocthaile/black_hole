#pragma once
namespace b1bench {
// Each command owns its query names for the entire process. The issue index
// is independent of when the driver eventually makes both timestamps visible.
struct Interval {
    GLuint names[2]{};
    GLuint64 start = 0, stop = 0;
    int readFrame = -1;
    bool valid = false;
};
std::vector<Interval> queries;
GLint counterBits = 0;
std::string queryStatus = "GPU_OFF";

void prepareQueries(bool requested, unsigned count) {
    if (!requested) return;
    queryStatus = "GPU_UNSUPPORTED";
    if (!glQueryCounter || !glGetQueryObjectui64v) return;
    glGetQueryiv(GL_TIMESTAMP, GL_QUERY_COUNTER_BITS, &counterBits);
    if (counterBits < 1 || counterBits > 64) return;

    queries.resize(count * 3);
    for (auto& interval : queries) {
        glGenQueries(2, interval.names);
        if (glGetError() != GL_NO_ERROR || !interval.names[0] || !interval.names[1]) {
            queryStatus = "GPU_ALLOCATION_FAILED";
            return;
        }
    }
    queryStatus = "GPU_PENDING";
}

void stamp(unsigned stage, int end) {
    if (queryStatus == "GPU_PENDING") {
        auto& pair = queries[current->id * 3 + stage];
        glQueryCounter(pair.names[end], GL_TIMESTAMP);
    }
}

// Never request GL_QUERY_RESULT from a pending query. Negative intervals
// and counter wrap are invalid, even when both endpoints became available.
bool collect(int through, int readFrame) {
    if (queryStatus != "GPU_PENDING") return true;
    bool done = true;
    for (int i = 0; i < 3 * (through + 1); ++i) {
        auto& q = queries[i];
        if (q.readFrame >= 0) continue;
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
        q.valid = q.stop >= q.start && (counterBits == 64 || q.stop < (1ULL << counterBits));
    }
    return done;
}

void writeQueries(int count, std::ostream& file) {
    auto limit = Timer::now() + std::chrono::seconds(2);
    while (Timer::now() < limit && !collect(count - 1, count))
        std::this_thread::sleep_for(std::chrono::milliseconds(1));

    file << "frame,stage,start_ns,stop_ns,elapsed_ns,available,read_frame,reason\n";
    const char* stages[] = {"grid", "compute", "quad"};
    for (int i = 0; i < 3 * count; ++i) {
        file << i/3 << ',' << stages[i%3] << ',';
        if (queries.empty() || queries[i].readFrame < 0) {
            file << ",,,0,," << queryStatus << '\n';
            continue;
        }
        auto& q = queries[i];
        file << q.start << ',' << q.stop << ',';
        if (q.valid) file << q.stop - q.start;
        file << ',' << q.valid << ',' << q.readFrame << ',' << (q.valid ? "" : "GPU_INVALID") << '\n';
    }
    for (auto& q : queries) glDeleteQueries(2, q.names);
    info << "counter_bits=" << counterBits << '\n';
    check(file.good(), "queries.csv");
}

void finishQueries(int count) {
    std::ofstream file(out / "queries.csv");
    writeQueries(count, file);
}
} // namespace b1bench
