// Subscriber for the keyframe-aware MoQ publisher (libquicr).
//
// Objects arrive out of order across subgroups, so:
//   - per-object latency is computed at receive time from the SEI timestamp and
//     written to objects.csv (order independent);
//   - frame payloads are buffered and written to recv.h264 in (group_id, object_id)
//     decode order when the run ends.

#include <quicr/handlers/subscribe_track_handler.h>
#include <quicr/session.h>
#include <quicr/session_manager.h>
#include <quicr/utilities/bytes.h>

#include "kf_common.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <thread>
#include <utility>
#include <vector>

using namespace quicr;

namespace {

std::atomic<bool> g_stop{false};

void
handle_signal(int)
{
    g_stop = true;
}

struct Options
{
    std::string uri = "moqt://127.0.0.1:33435";
    std::string ns = "test";
    std::string name = "video";
    std::string out = "recv.h264";
    std::string objects_csv = "objects.csv";
    int duration = 0;
    uint8_t priority = 127;
    int reassembly_timeout_ms = 2000;
};

Options
parse_args(int argc, char** argv)
{
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&]() -> std::string { return (i + 1 < argc) ? argv[++i] : std::string(); };
        if (a == "--uri")
            o.uri = next();
        else if (a == "--ns")
            o.ns = next();
        else if (a == "--name")
            o.name = next();
        else if (a == "--out")
            o.out = next();
        else if (a == "--objects")
            o.objects_csv = next();
        else if (a == "--duration")
            o.duration = std::stoi(next());
        else if (a == "--priority")
            o.priority = static_cast<uint8_t>(std::stoi(next()));
        else if (a == "--reassembly-timeout-ms")
            o.reassembly_timeout_ms = std::stoi(next());
    }
    return o;
}

class SubHandler : public SubscribeTrackHandler
{
  public:
    struct PendingFrame
    {
        uint32_t frag_count = 0;
        uint32_t total_size = 0;
        uint8_t flags = 0;
        uint64_t subgroup_id = 0;
        int priority = -1;
        int ttl = -1;
        uint32_t got = 0;
        uint64_t first_ns = 0;
        uint64_t last_ns = 0;
        std::vector<std::vector<uint8_t>> frags;
        std::vector<uint8_t> have;
    };

    SubHandler(const FullTrackName& ftn,
               uint8_t priority,
               const std::string& out_path,
               const std::string& objects_path,
               int reassembly_timeout_ms = 2000)
      : SubscribeTrackHandler(ftn, priority, messages::GroupOrder::kAscending)
      , out_path_(out_path)
      , objects_(objects_path)
      , reassembly_timeout_ns_(static_cast<uint64_t>(std::max(1, reassembly_timeout_ms)) * 1000000ull)
    {
        objects_ << "ts_ns,group_id,object_id,subgroup_id,priority,ttl,size,sei_us,latency_ms\n";
    }

    void record_object(uint64_t group_id,
                       uint64_t object_id,
                       uint64_t subgroup_id,
                       int priority,
                       int ttl,
                       std::vector<uint8_t> payload,
                       uint64_t ts_ns)
    {
        const uint64_t ts_us = ts_ns / 1000;
        const size_t size = payload.size();
        auto sei = kf::parse_sei_ts(payload);
        int64_t latency_us = -1;
        if (sei.has_value()) {
            latency_us = static_cast<int64_t>(ts_us) - static_cast<int64_t>(*sei);
        }
        objects_ << ts_ns << ',' << group_id << ',' << object_id << ','
                 << subgroup_id << ',' << priority << ',' << ttl << ',' << size
                 << ',' << (sei.has_value() ? static_cast<long long>(*sei) : -1) << ','
                 << (latency_us >= 0 ? static_cast<double>(latency_us) / 1000.0 : -1.0) << '\n';
        objects_.flush();
        buffer_[{group_id, object_id}] = std::move(payload);
        count_++;
        bytes_ += size;
    }

    void handle_fragment(const ObjectHeaders& headers,
                         const kf::datagram::FragmentHeader& fh,
                         const uint8_t* data,
                         size_t len,
                         uint64_t ts_ns)
    {
        if (fh.frag_count == 0 || fh.frag_count > 4096 || fh.frag_index >= fh.frag_count ||
            fh.total_size > 64u * 1024u * 1024u || len > fh.total_size) {
            dropped_++;
            return;
        }
        auto key = std::make_pair(fh.group_id, fh.frame_object_id);
        auto& pf = pending_[key];
        if (pf.frags.empty()) {
            pf.frag_count = fh.frag_count;
            pf.total_size = fh.total_size;
            pf.flags = fh.flags;
            pf.subgroup_id = headers.subgroup_id;
            pf.priority = headers.priority ? static_cast<int>(*headers.priority) : -1;
            pf.ttl = headers.ttl ? static_cast<int>(*headers.ttl) : -1;
            pf.frags.resize(fh.frag_count);
            pf.have.assign(fh.frag_count, 0);
            pf.first_ns = ts_ns;
        }
        if (pf.frag_count != fh.frag_count || pf.total_size != fh.total_size) {
            dropped_++;
            pending_.erase(key);
            return;
        }
        pf.last_ns = ts_ns;
        if (!pf.have[fh.frag_index]) {
            pf.frags[fh.frag_index].assign(data, data + len);
            pf.have[fh.frag_index] = 1;
            pf.got++;
        }
        if (pf.got == pf.frag_count) {
            std::vector<uint8_t> full;
            full.reserve(pf.total_size);
            for (auto& part : pf.frags) full.insert(full.end(), part.begin(), part.end());
            if (full.size() > pf.total_size) full.resize(pf.total_size);
            const auto subgroup = pf.subgroup_id;
            const int priority = pf.priority;
            const int ttl = pf.ttl;
            pending_.erase(key);
            reassembled_++;
            record_object(fh.group_id, fh.frame_object_id, subgroup, priority, ttl,
                          std::move(full), ts_ns);
        }
    }

    void expire_pending(uint64_t now_ns)
    {
        for (auto it = pending_.begin(); it != pending_.end();) {
            if (now_ns > it->second.last_ns + reassembly_timeout_ns_) {
                dropped_++;
                it = pending_.erase(it);
            } else {
                ++it;
            }
        }
    }

    void ObjectReceived(const ObjectHeaders& headers,
                        std::span<const std::uint8_t> data,
                        std::optional<messages::StreamHeaderProperties>) override
    {
        const uint64_t ts_ns = kf::now_ns();
        std::vector<uint8_t> payload(data.begin(), data.end());
        size_t payload_offset = 0;
        auto fh = kf::datagram::parse_fragment(payload.data(), payload.size(), payload_offset);
        if (fh.has_value()) {
            handle_fragment(headers, *fh, payload.data() + payload_offset,
                            payload.size() - payload_offset, ts_ns);
            return;
        }
        const int priority = headers.priority ? static_cast<int>(*headers.priority) : -1;
        const int ttl = headers.ttl ? static_cast<int>(*headers.ttl) : -1;
        record_object(headers.group_id, headers.object_id, headers.subgroup_id,
                      priority, ttl, std::move(payload), ts_ns);
    }

    // Write buffered objects to recv.h264 in (group_id, object_id) decode order.
    void flush_frames()
    {
        std::ofstream out(out_path_, std::ios::binary);
        for (auto& kv : buffer_) {
            const auto& payload = kv.second;
            out.write(reinterpret_cast<const char*>(payload.data()),
                      static_cast<std::streamsize>(payload.size()));
        }
        out.flush();
    }

    size_t count() const { return count_; }
    size_t bytes() const { return bytes_; }
    size_t reassembled() const { return reassembled_; }
    size_t dropped() const { return dropped_; }

  private:
    std::string out_path_;
    std::ofstream objects_;
    std::map<std::pair<uint64_t, uint64_t>, std::vector<uint8_t>> buffer_;
    std::map<std::pair<uint64_t, uint64_t>, PendingFrame> pending_;
    uint64_t reassembly_timeout_ns_ = 2000000000ull;
    size_t count_ = 0;
    size_t bytes_ = 0;
    size_t reassembled_ = 0;
    size_t dropped_ = 0;
};

class ClientCallbacks : public Session::Callbacks
{
  public:
    Expected<void, Error<ErrorCode>> SetupReceived(const std::shared_ptr<Session>&,
                                                   const SetupAttributes& attrs) override
    {
        std::cerr << "[sub] setup from endpoint=" << attrs.endpoint_id << std::endl;
        return {};
    }
};

}  // namespace

int
main(int argc, char** argv)
{
    try {
        auto opt = parse_args(argc, argv);
        std::signal(SIGINT, handle_signal);
        std::signal(SIGTERM, handle_signal);

        ClientConfig config;
        config.connect_uri = opt.uri;
        config.transport_config.tls_cert_filename = "";
        config.transport_config.tls_key_filename = "";
        config.transport_config.tls_root_trust_filename = "";  // empty disables verification
        config.transport_config.time_queue_max_duration = 10000;

        auto cb = std::make_shared<ClientCallbacks>();
        SessionManager mgr;
        auto weak = mgr.AddTransport(config, cb);
        auto session = weak.lock();
        if (!session) {
            std::cerr << "[sub] failed to create session" << std::endl;
            return 1;
        }

        while (!g_stop && session->GetStatus() != Session::Status::kReady) {
            const auto st = session->GetStatus();
            if (st == Session::Status::kFailedToConnect || st == Session::Status::kNotConnected ||
                st == Session::Status::kInternalError || st == Session::Status::kInvalidParams) {
                std::cerr << "[sub] connection failed status=" << static_cast<int>(st) << std::endl;
                return 1;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }

        FullTrackName ftn{ TrackNamespace{ { opt.ns } }, AsOwnedBytes(opt.name) };
        auto handler = std::make_shared<SubHandler>(ftn, opt.priority, opt.out, opt.objects_csv,
                                                    opt.reassembly_timeout_ms);
        mgr.AddHandler(session, handler);

        std::cerr << "[sub] subscribing " << opt.ns << "/" << opt.name << " -> " << opt.out << std::endl;

        auto start = std::chrono::steady_clock::now();
        while (!g_stop) {
            if (opt.duration > 0 &&
                std::chrono::steady_clock::now() - start > std::chrono::seconds(opt.duration)) {
                break;
            }
            handler->expire_pending(kf::now_ns());
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }

        handler->flush_frames();
        std::cerr << "[sub] done objects=" << handler->count() << " bytes=" << handler->bytes()
                  << " reassembled=" << handler->reassembled()
                  << " dropped=" << handler->dropped() << std::endl;
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "[sub] exception: " << e.what() << std::endl;
        return 1;
    }
}
