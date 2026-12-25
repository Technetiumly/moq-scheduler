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

    def test_shaper_ge_loss_patch(self):
        patch = (PATCHES / "moq-shaper-ge-loss.patch").read_text(encoding="utf-8")
        for token in ["loss_burst", "ge_bad", "p_bad_good", "Gilbert"]:
            self.assertIn(token, patch)

    def test_multiflow_runner_uses_shared_netem(self):
        src = (CPP / "server_multiflow_matrix.py").read_text(encoding="utf-8")
        for token in ["PROFILES", "netem", "kf_publisher", "kf_subscriber", "unshare", "bw25"]:
            self.assertIn(token, src)


if __name__ == "__main__":
    unittest.main()
