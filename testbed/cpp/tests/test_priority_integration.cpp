// End-to-end native integration test for per-object priority metadata in the
// direct (non-relay) path.
//
// Starts kf_publisher with --mode keyframe --pb-ttl 2000 and a kf-subscriber,
// then asserts the subscriber observes keyframe objects on subgroup 0 with
// priority 0/ttl 5000 and P/B objects on subgroup 1 with priority 127/ttl 2000.
// This exercises the patched libquicr PublishObject/Enqueue path (object
// priority passed into stream creation and enqueue) end to end.
#if defined(__linux__)
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
#include <unistd.h>

#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace {

void expect(bool cond, const char* msg)
{
    if (!cond) {
        throw std::runtime_error(msg);
    }
}

std::string env_or(const char* name, const std::string& fallback)
{
    const char* v = std::getenv(name);
    return (v != nullptr && v[0] != '\0') ? std::string(v) : fallback;
}

std::string home_path(const std::string& rel)
{
    return env_or("HOME", ".") + rel;
}

bool port_in_use(int port)
{
    for (const char* path : {"/proc/net/udp", "/proc/net/udp6"}) {
        std::ifstream f(path);
        std::string line;
        std::getline(f, line);
        while (std::getline(f, line)) {
            std::istringstream is(line);
            std::string slot;
            std::string local;
            is >> slot >> local;
            const auto pos = local.rfind(':');
            if (pos == std::string::npos) {
                continue;
            }
            try {
                if (std::stoi(local.substr(pos + 1), nullptr, 16) == port) {
                    return true;
                }
            } catch (...) {
            }
        }
    }
    return false;
}

bool wait_port(int port, int timeout_ms)
{
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(timeout_ms);
    while (std::chrono::steady_clock::now() < deadline) {
        if (port_in_use(port)) {
            return true;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    return false;
}

pid_t spawn(const std::vector<std::string>& args, const std::string& log_path)
{
    const pid_t pid = fork();
    if (pid != 0) {
        return pid;
    }
    const int fd = open(log_path.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) {
        dup2(fd, STDOUT_FILENO);
        dup2(fd, STDERR_FILENO);
        close(fd);
    }
    std::vector<char*> argv;
    argv.reserve(args.size() + 1);
    for (const auto& a : args) {
        argv.push_back(const_cast<char*>(a.c_str()));
    }
    argv.push_back(nullptr);
    execv(argv[0], argv.data());
    _exit(127);
}

void stop_process(pid_t pid)
{
    if (pid > 0) {
        kill(pid, SIGTERM);
        int status = 0;
        for (int i = 0; i < 30; ++i) {
            if (waitpid(pid, &status, WNOHANG) == pid) {
                return;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
        kill(pid, SIGKILL);
        waitpid(pid, &status, 0);
    }
}

int fail(const std::string& msg, const std::filesystem::path& dir)
{
    std::cerr << "FAIL: " << msg << "\n";
    for (const char* f : {"pub.log", "sub.log"}) {
        std::ifstream in(dir / f);
        if (in) {
            std::cerr << "--- " << f << " ---\n";
            std::string line;
            while (std::getline(in, line)) {
                std::cerr << line << "\n";
            }
        }
    }
    return 1;
}

}  // namespace

int main()
{
    const std::string bin_dir = env_or("KF_BIN", home_path("/moq_bundle/kf-moq/build"));
    const std::string publisher = bin_dir + "/kf_publisher";
    const std::string subscriber = bin_dir + "/kf_subscriber";
    const std::string media = env_or("KF_H264", home_path("/moq_bundle/media/test.h264"));
    const std::string cert = env_or("KF_CERT", home_path("/kf-exp/cert.pem"));
    const std::string key = env_or("KF_KEY", home_path("/kf-exp/key.pem"));

    for (const auto& p : {publisher, subscriber, media, cert, key}) {
        if (!std::filesystem::exists(p)) {
            std::cout << "test_priority_integration: SKIPPED (missing " << p << ")\n";
            return 0;
        }
    }

    const int port = 37000 + (static_cast<int>(getpid()) % 200) * 4;
    char dir_tmpl[] = "/tmp/kf_priority_it_XXXXXX";
    char* dir_c = mkdtemp(dir_tmpl);
    if (dir_c == nullptr) {
        std::cerr << "FAIL: mkdtemp\n";
        return 1;
    }
    const std::filesystem::path dir(dir_c);

    pid_t pub_pid = -1;
    try {
        pub_pid = spawn({publisher, "--h264", media, "--cert", cert, "--key", key,
                         "--port", std::to_string(port), "--mode", "keyframe",
                         "--ns", "test", "--name", "video", "--pb-ttl", "2000",
                         "--duration", "8"},
                        (dir / "pub.log").string());
        if (!wait_port(port, 6000)) {
            stop_process(pub_pid);
            return fail("publisher did not bind", dir);
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(800));

        const pid_t sub = spawn({subscriber, "--uri", "moqt://127.0.0.1:" + std::to_string(port),
                                 "--ns", "test", "--name", "video",
                                 "--out", (dir / "recv.h264").string(),
                                 "--frames", (dir / "frames.csv").string(),
                                 "--objects", (dir / "objects.csv").string(),
                                 "--duration", "4"},
                                (dir / "sub.log").string());
        int status = 0;
        const pid_t done = waitpid(sub, &status, 0);
        if (done != sub || !WIFEXITED(status) || WEXITSTATUS(status) != 0) {
            stop_process(pub_pid);
            return fail("subscriber failed", dir);
        }
        stop_process(pub_pid);

        std::ifstream objects(dir / "objects.csv");
        if (!objects) {
            return fail("missing objects.csv", dir);
        }
        std::string line;
        std::getline(objects, line);  // header
        int kf_ok = 0;
        int pb_ok = 0;
        while (std::getline(objects, line)) {
            std::vector<std::string> cols;
            std::stringstream ss(line);
            std::string col;
            while (std::getline(ss, col, ',')) {
                cols.push_back(col);
            }
            if (cols.size() < 6) {
                continue;
            }
            const int subgroup = std::stoi(cols[3]);
            const int priority = std::stoi(cols[4]);
            const int ttl = std::stoi(cols[5]);
            if (subgroup == 0 && priority == 0 && ttl == 5000) {
                ++kf_ok;
            }
            if (subgroup == 1 && priority == 127 && ttl == 2000) {
                ++pb_ok;
            }
        }
        expect(kf_ok > 0, "no keyframe object with subgroup=0 priority=0 ttl=5000");
        expect(pb_ok > 0, "no P/B object with subgroup=1 priority=127 ttl=2000");
        std::cout << "test_priority_integration: OK (kf=" << kf_ok << ", pb=" << pb_ok << ")\n";
    } catch (const std::exception& e) {
        stop_process(pub_pid);
        return fail(e.what(), dir);
    }
    std::filesystem::remove_all(dir);
    return 0;
}
#else
#include <iostream>
int main()
{
    std::cout << "test_priority_integration: SKIPPED (Linux only)\n";
    return 0;
}
#endif
