// Included after the frozen Engine. Directed rays use no camera or scene UBO.
#include "initial/probe.hpp"

void collectEuler(const probe::fs::path& folder, const char* captureId) {
    using namespace probe;
    auto info = output(folder / "startup.txt");
    info << "target=B0_euler\nbuild_id=" << buildId << "\nschema=" << schema
         << "\nconfiguration=" << B0_CONFIGURATION << "\ncapture_id=" << captureId
         << "\ngl_renderer=" << glGetString(GL_RENDERER) << "\ngl_version=" << glGetString(GL_VERSION)
         << "\ncompute=" << std::size(cases) << ",1\n";
    output(folder / "loaded.comp") << loadedCompute;
    bindProbe("Euler");
    auto records = readRecords(int(std::size(cases)) * stride, [] { glDispatchCompute(1, 1, 1); });
    auto csv = output(folder / "euler.csv");
    csv << header << "\n";
    for (int id = 0; id < int(std::size(cases)); ++id) {
        bool ended = false;
        for (int step = 0; step < stride; ++step) {
            const auto& record = records[id * stride + step];
            if (ended) {
                check(record[16] == 0, "Extra step after end");
                continue;
            }
            check(record[16] == float(id+1) && record[17] == float(step), "Missing or misindexed step");
            check(record[18] == 0 || record[18] == 1, "Invalid end marker");
            ended = record[18] == 1;
            csv << cases[id] << "," << id << "," << step << "," << std::setprecision(17)
                << double(step) * record[14] << std::setprecision(9);
            for (int k = 0; k < 16; ++k) csv << "," << record[k];
            csv << "," << std::setprecision(17) << SagA.r_s << (ended ? ",end\n" : ",running\n");
        }
        check(ended, "Euler budget exhausted");
    }
    csv.close();
    info.close();
}

int main(int argc, char** argv) try {
    probe::check(argc == 3, "Expected raw directory and capture ID");
    collectEuler(argv[1], argv[2]);
    glfwDestroyWindow(engine.window);
    glfwTerminate();
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << std::endl;
    return 2;
}
