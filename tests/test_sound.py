"""Tests for the custom sound image. Loads sound.py directly, without Home Assistant."""

import importlib.util
from pathlib import Path
import sys
import unittest
import zlib

_PATH = Path(__file__).parents[1] / "custom_components" / "duplo_train" / "sound.py"
_spec = importlib.util.spec_from_file_location("duplo_sound", _PATH)
s = importlib.util.module_from_spec(_spec)
sys.modules["duplo_sound"] = s
_spec.loader.exec_module(s)

# The header of the image the DUPLO app sent for a 94,720-sample recording on
# 2026-12-12, with its CRC zeroed. The recording itself isn't kept here.
CAPTURED_HEADER = bytes.fromhex(
    "4c45474f20333300000000000301feffffff1100ffffffffa57201009000000030303031"
    "a47201002c00ffff03feffff5500000001802d7a5db0177d511dec108b4bc821ae48b4af"
    "b05c5aeaded5e28b5ceac7dd1902a88efc53ec239623da8363239069e994644169c0057d"
    "966afae67a5ebb17d14a87e72b52c55863273ad50601feffff2472010000000000020022"
    "008000000000000000010022008000000000720100"
)


class Image(unittest.TestCase):
    def test_header_matches_the_app(self):
        image = s.build_image(bytes([0x80]) * 94720)
        header = bytearray(image[: s.AUDIO_OFFSET])
        header[8:12] = bytes(4)
        self.assertEqual(bytes(header), CAPTURED_HEADER)

    def test_crc(self):
        image = s.build_image(bytes(range(256)) * 10)
        self.assertEqual(int.from_bytes(image[8:12], "little"), zlib.crc32(image[12:]))

    def test_padding_and_limit(self):
        self.assertEqual(len(s.build_image(bytes(100))) - s.AUDIO_OFFSET, 128)
        self.assertEqual(s.pad_audio(bytes(100))[100:], bytes([0x80]) * 28)
        longest = s.build_image(bytes(10**6))
        self.assertEqual(len(longest) - s.AUDIO_OFFSET, s.MAX_SAMPLES)
        self.assertEqual(s.MAX_SAMPLES % 128, 0)
        self.assertLessEqual(s.MAX_SAMPLES, 5 * s.SAMPLE_RATE)
        with self.assertRaises(ValueError):
            s.build_image(b"")

    def test_identify(self):
        # As written to the hub in the capture.
        image = s.build_image(bytes([0x80]) * 94720)
        self.assertEqual(
            s.image_identify(image),
            bytes.fromhex("4c45474f20333300 0301 ffff 1100 a5720100 30303031"),
        )

    def test_blocks(self):
        image = s.build_image(bytes([0x80]) * 94720)
        self.assertEqual(s.block_count(image, 244), 396)
        self.assertEqual(s.block(image, 0, 244)[:8], bytes.fromhex("00000000 4c45474f"))
        last = s.block(image, 395, 244)
        self.assertEqual(last[:4], bytes.fromhex("8b010000"))
        self.assertEqual(len(last), 4 + 85)  # the app sent an 89-byte last block too
        self.assertEqual(b"".join(s.block(image, n, 244)[4:] for n in range(396)), image)

    def test_block_requests(self):
        self.assertEqual(s.parse_block_request(bytes.fromhex("12 00 62 01 00 00")), (0, 0x162))
        self.assertEqual(s.parse_block_request(bytes.fromhex("12 0e 00 00 00 00")), (0x0E, 0))
        self.assertIsNone(s.parse_block_request(bytes.fromhex("04 00")))

    def test_wav_round_trip(self):
        audio = bytes(range(256))
        self.assertEqual(s.from_wav(s.to_wav(audio)), audio)


if __name__ == "__main__":
    unittest.main()
