// Keyframe-aware MoQ publisher (libquicr, server mode, no relay).
//
// Modes:
//   --mode fifo      all frames priority 127, TTL 5000, subgroup 0
//   --mode keyframe  I frames priority 0, TTL 5000, subgroup 0 (closed immediately)
//                    P/B frames priority 127, TTL 500, subgroup 1
//   --pb-drop-cap f  limit the fraction of P/B frames per GOP that get the
//                    short TTL (default 1.0 = all P/B frames, current behavior);
//                    protected P/B frames keep the I-frame TTL
//   --cc name        QUIC congestion control: bbr (default), c4, cubic, newreno
//   --pb-prefix N    publish only the first N P/B frames of each GOP
//                    (dependency-aware prefix truncation; -1 = all frames);
//                    with --adaptive-prefix it is the initial/fallback prefix
//   --adaptive-prefix  at each GOP boundary choose the longest contiguous P/B
//                    prefix whose encoded bytes fit in margin * pacing_rate *
//                    GOP duration (overrides --pb-prefix once a pacing sample
//                    is available; --pb-prefix is the initial fallback)
//   --prefix-margin f  fraction of the estimated link budget usable for a GOP
//                    (default 0.9)
//   --metrics-trace p  write per-sample QUIC metrics (EWMA pressure, cwin,
//                    in-flight, SRTT, pacing rate, lost packets)
//   --prefix-trace p   write per-GOP adaptive prefix decisions
//   --prefix-rate-quantile q  estimate the usable rate as the q-quantile of
//                    recent pacing-rate samples (0 = EWMA, default); a high
//                    quantile ignores transient loss-induced pacing dips

#include <quicr/handlers/publish_track_handler.h>
#include <quicr/session.h>
#include <quicr/session_manager.h>
#include <quicr/utilities/bytes.h>

#include "kf_common.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <deque>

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
    std::string h264 = "/home/lvhaoyin/moq-testbed/media/test.h264";
    std::string cert;
    std::string key;
    std::string ns = "test";
    std::string name = "video";
    std::string mode = "fifo";
    std::string relay;  // if set, run as client publishing to a relay
    std::string trace_path;
    uint16_t port = 33435;
    int fps = 30;
    int duration = 0;
    int i_prio = -1;
    int pb_prio = -1;
    long i_ttl = -1;
    long pb_ttl = -1;
    long pb_sub = -1;
    double pb_drop_cap = 1.0;
    int pb_prefix = -1;
    std::string cc = "bbr";
    bool adaptive_ttl = false;
    bool adaptive_prefix = false;
    double prefix_margin = 0.9;
    std::string metrics_trace;
    std::string prefix_trace;
    double rate_quantile = 0.0;
    bool datagram = false;
    bool hybrid = false;
    int max_datagram_payload = 1100;
};

Options
parse_args(int argc, char** argv)
{
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&]() -> std::string { return (i + 1 < argc) ? argv[++i] : std::string(); };
        if (a == "--h264")
            o.h264 = next();
        else if (a == "--cert")
            o.cert = next();
        else if (a == "--key")
            o.key = next();
        else if (a == "--ns")
            o.ns = next();
        else if (a == "--name")
            o.name = next();
        else if (a == "--mode")
            o.mode = next();
        else if (a == "--relay")
            o.relay = next();
        else if (a == "--trace")
            o.trace_path = next();
        else if (a == "--port")
            o.port = static_cast<uint16_t>(std::stoi(next()));
        else if (a == "--fps")
            o.fps = std::stoi(next());
        else if (a == "--duration")
            o.duration = std::stoi(next());
        else if (a == "--i-prio")
            o.i_prio = std::stoi(next());
        else if (a == "--pb-prio")
            o.pb_prio = std::stoi(next());
        else if (a == "--i-ttl")
            o.i_ttl = std::stol(next());
        else if (a == "--pb-ttl")
            o.pb_ttl = std::stol(next());
        else if (a == "--pb-sub")
            o.pb_sub = std::stol(next());
        else if (a == "--pb-drop-cap")
            o.pb_drop_cap = std::stod(next());
        else if (a == "--cc")
            o.cc = next();
        else if (a == "--pb-prefix")
            o.pb_prefix = std::stoi(next());
        else if (a == "--adaptive-ttl")
            o.adaptive_ttl = true;
        else if (a == "--adaptive-prefix")
            o.adaptive_prefix = true;
        else if (a == "--prefix-margin")
            o.prefix_margin = std::stod(next());
        else if (a == "--metrics-trace")
            o.metrics_trace = next();
        else if (a == "--prefix-trace")
            o.prefix_trace = next();
        else if (a == "--prefix-rate-quantile")
            o.rate_quantile = std::stod(next());
        else if (a == "--datagram")
            o.datagram = true;
        else if (a == "--hybrid")
            o.hybrid = true;
        else if (a == "--max-datagram-payload")
            o.max_datagram_payload = std::stoi(next());
    }
    return o;
}

struct PublisherState
{
    std::mutex mu;
    std::vector<std::shared_ptr<PublishTrackHandler>> handlers;
    uint8_t publisher_priority = 127;
    uint8_t object_priority = 127;
    uint32_t default_ttl = 5000;
    std::atomic<double> pressure_ewma{0.5};
    std::atomic<double> srtt_ms{0.0};
    std::atomic<double> tx_rate_mbps{0.0};
    std::atomic<double> pacing_ewma_mbps{0.0};
    std::atomic<uint64_t> tx_lost_pkts{0};
    std::mutex metrics_mu;
    std::ofstream metrics_trace;
    std::deque<double> rate_samples;
    TrackMode track_mode = TrackMode::kStream;
};

class ServerCallbacks : public Session::Callbacks
{
  public:
    explicit ServerCallbacks(std::shared_ptr<PublisherState> st) : st_(std::move(st)) {}

    Expected<void, Error<ErrorCode>> SetupReceived(const std::shared_ptr<Session>&,
                                                   const SetupAttributes& attrs) override
    {
        std::cerr << "[pub] setup from endpoint=" << attrs.endpoint_id << std::endl;
        return {};
    }

    Reply<SubscribeResponse, RequestErrorCode> SubscribeReceived(const std::shared_ptr<Session>& session,
                                                                 const RequestInfo& request,
                                                                 const FullTrackName& track_full_name,
                                                                 const SubscribeAttributes&) override
    {
        auto handler = PublishTrackHandler::Create(track_full_name,
                                                   st_->track_mode,
                                                   st_->publisher_priority,
                                                   st_->object_priority,
                                                   st_->default_ttl,
                                                   messages::Location{});
        session->BindPublisherTrack(request, handler, false);
        {
            std::lock_guard lk(st_->mu);
            st_->handlers.push_back(handler);
        }
        std::cerr << "[pub] subscriber bound" << std::endl;
        SubscribeResponse resp;
        return resp;
    }

    void MetricsSampled(const std::shared_ptr<Session>&,
                        const ConnectionMetrics& metrics) override
    {
        const auto& q = metrics.quic;
        double pressure = 0.0;
        if (q.tx_cwin_bytes.avg > 0) {
            pressure = static_cast<double>(q.tx_in_transit_bytes.avg) /
                       static_cast<double>(q.tx_cwin_bytes.avg);
        }
        pressure = std::clamp(pressure, 0.0, 1.0);
        const double prev = st_->pressure_ewma.load();
        st_->pressure_ewma.store(prev * 0.7 + pressure * 0.3);
        st_->srtt_ms.store(static_cast<double>(q.srtt_us.avg) / 1000.0);
        const double rate_mbps = static_cast<double>(q.tx_rate_bps.avg) / 1e6;
        st_->tx_rate_mbps.store(rate_mbps);
        const double prev_rate = st_->pacing_ewma_mbps.load();
        st_->pacing_ewma_mbps.store(prev_rate * 0.7 + rate_mbps * 0.3);
        st_->tx_lost_pkts.store(q.tx_lost_pkts);
        std::lock_guard lk(st_->metrics_mu);
        st_->rate_samples.push_back(rate_mbps);
        if (st_->rate_samples.size() > 12) st_->rate_samples.pop_front();
        if (st_->metrics_trace.is_open()) {
            st_->metrics_trace << kf::now_us() << ',' << pressure << ',' << q.tx_cwin_bytes.avg
                               << ',' << q.tx_in_transit_bytes.avg << ','
                               << (static_cast<double>(q.srtt_us.avg) / 1000.0) << ','
                               << rate_mbps << ',' << q.tx_lost_pkts << '\n';
            st_->metrics_trace.flush();
        }
    }

  private:
    std::shared_ptr<PublisherState> st_;
};

class ManagerCallbacks : public SessionManager::Callbacks
{
  public:
    void OnNewServerSession(const std::shared_ptr<Session>&) override
    {
        std::cerr << "[pub] session accepted" << std::endl;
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

        auto frames = kf::load_frames(opt.h264);
        std::cerr << "[pub] loaded " << frames.size() << " frames from " << opt.h264 << std::endl;

        auto st = std::make_shared<PublisherState>();
        st->track_mode = opt.datagram ? TrackMode::kDatagram : TrackMode::kStream;
        if (!opt.metrics_trace.empty()) {
            st->metrics_trace.open(opt.metrics_trace);
            if (st->metrics_trace.is_open()) {
                st->metrics_trace << "ts_us,pressure,cwin_bytes,in_transit_bytes,srtt_ms,"
                                     "pacing_mbps,lost_pkts\n";
                st->metrics_trace.flush();
            }
        }
        auto mgr_cb = std::make_shared<ManagerCallbacks>();
        SessionManager mgr(mgr_cb);
        auto apply_cc = [&](TransportConfig& tc) {
            if (opt.cc == "c4")
                tc.congestion_control = CongestionControl::kC4;
            else if (opt.cc == "cubic")
                tc.congestion_control = CongestionControl::kCubic;
            else if (opt.cc == "newreno")
                tc.congestion_control = CongestionControl::kNewReno;
            else
                tc.congestion_control = CongestionControl::kBbr;
        };

        if (!opt.relay.empty()) {
            // Client mode: publish to a relay (e.g. LAPS).
            ClientConfig ccfg;
            ccfg.connect_uri = opt.relay;
            ccfg.transport_config.tls_cert_filename = "";
            ccfg.transport_config.tls_key_filename = "";
            ccfg.transport_config.tls_root_trust_filename = "";  // empty disables verification
            ccfg.transport_config.time_queue_max_duration = 10000;
            ccfg.transport_config.metrics_sample_ms = 500;
            apply_cc(ccfg.transport_config);
            auto weak = mgr.AddTransport(ccfg, std::make_shared<ServerCallbacks>(st));
            auto session = weak.lock();
            if (!session) {
                std::cerr << "[pub] failed to create client session" << std::endl;
                return 1;
            }
            while (!g_stop && session->GetStatus() != Session::Status::kReady) {
                const auto s = session->GetStatus();
                if (s == Session::Status::kFailedToConnect || s == Session::Status::kNotConnected ||
                    s == Session::Status::kInternalError || s == Session::Status::kInvalidParams) {
                    std::cerr << "[pub] relay connect failed status=" << static_cast<int>(s) << std::endl;
                    return 1;
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(20));
            }
            FullTrackName ftn{ TrackNamespace{ { opt.ns } }, AsOwnedBytes(opt.name) };
            auto handler = PublishTrackHandler::Create(ftn,
                                                       st->track_mode,
                                                       st->publisher_priority,
                                                       st->object_priority,
                                                       st->default_ttl,
                                                       messages::Location{});
            mgr.AddHandler(session, handler);
            {
                std::lock_guard lk(st->mu);
                st->handlers.push_back(handler);
            }
            std::cerr << "[pub] connected to relay=" << opt.relay << " mode=" << opt.mode << " track=" << opt.ns
                      << "/" << opt.name << std::endl;
        } else {
            ServerConfig cfg;
            cfg.endpoint_id = "kf-publisher";
            cfg.server_bind_ip = "0.0.0.0";
            cfg.server_port = opt.port;
            cfg.transport_config.tls_cert_filename = opt.cert;
            cfg.transport_config.tls_key_filename = opt.key;
            cfg.transport_config.time_queue_max_duration = 10000;
            cfg.transport_config.metrics_sample_ms = 500;
            apply_cc(cfg.transport_config);
            mgr.AddTransport(cfg, std::make_shared<ServerCallbacks>(st));
            std::cerr << "[pub] listening port=" << opt.port << " mode=" << opt.mode << " track=" << opt.ns
                      << "/" << opt.name << std::endl;
        }

        std::ofstream trace;
        if (!opt.trace_path.empty()) {
            trace.open(opt.trace_path);
            trace << "ts_us,group_id,object_id,subgroup_id,priority,ttl,keyframe,bytes\n";
        }

        // Wait for at least one subscriber to bind a publish handler.
        // Note: the mutex must NOT be held across the sleep, or the server
        // callback thread (SubscribeReceived locks st->mu) gets starved.
        while (!g_stop) {
            bool ready = false;
            {
                std::lock_guard lk(st->mu);
                for (auto& h : st->handlers) {
                    if (h->CanPublish()) {
                        ready = true;
                        break;
                    }
                }
            }
            if (ready) break;
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }

        uint8_t i_prio = 127, pb_prio = 127;
        uint32_t i_ttl = 5000, pb_ttl = 5000;
        uint64_t i_sub = 0, pb_sub = 0;
        if (opt.mode == "keyframe" || opt.mode == "tune") {
            i_prio = 0;
            pb_prio = 127;
            i_ttl = 5000;
            pb_ttl = 500;
            i_sub = 0;
            pb_sub = 1;
        } else if (opt.mode == "prio") {
            i_prio = 0;
            pb_prio = 127;
            i_ttl = 5000;
            pb_ttl = 5000;
            i_sub = 0;
            pb_sub = 1;
        } else if (opt.mode == "ttl") {
            i_prio = 127;
            pb_prio = 127;
            i_ttl = 5000;
            pb_ttl = 500;
            i_sub = 0;
            pb_sub = 0;
        } else if (opt.mode == "fifo") {
            /* defaults */
        } else {
            std::cerr << "[pub] unknown mode " << opt.mode << std::endl;
            return 2;
        }
        if (opt.i_prio >= 0) i_prio = static_cast<uint8_t>(opt.i_prio);
        if (opt.pb_prio >= 0) pb_prio = static_cast<uint8_t>(opt.pb_prio);
        if (opt.i_ttl >= 0) i_ttl = static_cast<uint32_t>(opt.i_ttl);
        if (opt.pb_ttl >= 0) pb_ttl = static_cast<uint32_t>(opt.pb_ttl);
        if (opt.pb_sub >= 0) pb_sub = static_cast<uint64_t>(opt.pb_sub);
        const bool split = (pb_sub != i_sub);

        int gate_prefix = opt.pb_prefix;
        std::ofstream prefix_trace;
        if (!opt.prefix_trace.empty()) {
            prefix_trace.open(opt.prefix_trace);
            if (prefix_trace.is_open()) {
                prefix_trace << "ts_us,group_id,prefix,rate_mbps,gop_frames,budget_bytes,margin\n";
                prefix_trace.flush();
            }
        }

        // Per-GOP drop-ratio cap: only the last `cap` P/B frames of each group
        // may carry the short TTL; the rest are protected with the I-frame TTL.
        std::vector<uint8_t> short_ttl_ok(frames.size(), 1);
        if (opt.pb_drop_cap < 1.0) {
            std::fill(short_ttl_ok.begin(), short_ttl_ok.end(), 0);
            size_t i = 0;
            while (i < frames.size()) {
                size_t j = i + 1;
                while (j < frames.size() && !frames[j].keyframe) ++j;
                const size_t pb_count = j - i - 1;
                const size_t cap = static_cast<size_t>(
                    std::floor(std::clamp(opt.pb_drop_cap, 0.0, 1.0) * static_cast<double>(pb_count)));
                for (size_t k = i + 1; k < j; ++k) {
                    const size_t pos = k - i;  // 1..pb_count
                    short_ttl_ok[k] = (pos > pb_count - cap) ? 1 : 0;
                }
                i = j;
            }
        }

        const auto period = std::chrono::microseconds(1000000 / opt.fps);
        auto start = std::chrono::steady_clock::now();
        size_t idx = 0;
        uint64_t group_id = 0;
        uint64_t object_id = 0;
        uint64_t prev_group = 0;
        bool have_group = false;

        while (!g_stop) {
            if (opt.duration > 0 && idx >= static_cast<size_t>(opt.duration * opt.fps)) break;
            const auto& fr = frames[idx % frames.size()];

            if (fr.keyframe) {
                if (opt.adaptive_prefix) {
                    double rate_mbps = st->pacing_ewma_mbps.load();
                    if (opt.rate_quantile > 0.0) {
                        std::vector<double> samples;
                        {
                            std::lock_guard lk(st->metrics_mu);
                            samples.assign(st->rate_samples.begin(), st->rate_samples.end());
                        }
                        if (!samples.empty()) {
                            std::sort(samples.begin(), samples.end());
                            const size_t qidx = static_cast<size_t>(std::floor(
                                std::clamp(opt.rate_quantile, 0.0, 1.0) *
                                static_cast<double>(samples.size() - 1) + 0.5));
                            rate_mbps = samples[qidx];
                        }
                    }
                    const size_t base = idx % frames.size();
                    const double i_bytes = static_cast<double>(fr.data.size() + 40);
                    size_t gop_frames = 1;
                    for (size_t k = 1; k < frames.size(); ++k) {
                        if (frames[(base + k) % frames.size()].keyframe) break;
                        ++gop_frames;
                    }
                    double budget_bytes = 0.0;
                    int chosen = opt.pb_prefix;  // initial/fallback prefix
                    if (rate_mbps > 0.0) {
                        const double gop_s = static_cast<double>(gop_frames) /
                                             static_cast<double>(opt.fps);
                        budget_bytes = opt.prefix_margin * (rate_mbps * 1e6 / 8.0) * gop_s;
                        int p = 0;
                        double used = i_bytes;
                        for (size_t k = 1; k < gop_frames; ++k) {
                            const double sz = static_cast<double>(
                                frames[(base + k) % frames.size()].data.size() + 40);
                            if (used + sz <= budget_bytes) {
                                used += sz;
                                ++p;
                            } else {
                                break;  // contiguous decodable prefix only
                            }
                        }
                        chosen = p;
                    }
                    gate_prefix = chosen;
                    if (prefix_trace.is_open()) {
                        const uint64_t gid = group_id + (have_group ? 1 : 0);
                        prefix_trace << kf::now_us() << ',' << gid << ',' << gate_prefix << ','
                                     << rate_mbps << ',' << gop_frames << ',' << budget_bytes
                                     << ',' << opt.prefix_margin << '\n';
                        prefix_trace.flush();
                    }
                }
                if (have_group) {
                    if (!opt.datagram || opt.hybrid) {
                        std::lock_guard lk(st->mu);
                        for (auto& h : st->handlers) {
                            h->EndSubgroup(prev_group, pb_sub, true);
                        }
                    }
                    group_id++;
                    object_id = 0;
                }
            }
            have_group = true;
            prev_group = group_id;

            uint8_t priority;
            uint32_t ttl;
            uint64_t subgroup;
            if (fr.keyframe) {
                priority = i_prio;
                ttl = i_ttl;
                subgroup = i_sub;
            } else {
                priority = pb_prio;
                const bool allow_short = short_ttl_ok[idx % frames.size()] != 0;
                if (allow_short) {
                    if (opt.adaptive_ttl) {
                        const double pressure = st->pressure_ewma.load();
                        const double srtt = st->srtt_ms.load();
                        double dyn = 3200.0 - 2200.0 * pressure;
                        if (srtt > 300.0) dyn -= 600.0;
                        if (srtt > 600.0) dyn -= 600.0;
                        dyn = std::clamp(dyn, 1000.0, 3000.0);
                        ttl = static_cast<uint32_t>(std::lround(dyn));
                    } else {
                        ttl = pb_ttl;
                    }
                } else {
                    ttl = i_ttl;
                }
                subgroup = pb_sub;
            }

            const bool skip_frame = !fr.keyframe && gate_prefix >= 0 &&
                                    object_id > static_cast<uint64_t>(gate_prefix);
            if (!skip_frame) {
            uint64_t ts_us = kf::now_us();
            auto sei = kf::make_sei(ts_us);
            std::vector<uint8_t> payload;
            payload.reserve(fr.data.size() + sei.size());
            payload.insert(payload.end(), fr.data.begin(), fr.data.begin() + static_cast<std::ptrdiff_t>(fr.sei_pos));
            payload.insert(payload.end(), sei.begin(), sei.end());
            payload.insert(payload.end(),
                           fr.data.begin() + static_cast<std::ptrdiff_t>(fr.sei_pos),
                           fr.data.end());

            bool published = false;
            const bool frame_datagram = (opt.datagram || opt.hybrid) && !(opt.hybrid && fr.keyframe);
            if (frame_datagram) {
                const size_t max_payload = static_cast<size_t>(std::max(1, opt.max_datagram_payload));
                const uint32_t frag_count = static_cast<uint32_t>(
                    (payload.size() + max_payload - 1) / max_payload);
                kf::datagram::FragmentHeader fh;
                fh.flags = fr.keyframe ? kf::datagram::kFlagKeyframe : 0;
                fh.group_id = group_id;
                fh.frame_object_id = object_id;
                fh.frag_count = frag_count;
                fh.total_size = static_cast<uint32_t>(payload.size());
                for (uint32_t fi = 0; fi < frag_count; ++fi) {
                    const size_t off = static_cast<size_t>(fi) * max_payload;
                    const size_t len = std::min(max_payload, payload.size() - off);
                    fh.frag_index = fi;
                    auto dgram = kf::datagram::make_fragment(fh, payload.data() + off, len);
                    ObjectHeaders h{};
                    h.group_id = group_id;
                    h.object_id = object_id * 65536ull + fi;
                    h.subgroup_id = 0;
                    h.payload_length = dgram.size();
                    h.priority = priority;
                    h.ttl = ttl;
                    h.status = ObjectStatus::kAvailable;
                    h.track_mode = TrackMode::kDatagram;
                    std::lock_guard lk(st->mu);
                    for (auto& hd : st->handlers) {
                        if (hd->CanPublish()) {
                            auto status = hd->PublishObject(
                                h, BytesSpan(dgram.data(), dgram.size()));
                            if (status == PublishTrackHandler::PublishObjectStatus::kOk) published = true;
                        }
                    }
                }
            } else {
                ObjectHeaders h{};
                h.group_id = group_id;
                h.object_id = object_id;
                h.subgroup_id = subgroup;
                h.payload_length = payload.size();
                h.priority = priority;
                h.ttl = ttl;
                h.status = ObjectStatus::kAvailable;
                h.track_mode = TrackMode::kStream;

                std::lock_guard lk(st->mu);
                for (auto& hd : st->handlers) {
                    if (hd->CanPublish()) {
                        auto status = hd->PublishObject(h, BytesSpan(payload.data(), payload.size()));
                        if (status == PublishTrackHandler::PublishObjectStatus::kOk) published = true;
                    }
                }
            }

            if ((!opt.datagram || opt.hybrid) && split && fr.keyframe) {
                std::lock_guard lk(st->mu);
                for (auto& hd : st->handlers) {
                    hd->EndSubgroup(group_id, i_sub, true);
                }
            }

            if (trace.is_open() && published) {
                trace << ts_us << ',' << group_id << ',' << object_id << ',' << subgroup << ','
                      << static_cast<int>(priority) << ',' << ttl << ',' << (fr.keyframe ? 1 : 0) << ','
                      << payload.size() << '\n';
            }

            }
            object_id++;
            idx++;
            auto target = start + period * idx;
            auto now = std::chrono::steady_clock::now();
            if (target > now) {
                std::this_thread::sleep_until(target);
            } else if (now - target > std::chrono::milliseconds(200)) {
                start = now - period * idx;
            }
        }

        if (!opt.datagram || opt.hybrid) {
            std::lock_guard lk(st->mu);
            for (auto& h : st->handlers) {
                if (split) {
                    h->EndSubgroup(group_id, i_sub, true);
                    h->EndSubgroup(group_id, pb_sub, true);
                } else {
                    h->EndSubgroup(group_id, i_sub, true);
                }
            }
        }
        std::cerr << "[pub] done frames=" << idx << std::endl;
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "[pub] exception: " << e.what() << std::endl;
        return 1;
    }
}
