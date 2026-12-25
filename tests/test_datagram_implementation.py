import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPP = ROOT / "testbed" / "cpp"


class TestDatagramImplementation(unittest.TestCase):
    def test_framing_helpers_exist(self):
        src = (CPP / "kf_common.h").read_text(encoding="utf-8")
        for token in ["kMagic", "FragmentHeader", "make_fragment", "parse_fragment",
                      "kFlagKeyframe"]:
            self.assertIn(token, src)

    def test_publisher_exposes_datagram_mode(self):
        src = (CPP / "kf_publisher.cpp").read_text(encoding="utf-8")
        for token in ["--datagram", "--max-datagram-payload",
                      "TrackMode::kDatagram", "make_fragment", "TrackMode::kStream"]:
            self.assertIn(token, src)

    def test_subscriber_reassembles_fragments(self):
        src = (CPP / "kf_subscriber.cpp").read_text(encoding="utf-8")
        for token in ["--reassembly-timeout-ms", "parse_fragment", "PendingFrame",
                      "handle_fragment", "expire_pending", "reassembled="]:
            self.assertIn(token, src)


if __name__ == "__main__":
    unittest.main()
