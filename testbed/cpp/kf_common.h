#pragma once

#include <chrono>
#include <cstdint>
#include <fstream>
#include <iterator>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace kf {

inline uint64_t now_us()
{
    using namespace std::chrono;
    return static_cast<uint64_t>(duration_cast<microseconds>(system_clock::now().time_since_epoch()).count());
}

inline uint64_t now_ns()
{
    using namespace std::chrono;
    return static_cast<uint64_t>(duration_cast<nanoseconds>(system_clock::now().time_since_epoch()).count());
}

// UUID "MOQTEST-LATENCY!" (16 bytes), shared with analysis/latency_parse.py
inline constexpr uint8_t kUuid[16] = {
    'M', 'O', 'Q', 'T', 'E', 'S', 'T', '-', 'L', 'A', 'T', 'E', 'N', 'C', 'Y', '!'
};

inline std::vector<uint8_t> make_sei(uint64_t ts_us)
{
    std::vector<uint8_t> rbsp;
    rbsp.reserve(2 + 16 + 8 + 1);
    rbsp.push_back(5);   // payload_type = user_data_unregistered
    rbsp.push_back(24);  // payload_size = 16 UUID + 8 timestamp
    rbsp.insert(rbsp.end(), kUuid, kUuid + 16);
    for (int i = 7; i >= 0; --i) {
        rbsp.push_back(static_cast<uint8_t>((ts_us >> (8 * i)) & 0xFF));
    }
    rbsp.push_back(0x80);  // rbsp_trailing_bits

    // emulation prevention
    std::vector<uint8_t> out;
    out.reserve(rbsp.size() + 4);
    int zeros = 0;
    for (uint8_t b : rbsp) {
        if (zeros >= 2 && b <= 3) {
            out.push_back(3);
            zeros = 0;
        }
        out.push_back(b);
        zeros = (b == 0) ? zeros + 1 : 0;
    }

    std::vector<uint8_t> nal = {0x00, 0x00, 0x00, 0x01, 0x06};
    nal.insert(nal.end(), out.begin(), out.end());
    return nal;
}

struct Frame {
    std::vector<uint8_t> data;
    size_t sei_pos = 0;  // insert SEI after the AUD NAL (or at 0)
    bool keyframe = false;
};

inline std::vector<Frame> load_frames(const std::string& path)
{
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        throw std::runtime_error("cannot open " + path);
    }
    std::vector<uint8_t> data((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    const size_t n = data.size();

    std::vector<size_t> positions;
    for (size_t i = 0; i + 3 < n;) {
        if (data[i] == 0 && data[i + 1] == 0 && data[i + 2] == 1) {
            positions.push_back(i);
            i += 3;
        } else {
            ++i;
        }
    }

    std::vector<size_t> bounds = {0};
    for (size_t p : positions) {
        if (p > 0 && p + 3 < n && (data[p + 3] & 0x1F) == 9) {  // AUD
            if (p != bounds.back()) bounds.push_back(p);
        }
    }
    bounds.push_back(n);

    std::vector<Frame> frames;
    for (size_t bi = 0; bi + 1 < bounds.size(); ++bi) {
        Frame fr;
        fr.data.assign(data.begin() + bounds[bi], data.begin() + bounds[bi + 1]);

        std::vector<size_t> lpos;
        for (size_t j = 0; j + 3 < fr.data.size();) {
            if (fr.data[j] == 0 && fr.data[j + 1] == 0 && fr.data[j + 2] == 1) {
                lpos.push_back(j);
                j += 3;
            } else {
                ++j;
            }
        }
        for (size_t k = 0; k < lpos.size(); ++k) {
            size_t lp = lpos[k];
            if (lp + 3 < fr.data.size() && (fr.data[lp + 3] & 0x1F) == 9) {
                fr.sei_pos = (k + 1 < lpos.size()) ? lpos[k + 1] : fr.data.size();
                break;
            }
        }
        for (size_t lp : lpos) {
            if (lp + 3 < fr.data.size() && (fr.data[lp + 3] & 0x1F) == 5) {  // IDR
                fr.keyframe = true;
                break;
            }
        }
        frames.push_back(std::move(fr));
    }
    return frames;
}

// Find the latency SEI in a received frame and return its timestamp (µs), if present.
inline std::optional<uint64_t> parse_sei_ts(const std::vector<uint8_t>& data)
{
    const size_t n = data.size();
    for (size_t i = 0; i + 4 < n;) {
        if (data[i] == 0 && data[i + 1] == 0 && data[i + 2] == 1) {
            size_t nal = i + 3;
            uint8_t typ = data[nal] & 0x1F;
            if (typ == 6) {
                size_t end = n;
                for (size_t j = nal + 1; j + 3 <= n; ++j) {
                    if (data[j] == 0 && data[j + 1] == 0 && data[j + 2] == 1) {
                        end = j;
                        break;
                    }
                }
                std::vector<uint8_t> rbsp;
                rbsp.reserve(end - nal);
                int zeros = 0;
                for (size_t j = nal + 1; j < end; ++j) {
                    uint8_t b = data[j];
                    if (zeros >= 2 && b == 3) {
                        zeros = 0;
                        continue;
                    }
                    rbsp.push_back(b);
                    zeros = (b == 0) ? zeros + 1 : 0;
                }
                if (rbsp.size() >= 2 + 24 && rbsp[0] == 5 && rbsp[1] >= 24) {
                    bool uuid_ok = true;
                    for (int k = 0; k < 16; ++k) {
                        if (rbsp[2 + k] != kUuid[k]) {
                            uuid_ok = false;
                            break;
                        }
                    }
                    if (uuid_ok) {
                        uint64_t ts = 0;
                        for (int k = 0; k < 8; ++k) {
                            ts = (ts << 8) | rbsp[18 + k];
                        }
                        return ts;
                    }
                }
            }
            i = nal + 1;
        } else {
            ++i;
        }
    }
    return std::nullopt;
}


// Application-level fragmentation for MoQ datagram objects (QUIC DATAGRAM is
// limited to ~1280 bytes and cannot carry a whole video frame).
namespace datagram {

inline constexpr uint32_t kMagic = 0x4B464447u;  // "KFDG"
inline constexpr uint8_t kVersion = 1;
inline constexpr uint8_t kFlagKeyframe = 0x01;
inline constexpr size_t kHeaderSize = 4 + 1 + 1 + 8 + 8 + 4 + 4 + 4;

struct FragmentHeader
{
    uint8_t flags = 0;
    uint64_t group_id = 0;
    uint64_t frame_object_id = 0;
    uint32_t frag_index = 0;
    uint32_t frag_count = 0;
    uint32_t total_size = 0;
};

inline void put_u32(std::vector<uint8_t>& out, uint32_t v)
{
    for (int i = 3; i >= 0; --i) out.push_back(static_cast<uint8_t>((v >> (8 * i)) & 0xFF));
}
inline void put_u64(std::vector<uint8_t>& out, uint64_t v)
{
    for (int i = 7; i >= 0; --i) out.push_back(static_cast<uint8_t>((v >> (8 * i)) & 0xFF));
}
inline uint32_t get_u32(const uint8_t* p)
{
    return (static_cast<uint32_t>(p[0]) << 24) | (static_cast<uint32_t>(p[1]) << 16) |
           (static_cast<uint32_t>(p[2]) << 8) | static_cast<uint32_t>(p[3]);
}
inline uint64_t get_u64(const uint8_t* p)
{
    uint64_t v = 0;
    for (int i = 0; i < 8; ++i) v = (v << 8) | p[i];
    return v;
}

inline std::vector<uint8_t> make_fragment(const FragmentHeader& h, const uint8_t* data, size_t len)
{
    std::vector<uint8_t> out;
    out.reserve(kHeaderSize + len);
    put_u32(out, kMagic);
    out.push_back(kVersion);
    out.push_back(h.flags);
    put_u64(out, h.group_id);
    put_u64(out, h.frame_object_id);
    put_u32(out, h.frag_index);
    put_u32(out, h.frag_count);
    put_u32(out, h.total_size);
    out.insert(out.end(), data, data + len);
    return out;
}

inline std::optional<FragmentHeader> parse_fragment(const uint8_t* data,
                                                    size_t len,
                                                    size_t& payload_offset)
{
    if (len < kHeaderSize || get_u32(data) != kMagic || data[4] != kVersion) {
        return std::nullopt;
    }
    FragmentHeader h;
    h.flags = data[5];
    h.group_id = get_u64(data + 6);
    h.frame_object_id = get_u64(data + 14);
    h.frag_index = get_u32(data + 22);
    h.frag_count = get_u32(data + 26);
    h.total_size = get_u32(data + 30);
    payload_offset = kHeaderSize;
    return h;
}

}  // namespace datagram

}  // namespace kf
