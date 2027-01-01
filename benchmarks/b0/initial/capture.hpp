// Included after the verified B0 Engine, replacing only the interactive main.
// The runner supplies a new raw directory and the capture ID.
#include "probe.hpp"

namespace initial {
using namespace probe;
void saveImage(const fs::path& path) {
    std::vector<unsigned char> rgba(widthPx * heightPx * 4);
    glBindTexture(GL_TEXTURE_2D, engine.texture);
    // The next consumer is glGetTexImage, not another image load.
    glMemoryBarrier(GL_TEXTURE_UPDATE_BARRIER_BIT);
    glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba.data());
    checkGL("RGBA8 readback");
    output(path).write(reinterpret_cast<const char*>(rgba.data()), rgba.size());
}

void inspectBuffers(std::ostream& info) {
    const char* blocks[] = {"Camera", "Disk", "Objects"};
    const GLuint buffers[] = {engine.cameraUBO, engine.diskUBO, engine.objectsUBO};
    for (int i = 0; i < 3; ++i) {
        GLint allocated = 0, required = 0, bound = 0, binding = -1;
        GLuint block = glGetUniformBlockIndex(engine.computeProgram, blocks[i]);
        check(block != GL_INVALID_INDEX, "Missing uniform block");
        glGetActiveUniformBlockiv(engine.computeProgram, block, GL_UNIFORM_BLOCK_BINDING, &binding);
        glGetActiveUniformBlockiv(engine.computeProgram, block, GL_UNIFORM_BLOCK_DATA_SIZE, &required);
        glGetIntegeri_v(GL_UNIFORM_BUFFER_BINDING, i+1, &bound);
        glBindBuffer(GL_UNIFORM_BUFFER, buffers[i]);
        glGetBufferParameteriv(GL_UNIFORM_BUFFER, GL_BUFFER_SIZE, &allocated);
        check(binding == i+1 && GLuint(bound) == buffers[i] && required > 0, "UBO binding");
        info << blocks[i] << "=" << required << "," << allocated << "\n";
        // B0 can lack std140 padding for the unused mass array. Never repair
        // that snapshot here. All accessed position/color slots must fit.
        check(allocated >= required || (i == 2 && allocated >= 528), "Insufficient UBO storage");
    }
}

void readCamera(std::ostream& info) {
    glBindBuffer(GL_UNIFORM_BUFFER, engine.cameraUBO);
    std::array<float, 18> fields{};
    glGetBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(fields), fields.data());
    for (int k = 0; k < 4; ++k) {
        info << "Camera" << k << "=" << fields[4*k] << "," << fields[4*k+1]
             << "," << fields[4*k+2] << "\n";
    }
    info << "tanHalfFov=" << fields[16] << "\naspect=" << fields[17] << "\n";
    checkGL("Camera UBO");
}

void collect(std::ostream& csv, bool directed, GLint location, const fs::path& folder) {
    const int count = directed ? int(std::size(cases)) : widthPx * heightPx;
    glUniform1i(location, directed ? 1 : 0);
    auto records = readRecords(count, [directed] {
        if (directed) glDispatchCompute(1, 1, 1);
        else engine.dispatchCompute(camera);
    });
    if (!directed) saveImage(folder / "camera.rgba");
    for (int i = 0; i < count; ++i) {
        const auto& record = records[i];
        check(record[16] == float(i+1), "Missing or misindexed invocation");
        if (directed) csv << cases[i] << "," << i << ",directed,,,";
        else csv << "camera," << i << ",camera," << i%widthPx << "," << i/widthPx << ",";
        csv << "0,0"; // Step and affine origin are defined by the hook, not the later lambda variable.
        bool finite = true;
        for (int k = 0; k < 16; ++k) {
            csv << "," << record[k];
            finite = finite && std::isfinite(record[k]);
        }
        csv << "," << std::setprecision(17) << SagA.r_s << std::setprecision(9)
            << (finite ? ",OK,\n" : ",INVALID,NONFINITE\n");
    }
}

void run(const fs::path& folder, const char* captureId) {
    check(engine.COMPUTE_WIDTH == widthPx && engine.COMPUTE_HEIGHT == heightPx, "Compute size");
    auto info = output(folder / "startup.txt");
    info << "target=B0_initial\nbuild_id=" << buildId << "\nschema=" << schema
         << "\nconfiguration=" << B0_CONFIGURATION << "\ncapture_id=" << captureId
         << "\ngl_renderer=" << glGetString(GL_RENDERER) << "\ngl_version=" << glGetString(GL_VERSION)
         << "\ncompute=" << widthPx << "," << heightPx << "\n";
    output(folder / "loaded.comp") << loadedCompute;
    bindProbe("Initial");
    GLint location = glGetUniformLocation(engine.computeProgram, "directed");
    check(location >= 0, "Missing directed uniform");
    inspectBuffers(info);
    checkGL("Program startup");
    auto csv = output(folder / "initial.csv");
    csv << header << "\n";
    collect(csv, false, location, folder);
    readCamera(info);
    collect(csv, true, location, folder);
    csv.close();
    // Reuse the exact same image binding and UBO bytes for the unmodified compute program.
    GLuint original = engine.CreateComputeProgram("original.comp");
    output(folder / "loaded-original.comp") << loadedCompute;
    glUseProgram(original);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, widthPx, heightPx, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
    glBindImageTexture(0, engine.texture, 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA8);
    glDispatchCompute((widthPx+15)/16, (heightPx+15)/16, 1);
    saveImage(folder / "original.rgba");
    glDeleteProgram(original);
    info.close();
}
} // namespace initial

int main(int argc, char** argv) try {
    probe::check(argc == 3, "Expected raw directory and capture ID");
    initial::run(argv[1], argv[2]);
    glfwDestroyWindow(engine.window);
    glfwTerminate();
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << std::endl;
    return 2;
}
