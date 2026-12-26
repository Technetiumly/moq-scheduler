// Native test for serializing the per-object TTL extension through libquicr's
// ObjectDatagram encoder/decoder (the same path used by PublishObject in
// datagram mode). Requires the patched libquicr headers; skipped if absent.
#if __has_include(<quicr/messages/message_serialisation.h>) && __has_include(<quicr/containers/stream_buffer.h>)
#include <vector>
#include <quicr/containers/stream_buffer.h>
#include <quicr/messages/message_serialisation.h>

#include <cstdlib>
#include <iostream>

namespace {
void expect(bool cond, const char* msg)
{
    if (!cond) {
        std::cerr << "FAIL: " << msg << "\n";
        std::exit(1);
    }
}
}  // namespace

int main()
{
    using namespace quicr;

    messages::ObjectDatagram msg{};
    msg.track_alias = 5;
    msg.group_id = 1234;
    msg.object_id = 7;
    msg.priority = 0;
    Extensions exts;
    SetObjectTtlExtension(exts, 5000);
    msg.extensions = exts;
    msg.payload = Bytes{ 0x00, 0x00, 0x00, 0x01, 0x65 };
    msg.object_status = ObjectStatus::kAvailable;

    Bytes encoded;
    encoded << msg;
    expect(!encoded.empty(), "ObjectDatagram encoded");

    quicr::StreamBuffer<std::uint8_t> sb;
    sb.Push(encoded);
    messages::ObjectDatagram decoded{};
    const bool ok = sb >> decoded;
    expect(ok, "ObjectDatagram decoded");
    expect(decoded.group_id == 1234 && decoded.object_id == 7, "group/object id roundtrip");
    expect(decoded.priority.has_value() && *decoded.priority == 0, "priority roundtrip");
    expect(decoded.payload == msg.payload, "payload roundtrip");
    auto ttl = ObjectTtlFromExtensions(decoded.extensions);
    expect(ttl.has_value() && *ttl == 5000, "TTL extension survives ObjectDatagram serialization");

    std::cout << "test_wire_ttl_serialization: OK\n";
    return 0;
}
#else
#include <iostream>
int main()
{
    std::cout << "test_wire_ttl_serialization: SKIPPED (libquicr headers not available)\n";
    return 0;
}
#endif
