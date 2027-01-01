#pragma once
#include "replay.hpp"

#include "preflight.hpp"

namespace b1bench {
void begin(int argc, char** argv, const Engine& e) {
    std::map<std::string, std::string> args;
    for (int i = 1; i < argc; i += 2) {
        check(i + 1 < argc && !args.contains(argv[i]), "Invalid or duplicate argument");
        args[argv[i]] = argv[i+1];
    }
    out = args.at("--out");
    scene = args.at("--scene");
    check(out.is_absolute() && fs::path(args.at("--input")).is_absolute(), "Expected absolute paths");
    check(!args.at("--run-id").empty(), "Missing run id");
#ifdef B1_VALIDATION
    check(scene == "diagnostic" || scene == "original", "Validation suite");
#else
    check(scene == "static" || scene == "camera" || scene == "mass10" ||
          scene == "mass50" || scene == "mass100", "Timing scene");
#endif
    fs::create_directories(out / "loaded");
    load(args.at("--input"));
    info << "target=" << B1_TARGET << "\nbuild_id=" << B1_BUILD_ID
         << "\nrun_id=" << args.at("--run-id") << "\nscene=" << scene
         << "\nlookup_startup=" << startupLookups << "\nperiod=" << Timer::period::num
         << ',' << Timer::period::den << "\nsteady=" << Timer::is_steady << '\n';
#ifdef _MSC_VER
    info << "msvc=" << _MSC_FULL_VER << '\n';
#endif
    for (auto& [stage, source] : sources) {
        std::ofstream file(out / "loaded" / stage, std::ios::binary);
        file << source;
        check(file.good(), "Shader evidence");
        info << "compile." << stage << '=' << compilation.at(stage) << '\n';
    }
    for (auto& [program, ok] : linkage) info << "link." << program << '=' << ok << '\n';
    preflight(e);
    // Keep startup evidence even if the render loop fails or is interrupted.
    std::ofstream(out / "preflight.txt") << info.str();
#ifdef B1_PROFILE
    std::string gpu = args.contains("--gpu") ? args.at("--gpu") : "off";
    check(gpu == "off" || gpu == "on", "Expected --gpu off|on");
    info << "gpu=" << gpu << "\ngpu_scope=" << gpuScope << '\n';
    if (startupLookups) info << "lookup_ns=" << startupNs << '\n';
    prepareQueries(gpu == "on", static_cast<unsigned>(states.size()));
#else
    check(!args.contains("--gpu"), "GPU queries require profile");
#endif
#ifndef B1_VALIDATION
    calibrate(before);
#endif
}

void afterFrame(unsigned frame, const Engine& e) {
    if (frame == 0) info << "swap_first=" << (getInterval ? getInterval() : -1) << '\n';
    current->events = events;
    if (glfwWindowShouldClose(e.window)) throw std::runtime_error("Window closed");
#ifdef B1_PROFILE
    collectDelayed(frame);
    current = nullptr;
#endif
#ifdef B1_VALIDATION
    checkGL("validation");
#endif
}

void flush(const Engine& e) {
#ifndef B1_VALIDATION
    calibrate(after);
    std::ofstream calibration(out / "clock.csv");
    calibration << "before,after\n";
    for (size_t i = 0; i < before.size(); ++i) calibration << before[i] << ',' << after[i] << '\n';
    check(calibration.good(), "clock.csv");
#endif
    info << "swap_last=" << (getInterval ? getInterval() : -1)
         << "\nglfw_error=" << glfwGetError(nullptr) << '\n';
#ifdef B1_PROFILE
    finishQueries(static_cast<int>(states.size()));
#endif
    checkGL("end");
    std::ofstream startup(out / "startup.txt");
    startup << info.str();
    std::ofstream file(out / "samples.csv");
    file << "frame,record_id,event_flags,frame_ns,grid_ns,rebuilt";
#ifdef B1_TRACE
    file << ",rebuild,init_calls,changed_calls,early_return,vbo_calls,ebo_calls,vbo_bytes,ebo_bytes"
            ",lookup_delta,lookup_cumulative,uniform_updates";
#endif
#ifdef B1_PROFILE
    file << ",objects_ns,init_grid_ns,changed_ns,vbo_ns,ebo_ns,matrix_ns,lookup_ns,"
            "draw_grid_ns,dispatch_cpu_ns,quad_cpu_ns,swap_ns,poll_ns";
#endif
    file << '\n';
    int cumulative = startupLookups;
    unsigned frame = 0;
    for (const auto& s : samples) {
        file << frame++ << ',' << s.id << ',' << s.events << ',' << s.frame_ns << ',';
#ifdef B1_FRAME_ONLY
        file << ',';
#elif defined(B1_TIMING)
        file << s.grid_ns << ',' << s.rebuilt;
#else
        cumulative += s.lookup_delta;
        file << s.grid_ns << ',' << (s.vbo_calls > 0) << ',' << s.rebuild << ',' << s.init_calls
             << ',' << s.changed_calls << ',' << s.early_return << ',' << s.vbo_calls << ',' << s.ebo_calls
             << ',' << s.vbo_bytes << ',' << s.ebo_bytes << ',' << s.lookup_delta << ',' << cumulative
             << ',' << s.uniform_updates;
#endif
#ifdef B1_PROFILE
        file << ',' << s.objects_ns << ',';
        if (s.init_calls) file << s.init_grid_ns;
        file << ',';
        if (s.changed_calls) file << s.changed_ns;
        file << ',';
        if (s.vbo_calls) file << s.vbo_ns;
        file << ',';
        if (s.ebo_calls) file << s.ebo_ns;
        file << ',' << s.matrix_ns << ',';
        if (s.lookup_delta) file << s.lookup_ns;
        file << ',' << s.draw_grid_ns << ',' << s.dispatch_cpu_ns << ',' << s.quad_cpu_ns
             << ',' << s.swap_ns << ',' << s.poll_ns;
#endif
        file << '\n';
    }
    check(file.good() && startup.good(), "Collector output");
}
} // namespace b1bench
