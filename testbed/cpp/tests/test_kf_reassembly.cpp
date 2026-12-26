// Native unit tests for DatagramReassembler in kf_reassembly.h.
#include "kf_reassembly.h"

#include <cstdlib>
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

kf::datagram::FragmentHeader header(uint32_t index, uint32_t count, uint32_t total,
                                    uint8_t flags = 0)
{
    kf::datagram::FragmentHeader h;
    h.flags = flags;
    h.group_id = 7;
    h.frame_object_id = 11;
    h.frag_index = index;
    h.frag_count = count;
    h.total_size = total;
    return h;
}

void test_in_order_and_out_of_order()
{
    kf::DatagramReassembler r;
    size_t dropped = 0;
    const std::string p0 = "abc";
    const std::string p1 = "defg";
    const std::string p2 = "hi";

    auto c1 = r.add(header(1, 3, 9, kf::datagram::kFlagKeyframe), 1, 0, 2000,
                    reinterpret_cast<const uint8_t*>(p1.data()), p1.size(), 10, dropped);
    expect(!c1.has_value(), "first fragment does not complete");
    expect(r.pending_count() == 1, "one pending frame");

    auto c0 = r.add(header(0, 3, 9, kf::datagram::kFlagKeyframe), 1, 0, 2000,
                    reinterpret_cast<const uint8_t*>(p0.data()), p0.size(), 11, dropped);
    expect(!c0.has_value(), "second fragment does not complete");

    // A duplicated fragment must not change the completed payload.
    auto dup = r.add(header(1, 3, 9, kf::datagram::kFlagKeyframe), 1, 0, 2000,
                     reinterpret_cast<const uint8_t*>(p1.data()), p1.size(), 12, dropped);
    expect(!dup.has_value(), "duplicate fragment ignored");

    auto out = r.add(header(2, 3, 9, kf::datagram::kFlagKeyframe), 1, 0, 2000,
                     reinterpret_cast<const uint8_t*>(p2.data()), p2.size(), 13, dropped);
    expect(out.has_value(), "last fragment completes frame");
    expect(out->payload == std::vector<uint8_t>({'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i'}),
           "payload is reassembled in fragment order");
    expect(out->flags == kf::datagram::kFlagKeyframe, "flags preserved");
    expect(out->subgroup_id == 1 && out->priority == 0 && out->ttl == 2000, "metadata preserved");
    expect(dropped == 0, "no drops on valid fragments");
    expect(r.pending_count() == 0, "completed frame removed from pending");
}

void test_invalid_and_conflicting_fragments()
{
    kf::DatagramReassembler r;
    size_t dropped = 0;
    const uint8_t byte = 0x42;

    expect(!r.add(header(0, 0, 1), 0, -1, -1, &byte, 1, 1, dropped).has_value(),
           "frag_count=0 rejected");
    expect(!r.add(header(0, 5000, 1), 0, -1, -1, &byte, 1, 1, dropped).has_value(),
           "frag_count>4096 rejected");
    expect(!r.add(header(2, 2, 2), 0, -1, -1, &byte, 1, 1, dropped).has_value(),
           "frag_index>=frag_count rejected");
    expect(!r.add(header(0, 1, 1), 0, -1, -1, &byte, 2, 1, dropped).has_value(),
           "len>total_size rejected");
    expect(dropped == 4, "invalid fragments count as drops");

    // Conflicting total_size for the same frame discards the pending frame.
    dropped = 0;
    expect(!r.add(header(0, 2, 10), 0, -1, -1, &byte, 1, 1, dropped).has_value(), "first ok");
    expect(!r.add(header(1, 2, 20), 0, -1, -1, &byte, 1, 2, dropped).has_value(),
           "mismatched total_size rejected");
    expect(dropped == 1, "conflicting frame counted as drop");
    expect(r.pending_count() == 0, "conflicting frame removed");
}

void test_reassembly_timeout()
{
    kf::DatagramReassembler r;
    size_t dropped = 0;
    const uint8_t byte = 0x7f;
    expect(!r.add(header(0, 2, 2), 0, -1, -1, &byte, 1, 100, dropped).has_value(), "partial frame");

    expect(r.expire(150, 100) == 0, "frame not expired at last_ns+50");
    expect(r.pending_count() == 1, "frame still pending");
    expect(r.expire(201, 100) == 1, "frame expires after timeout");
    expect(r.pending_count() == 0, "expired frame removed");
}

}  // namespace

int main()
{
    test_in_order_and_out_of_order();
    test_invalid_and_conflicting_fragments();
    test_reassembly_timeout();
    std::cout << "test_kf_reassembly: OK\n";
    return 0;
}
