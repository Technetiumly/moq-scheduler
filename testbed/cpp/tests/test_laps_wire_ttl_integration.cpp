// End-to-end native integration test for LAPS wire-TTL propagation.
//
// Starts a local LAPS relay with LAPS_RELAY_TTL_POLICY=0, a kf-publisher in
// keyframe(ttl2000) mode and a kf-subscriber, then asserts that the subscriber
// observes ttl=5000 for keyframe objects and ttl=2000 for P/B objects (the
// values encoded in the 0x7E01 object extension by libquicr and forwarded by
// LAPS without the legacy env mapping).
//
// Paths can be overridden via KF_BIN, LAPS_RELAY, KF_H264, LAPS_CERT, LAPS_KEY.
#if defined(__linux__)
#include <fcntl.h>
#include <signal.h>
#include <sys/wait.h>
#include <unistd.h>

#include <chrono>
#include <cstdlib>
#include <cstring>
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

pid_t spawn(const std::vector<std::string>& args,
            const std::string& log_path,
            bool relay_env)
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
    if (relay_env) {
        setenv("LAPS_RELAY_TTL_POLICY", "0", 1);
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
    for (const char* f : {"relay.log", "pub.log", "sub.log"}) {
        std::ifstream in(dir / f);
        if (in) {
            std::cerr << "--- " << f << " ---\n";
            std::string line;
            std::vector<std::string> tail;
            while (std::getline(in, line)) {
                tail.push_back(line);
                if (tail.size() > 8) {
                    tail.erase(tail.begin());
                }
            }
            for (const auto& l : tail) {
                std::cerr << l << "\n";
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
    const std::string relay = env_or("LAPS_RELAY", home_path("/laps_bundle/laps/build/src/lapsRelay"));
    const std::string media = env_or("KF_H264", home_path("/moq_bundle/media/test.h264"));
    const std::string relay_cert = env_or("LAPS_CERT", home_path("/kf-exp/laps-cert.pem"));
    const std::string relay_key = env_or("LAPS_KEY", home_path("/kf-exp/laps-key.pem"));

    for (const auto& p : {publisher, subscriber, relay, media, relay_cert, relay_key}) {
        if (!std::filesystem::exists(p)) {
            std::cout << "test_laps_wire_ttl_integration: SKIPPED (missing " << p << ")\n";
            return 0;
        }
    }

    const int base = 36500 + (static_cast<int>(getpid()) % 200) * 4;
    const int port = base;
    char dir_tmpl[] = "/tmp/kf_wire_ttl_it_XXXXXX";
    char* dir_c = mkdtemp(dir_tmpl);
    if (dir_c == nullptr) {
        std::cerr << "FAIL: mkdtemp\n";
        return 1;
    }
    const std::filesystem::path dir(dir_c);

    pid_t relay_pid = -1;
    pid_t pub_pid = -1;
    try {
        relay_pid = spawn({relay, "--bind_ip", "127.0.0.1", "--port", std::to_string(port),
                           "--peer_port", std::to_string(base + 2000),
                           "--endpoint_id", "relay-it", "--cert", relay_cert, "--key", relay_key},
                          (dir / "relay.log").string(), true);
        if (!wait_port(port, 6000)) {
            stop_process(relay_pid);
            return fail("relay did not bind", dir);
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(500));

        pub_pid = spawn({publisher, "--h264", media,
                         "--relay", "moqt://127.0.0.1:" + std::to_string(port),
                         "--mode", "keyframe", "--ns", "test", "--name", "video",
                         "--pb-ttl", "2000", "--duration", "8"},
                        (dir / "pub.log").string(), false);
        std::this_thread::sleep_for(std::chrono::milliseconds(1000));

        const int rc = spawn({subscriber, "--uri", "moqt://127.0.0.1:" + std::to_string(port),
                              "--ns", "test", "--name", "video",
                              "--out", (dir / "recv.h264").string(),
                              "--frames", (dir / "frames.csv").string(),
                              "--objects", (dir / "objects.csv").string(),
                              "--duration", "4"},
                             (dir / "sub.log").string(), false);
        int status = 0;
        const pid_t done = waitpid(rc, &status, 0);
        if (done != rc || !WIFEXITED(status) || WEXITSTATUS(status) != 0) {
            stop_process(pub_pid);
            stop_process(relay_pid);
            return fail("subscriber failed", dir);
        }
        stop_process(pub_pid);
        stop_process(relay_pid);

        std::ifstream objects(dir / "objects.csv");
        if (!objects) {
            return fail("missing objects.csv", dir);
        }
        std::string line;
        std::getline(objects, line);  // header
        int kf_rows = 0;
        int pb_rows = 0;
        int kf_priority_ok = 0;
        int pb_priority_ok = 0;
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
            const int priority = std::stoi(cols[4]);
            const int ttl = std::stoi(cols[5]);
            if (ttl == 5000) {
                ++kf_rows;
                if (priority == 0) {
                    ++kf_priority_ok;
                }
            } else if (ttl == 2000) {
                ++pb_rows;
                if (priority == 127) {
                    ++pb_priority_ok;
                }
            }
        }
        expect(kf_rows > 0, "no keyframe row with ttl=5000 reached subscriber");
        expect(pb_rows > 0, "no P/B row with ttl=2000 reached subscriber");
        expect(kf_priority_ok > 0, "keyframe priority=0 not preserved");
        expect(pb_priority_ok > 0, "P/B priority=127 not preserved");
        std::cout << "test_laps_wire_ttl_integration: OK (kf_rows=" << kf_rows
                  << ", pb_rows=" << pb_rows << ")\n";
    } catch (const std::exception& e) {
        stop_process(pub_pid);
        stop_process(relay_pid);
        return fail(e.what(), dir);
    }
    std::filesystem::remove_all(dir);
    return 0;
}
#else
#include <iostream>
int main()
{
    std::cout << "test_laps_wire_ttl_integration: SKIPPED (Linux only)\n";
    return 0;
}
#endif
