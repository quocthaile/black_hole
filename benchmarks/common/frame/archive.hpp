#pragma once
#include <map>
#include <regex>
#include "state.hpp"
#ifdef BLACK_HOLE_FRAME_ID
#include <windows.h>
#include <bcrypt.h>
#endif

namespace manual {
namespace fs = std::filesystem;
using b1bench::check;
using Files = std::map<std::string, std::string>;

struct Plan {
    fs::path session;
    std::string id, capture, mode, scene, hash;
    std::string configuration = "A", flags = "000";

    // A repeatable frame-indexed path is not a mouse replay.
    const char* cameraPath() const {
#ifdef BLACK_HOLE_AF
        if (scene == "path") return gpu_geodesic::pathVersion;
#endif
        if (scene == "camera") return "manual";
        return "static";
    }
};

#ifdef BLACK_HOLE_AF
inline constexpr char frameSchema[] = "manual-frame-v3";
#else
inline constexpr char frameSchema[] = "manual-frame-v2";
#endif

#ifdef BLACK_HOLE_FRAME_ID
// Reject junctions as well as file links before reading a ticket or writing raw.
inline void checkPath(const fs::path& path) {
    for (auto part = path; part != part.root_path(); part = part.parent_path()) {
        auto flags = GetFileAttributesW(part.c_str());
        check(flags != INVALID_FILE_ATTRIBUTES && !(flags & FILE_ATTRIBUTE_REPARSE_POINT), "Unsafe path");
        if (!(flags & FILE_ATTRIBUTE_DIRECTORY))
            check(fs::hard_link_count(part) == 1, "Hard link");
    }
}

inline std::string readFile(const fs::path& path) {
    checkPath(path);
    std::ifstream input(path, std::ios::binary);
    input.exceptions(std::ios::failbit | std::ios::badbit);
    std::string data(fs::file_size(path), '\0');
    input.read(data.data(), data.size());
    return data;
}

// CREATE_NEW prevents overwriting evidence even if a second process races us.
inline void writeNew(const fs::path& path, const std::string& bytes) {
    checkPath(path.parent_path());
    HANDLE file = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                              FILE_ATTRIBUTE_NORMAL, nullptr);
    check(file != INVALID_HANDLE_VALUE, "Cannot create " + path.string());
    DWORD written = 0;
    bool ok = WriteFile(file, bytes.data(), static_cast<DWORD>(bytes.size()), &written, nullptr);
    check(CloseHandle(file) && ok && written == bytes.size(), "Incomplete write");
}

inline std::string sha256(const std::string& bytes) {
    unsigned char hash[32]{};
    auto input = reinterpret_cast<PUCHAR>(const_cast<char*>(bytes.data()));
    check(BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0, input, static_cast<ULONG>(bytes.size()),
                     hash, sizeof(hash)) == 0, "SHA256");
    return {reinterpret_cast<char*>(hash), sizeof(hash)};
}

inline std::string hexHash(const std::string& bytes) {
    std::ostringstream out;
    out << std::hex << std::setfill('0');
    for (unsigned char c : sha256(bytes)) out << std::setw(2) << int(c);
    return out.str();
}

// Check the actual loaded libraries, not just DLLs found in the working directory.
inline fs::path modulePath(const wchar_t* name) {
    wchar_t path[32768];
    HMODULE module = GetModuleHandleW(name);
    check(module && GetModuleFileNameW(module, path, std::size(path)), "Missing module");
    return path;
}

// One signing key per prepared session. Only its public half survives capture.
// Sign the index of hashes computed directly from memory, never from edited CSVs.
class Archive {
    BCRYPT_KEY_HANDLE key = nullptr;
    Plan plan;
public:
    ~Archive() { if (key) BCryptDestroyKey(key); }

    Plan open(const fs::path& session) {
        fs::path root = fs::path(BLACK_HOLE_REPO) / "benchmarks/results";
        check(session.is_absolute() && session.lexically_normal() == session &&
              fs::equivalent(session.parent_path(), root), "Expected absolute benchmarks/results/<id>");
        checkPath(session);
        plan.session = session;
        plan.id = session.filename().string();
        check(std::regex_match(plan.id, std::regex("[a-zA-Z0-9_-]{1,80}")), "Session ID");
        std::istringstream ticket(readFile(root / ".frame-locks" / plan.id));
        auto field = [&]() {
            std::string line;
            check(bool(std::getline(ticket, line)) && !line.empty(), "Incomplete frame ticket");
            return line;
        };
        // Same field order as frame_capture.ticket(). Reject a mismatched
        // target or scope before consuming the key or creating any raw files.
        check(field() == frameSchema && field() == plan.id, "Session mismatch");
        plan.hash = field();
        check(plan.hash == hexHash(readFile(session / "plan.json")), "PLAN_HASH");
        plan.capture = field();
        plan.mode = field();
        plan.scene = field();
        bool knownScene = plan.scene == "static" || plan.scene == "camera";
#ifdef BLACK_HOLE_AF
        knownScene = knownScene || plan.scene == "path";
        plan.configuration = field();
        plan.flags = field();
        check(plan.flags == gpu_geodesic::flagsFor(plan.configuration), "Frame label/flags mismatch");
        check(field() == plan.cameraPath(), "Frame camera path mismatch");
#endif
        check(knownScene && std::regex_match(plan.capture, std::regex("[0-9a-f]{32}")) &&
              (plan.mode == "timing" || plan.mode == "profile" || plan.mode == "workload"),
              "Frame configuration");
        check(field() == BLACK_HOLE_VARIANT && field() == BLACK_HOLE_TARGET, "Wrong target: " BLACK_HOLE_TARGET);
        check(field() == (plan.mode == "profile" ? b1bench::gpuScope : "none"), "GPU scope mismatch");
        check(field() == BLACK_HOLE_FRAME_ID && std::string(BLACK_HOLE_CONFIG) == "Release" &&
              sizeof(void*) == 8, "Rebuild " BLACK_HOLE_TARGET " x64 Release");
        char computer[MAX_COMPUTERNAME_LENGTH + 1]{};
        DWORD length = sizeof(computer);
        check(GetComputerNameA(computer, &length) && _stricmp(computer, field().c_str()) == 0, "Machine changed");
        auto bin = fs::u8path(field());
        constexpr auto executable = BLACK_HOLE_TARGET ".exe";
        check(bin.filename() == BLACK_HOLE_TARGET && fs::equivalent(bin, fs::current_path()) &&
              fs::equivalent(bin / executable, modulePath(nullptr)) &&
              fs::equivalent(bin / "glew32.dll", modulePath(L"glew32.dll")) &&
              fs::equivalent(bin / "glfw3.dll", modulePath(L"glfw3.dll")), "Wrong runtime directory or DLL");
        for (auto name : {executable, "glew32.dll", "glfw3.dll",
                          "geodesic.comp", "grid.vert", "grid.frag"})
            check(field() == hexHash(readFile(bin / name)), std::string("Runtime changed: ") + name);
        auto blob = readFile(session / "ready.key");
        check(field() == hexHash(blob) && ticket.peek() == EOF, "Frame key");
        check(!fs::exists(session / "index.json") && fs::create_directory(session / "raw"),
              "Session already opened");
        fs::create_directory(session / "raw/frame");
        writeNew(session / "raw/frame/opened.txt", "INCOMPLETE until signed index\n" + plan.capture + "\n");
        check(fs::remove(session / "ready.key"), "Cannot consume frame key");
        auto status = BCryptImportKeyPair(BCRYPT_ECDSA_P256_ALG_HANDLE, nullptr, BCRYPT_ECCPRIVATE_BLOB,
                                          &key, reinterpret_cast<PUCHAR>(blob.data()), ULONG(blob.size()), 0);
        SecureZeroMemory(blob.data(), blob.size());
        check(status == 0, "Cannot import frame key");
        return plan;
    }

    // Startup errors can occur before a frame or even a valid GL context exists.
    // Never attempt to seal a successful run on this path.
    void interrupted(const char* reason) const {
        writeNew(plan.session / "raw/frame/error.txt", std::string(reason) + "\n");
    }

    void finish(const State& state, const Files& files) {
        auto raw = plan.session / "raw/frame";
        check(fs::create_directory(raw / "loaded"), "Existing loaded directory");
        std::ostringstream manifest;
        manifest << R"({"schema":")" << frameSchema << R"(","source":"renderer","capture_mode":"manual",)"
#ifdef BLACK_HOLE_AF
                 << R"("configuration":")" << plan.configuration << R"(","flags":")" << plan.flags
                 << R"(","camera_path":")" << plan.cameraPath() << R"(",)"
#endif
                 << R"("variant":")" << BLACK_HOLE_VARIANT << R"(","target":")" << BLACK_HOLE_TARGET
                 << R"(","build_id":")" << BLACK_HOLE_FRAME_ID
                 << R"(","gpu_scope":")" << (plan.mode == "profile" ? b1bench::gpuScope : "none") << "\","
                 << R"("session_id":")" << plan.id << R"(","capture_id":")" << plan.capture
                 << R"(","mode":")" << plan.mode << R"(","scene":")" << plan.scene
                 << R"(","status":")" << (state.confirmed && state.failure.empty() ? "OK" : "INCOMPLETE")
                 << R"(","reason":")" << state.failure << R"(","artifacts":{)";
        bool first = true;
        for (const auto& [name, bytes] : files) {
            if (name != "opened.txt") writeNew(raw / name, bytes);
            if (!first) manifest << ',';
            manifest << '"' << name << R"(":{"bytes":)" << bytes.size()
                     << R"(,"sha256":")" << hexHash(bytes) << "\"}";
            first = false;
        }
        manifest << "}}\n";
        writeNew(raw / "manifest.json", manifest.str());
        std::string index = "{\"plan_sha256\":\"" + plan.hash + "\",\"manifest_sha256\":\"" +
                            hexHash(manifest.str()) + "\"}\n";
        auto hash = sha256(index);
        unsigned char signature[64]{};
        ULONG size = 0;
        check(BCryptSignHash(key, nullptr, reinterpret_cast<PUCHAR>(hash.data()), ULONG(hash.size()),
                            signature, sizeof(signature), &size, 0) == 0 && size == sizeof(signature),
              "Cannot sign index");
        writeNew(plan.session / "index.sig", {reinterpret_cast<char*>(signature), size});
        writeNew(plan.session / "index.json", index);
    }
};
#else
struct Archive {
    Plan open(const fs::path&) { throw std::runtime_error("Manual frames require MSVC x64 Release"); }
    void interrupted(const char*) const {}
    void finish(const State&, const Files&) {}
};
#endif
} // namespace manual
