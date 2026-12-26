// Native unit tests for the pure C++ helpers in kf_common.h.
// Build: g++ -std=c++20 -I.. tests/test_kf_common.cpp -o test_kf_common
#include "kf_common.h"

#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace {

void expect(bool cond, const char* msg)
{
    if (!cond) {
        std::cerr << "FAIL: " << msg << "\n";
        std::exit(1);
    }
}

void test_sei_roundtrip()
{
    for (uint64_t ts : {uint64_t{0x0102030405060708ull}, uint64_t{1}, uint64_t{0x0000030001000000ull}}) {
        auto nal = kf::make_sei(ts);
        auto parsed = kf::parse_sei_ts(nal);
        expect(parsed.has_value() && *parsed == ts, "SEI timestamp roundtrip");
    }

    std::vector<uint8_t> junk = {0, 0, 1, 0x65, 0x88, 0x84};
    expect(!kf::parse_sei_ts(junk).has_value(), "non-SEI data must not produce a timestamp");
    expect(!kf::parse_sei_ts({}).has_value(), "empty buffer must not produce a timestamp");
}

void test_datagram_fragment_roundtrip()
{
    using namespace kf::datagram;
    FragmentHeader h;
    h.flags = kFlagKeyframe;
    h.group_id = 0x1122334455667788ull;
    h.frame_object_id = 0x0102030405ull;
    h.frag_index = 2;
    h.frag_count = 5;
    h.total_size = 5000;

    std::vector<uint8_t> payload = {0xde, 0xad, 0xbe, 0xef, 0x01, 0x02};
    auto packet = make_fragment(h, payload.data(), payload.size());
    expect(packet.size() == kHeaderSize + payload.size(), "fragment size");

    size_t off = 0;
    auto parsed = parse_fragment(packet.data(), packet.size(), off);
    expect(parsed.has_value(), "fragment parse");
    expect(parsed->flags == h.flags, "fragment flags");
    expect(parsed->group_id == h.group_id, "fragment group id");
    expect(parsed->frame_object_id == h.frame_object_id, "fragment object id");
    expect(parsed->frag_index == h.frag_index && parsed->frag_count == h.frag_count,
           "fragment index/count");
    expect(parsed->total_size == h.total_size, "fragment total size");
    expect(off == kHeaderSize, "payload offset");
    expect(std::vector<uint8_t>(packet.begin() + static_cast<std::ptrdiff_t>(off), packet.end()) == payload,
           "fragment payload");

    expect(!parse_fragment(packet.data(), kHeaderSize - 1, off).has_value(), "truncated header");
    auto bad = packet;
    bad[0] ^= 0xFF;
    expect(!parse_fragment(bad.data(), bad.size(), off).has_value(), "bad magic");
    auto bad_ver = packet;
    bad_ver[4] = 2;
    expect(!parse_fragment(bad_ver.data(), bad_ver.size(), off).has_value(), "bad version");
}

void test_load_frames()
{
    const auto path = std::filesystem::temp_directory_path() / "kf_common_unit_test.h264";
    {
        std::ofstream f(path, std::ios::binary);
        // AUD + IDR (keyframe), then AUD + non-IDR (P/B frame), using 3-byte start codes.
        const uint8_t data[] = {
            0, 0, 1, 0x09, 0xF0,
            0, 0, 1, 0x65, 0x88, 0x84, 0x85, 0x86, 0x87,
            0, 0, 1, 0x09, 0xF0,
            0, 0, 1, 0x41, 0x9A, 0xA1,
        };
        f.write(reinterpret_cast<const char*>(data), sizeof(data));
    }

    auto frames = kf::load_frames(path.string());
    expect(frames.size() == 2, "two synthetic AUD-delimited frames");
    expect(frames[0].keyframe, "first frame is IDR");
    expect(!frames[1].keyframe, "second frame is non-IDR");
    expect(frames[0].sei_pos > 0, "SEI insertion point after AUD");
    expect(frames[1].sei_pos > 0, "SEI insertion point after AUD for P frame");
    expect(frames[0].data.size() > frames[1].data.size(), "IDR frame size");

    std::filesystem::remove(path);
}

}  // namespace

int main()
{
    test_sei_roundtrip();
    test_datagram_fragment_roundtrip();
    test_load_frames();
    std::cout << "test_kf_common: OK\n";
    return 0;
}
