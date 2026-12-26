// Native test for the libquicr per-object TTL extension (0x7E01).
// Compiles against the patched libquicr headers installed on the server; on a
// machine without libquicr headers it reports SKIPPED instead of failing.
#if __has_include(<quicr/messages/object.h>)
#include <vector>
#include <quicr/messages/object.h>

#include <cstdlib>
#include <iostream>
#include <optional>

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
    quicr::Extensions exts;
    quicr::SetObjectTtlExtension(exts, 2000);
    auto ttl = quicr::ObjectTtlFromExtensions(exts);
    expect(ttl.has_value() && *ttl == 2000, "TTL extension roundtrip 2000");

    quicr::SetObjectTtlExtension(exts, 5000);
    expect(quicr::ObjectTtlFromExtensions(exts).value_or(0) == 5000, "TTL extension update");

    // Unknown extension types must not affect TTL parsing.
    exts[0x1234] = { { 1, 2, 3 } };
    expect(quicr::ObjectTtlFromExtensions(exts).value_or(0) == 5000, "unknown extension ignored");

    // Boundary values and malformed values.
    quicr::Extensions low;
    quicr::SetObjectTtlExtension(low, 0);
    expect(quicr::ObjectTtlFromExtensions(low).value_or(1) == 0, "TTL 0");
    quicr::Extensions high;
    quicr::SetObjectTtlExtension(high, 65535);
    expect(quicr::ObjectTtlFromExtensions(high).value_or(0) == 65535, "TTL 65535");

    quicr::Extensions bad;
    bad[quicr::kObjectTtlExtensionType] = { { 1 } };
    expect(!quicr::ObjectTtlFromExtensions(bad).has_value(), "malformed TTL length ignored");
    quicr::Extensions empty;
    expect(!quicr::ObjectTtlFromExtensions(empty).has_value(), "missing TTL extension");
    expect(!quicr::ObjectTtlFromExtensions(std::nullopt).has_value(), "null extension");

    std::cout << "test_wire_ttl: OK\n";
    return 0;
}
#else
#include <iostream>
int main()
{
    std::cout << "test_wire_ttl: SKIPPED (libquicr header not available)\n";
    return 0;
}
#endif
