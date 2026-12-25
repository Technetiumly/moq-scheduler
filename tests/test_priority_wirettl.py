import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "testbed" / "cpp"
PATCHES = CPP / "patches"


class TestPriorityAndWireTtl(unittest.TestCase):
    def test_publisher_hybrid_flag(self):
        src = (CPP / "kf_publisher.cpp").read_text(encoding="utf-8")
        self.assertIn("--hybrid", src)
        self.assertIn("frame_datagram", src)
        self.assertIn("opt.hybrid", src)

    def test_libquicr_patch_object_priority_and_ttl_extension(self):
        patch = (PATCHES / "libquicr-priority-hybrid-ttl.patch").read_text(encoding="utf-8")
        for token in [
            "kObjectTtlExtensionType",
            "SetObjectTtlExtension",
            "ObjectTtlFromExtensions",
            "SetDefaultTrackMode",
            "object_priority",
            "picoquic_set_stream_priority",
            "ToPicoquicDataPriority(priority)",
        ]:
            self.assertIn(token, patch)

    def test_laps_patch_propagates_wire_ttl(self):
        patch = (PATCHES / "laps-wire-ttl.patch").read_text(encoding="utf-8")
        for token in [
            "ObjectTtlFromExtensions",
            "subgroup.ttl",
            "fwd_headers.ttl",
            "RelayTtlPolicyEnabled",
            "ForwardPublishedData",
        ]:
            self.assertIn(token, patch)


if __name__ == "__main__":
    unittest.main()
