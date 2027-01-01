#include <array>
#include <filesystem>
#include <limits>
#include <stdexcept>

namespace probe {
namespace fs = std::filesystem;
using Record = std::array<float, 20>;
static_assert(sizeof(Record) == 5 * 16 && std::numeric_limits<float>::is_iec559);

void check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

void checkGL(const char* stage) {
    GLenum error = glGetError();
    if (error != GL_NO_ERROR)
        throw std::runtime_error(std::string(stage) + ": GL error " + std::to_string(error));
}

std::ofstream output(const fs::path& path) {
    check(!fs::exists(path), "Refusing to overwrite capture output");
    std::ofstream file;
    file.exceptions(std::ios::failbit | std::ios::badbit);
    file.open(path, std::ios::binary);
    file.imbue(std::locale::classic());
    file << std::setprecision(std::numeric_limits<float>::max_digits10);
    return file;
}

template<class Dispatch>
std::vector<Record> readRecords(int count, Dispatch dispatch) {
    std::vector<Record> records(count, Record{});
    const GLsizeiptr bytes = count * sizeof(Record);
    GLint64 capacity = 0;
    glGetInteger64v(GL_MAX_SHADER_STORAGE_BLOCK_SIZE, &capacity);
    check(bytes <= capacity, "SSBO too large");
    GLuint buffer = 0;
    glGenBuffers(1, &buffer);
    glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffer);
    glBufferData(GL_SHADER_STORAGE_BUFFER, bytes, records.data(), GL_DYNAMIC_READ);
    glBindBufferBase(GL_SHADER_STORAGE_BUFFER, 0, buffer);
    GLint bound = 0, size = 0;
    glGetIntegeri_v(GL_SHADER_STORAGE_BUFFER_BINDING, 0, &bound);
    glGetBufferParameteriv(GL_SHADER_STORAGE_BUFFER, GL_BUFFER_SIZE, &size);
    check(buffer && GLuint(bound) == buffer && size == bytes, "SSBO binding/size");
    checkGL("Before capture");
    dispatch();
    // Each record has five vec4s. Invocations own disjoint ranges.
    // Make shader stores visible to the synchronous CPU buffer read.
    glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
    glGetBufferSubData(GL_SHADER_STORAGE_BUFFER, 0, bytes, records.data());
    glDeleteBuffers(1, &buffer);
    checkGL("SSBO readback");
    return records;
}

void bindProbe(const char* name) {
    glUseProgram(engine.computeProgram);
    GLuint block = glGetProgramResourceIndex(engine.computeProgram, GL_SHADER_STORAGE_BLOCK, name);
    check(block != GL_INVALID_INDEX, "Missing probe SSBO");
    const GLenum property = GL_BUFFER_BINDING;
    GLint binding = -1;
    glGetProgramResourceiv(engine.computeProgram, GL_SHADER_STORAGE_BLOCK, block,
                           1, &property, 1, nullptr, &binding);
    check(binding == 0, "Probe SSBO binding");
    GLint group[3]{};
    glGetProgramiv(engine.computeProgram, GL_COMPUTE_WORK_GROUP_SIZE, group);
    check(group[0] == 16 && group[1] == 16 && group[2] == 1, "Compute layout");
    checkGL("Compute program");
}
} // namespace probe
