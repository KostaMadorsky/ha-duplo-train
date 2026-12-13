"""Tests for the LWP3 frames. Loads protocol.py directly, without Home Assistant."""

import importlib.util
from pathlib import Path
import sys
import unittest

_PATH = Path(__file__).parents[1] / "custom_components" / "duplo_train" / "protocol.py"
_spec = importlib.util.spec_from_file_location("duplo_protocol", _PATH)
p = importlib.util.module_from_spec(_spec)
sys.modules["duplo_protocol"] = p
_spec.loader.exec_module(p)


def h(text: str) -> bytes:
    return bytes.fromhex(text)


class OutgoingFrames(unittest.TestCase):
    """Frames match the working 10427 controllers byte for byte."""

    def test_motor(self):
        self.assertEqual(p.motor(50), h("08 00 81 32 11 51 00 32"))
        self.assertEqual(p.motor(-50), h("08 00 81 32 11 51 00 ce"))
        self.assertEqual(p.motor(0), h("08 00 81 32 11 51 00 00"))
        self.assertEqual(p.motor(100), h("08 00 81 32 11 51 00 64"))
        self.assertEqual(p.motor(-100), h("08 00 81 32 11 51 00 9c"))

    def test_motor_clamps(self):
        self.assertEqual(p.motor(150), p.motor(100))
        self.assertEqual(p.motor(-150), p.motor(-100))

    def test_light(self):
        self.assertEqual(p.light("white"), h("0b 00 81 34 11 51 01 04 01 01 00"))
        self.assertEqual(p.light("red"), h("0b 00 81 34 11 51 01 04 01 0c 00"))
        self.assertEqual(p.light("off"), h("0b 00 81 34 11 51 01 04 01 00 00"))

    def test_horn(self):
        self.assertEqual(p.horn(), h("0b 00 81 34 11 51 01 07 01 00 00"))

    def test_star_tile(self):
        # Sent by the DUPLO app after uploading a custom sound.
        self.assertEqual(p.star_tile_sound("custom_sound"), h("0b 00 81 34 11 51 01 06 01 06 00"))
        self.assertEqual(p.star_tile_sound("default"), h("0b 00 81 34 11 51 01 06 01 00 00"))
        self.assertEqual(p.star_tile_event(h("02 a0 03 00")), "lullaby")
        self.assertIsNone(p.star_tile_event(h("01 a0 64 00")))

    def test_sound_upload_frames(self):
        self.assertEqual(p.prepare_sound_upload(), h("0b 00 81 34 11 51 01 05 01 fe ca"))
        self.assertEqual(p.boot_mode(), h("0c 00 10 4c 50 46 32 2d 42 6f 6f 74"))

    def test_battery(self):
        self.assertEqual(p.battery_request(), h("05 00 01 06 05"))
        self.assertEqual(p.battery_enable_updates(), h("05 00 01 06 02"))

    def test_low_voltage_alert(self):
        self.assertEqual(p.low_voltage_alert_enable(), h("05 00 03 01 01"))
        self.assertEqual(p.low_voltage_alert_request(), h("05 00 03 01 03"))

    def test_port_requests(self):
        self.assertEqual(p.port_info_request(0x12), h("05 00 21 12 01"))
        self.assertEqual(p.port_mode_name_request(0x12, 1), h("06 00 22 12 01 00"))
        self.assertEqual(p.input_format_setup(0x36, 0), h("0a 00 41 36 00 01 00 00 00 01"))


class IncomingFrames(unittest.TestCase):
    def test_primary_mac(self):
        # Reply captured from the yellow 10427 train, identical across power cycles.
        msg = p.parse(bytes.fromhex("0b 00 01 0d 06 9c 9a c0 12 34 56"))
        self.assertEqual(msg, p.HubProperty(0x0D, bytes.fromhex("9c9ac0123456")))
        self.assertEqual(p.format_mac(msg.value), "9C:9A:C0:12:34:56")
        self.assertIsNone(p.format_mac(b"\x01\x02"))

    def test_primary_mac_request(self):
        self.assertEqual(p.hub_property_request(p.PROPERTY_PRIMARY_MAC), bytes.fromhex("05 00 01 0d 05"))

    def test_speaker_volume(self):
        # Captured from the yellow train: set, then the hub's reply to a read.
        self.assertEqual(p.speaker_volume(100), bytes.fromhex("06 00 01 12 01 64"))
        self.assertEqual(p.speaker_volume(150), bytes.fromhex("06 00 01 12 01 64"))
        self.assertEqual(p.speaker_volume(-5), bytes.fromhex("06 00 01 12 01 00"))
        msg = p.parse(bytes.fromhex("06 00 01 12 06 32"))
        self.assertEqual(msg, p.HubProperty(p.PROPERTY_SPEAKER_VOLUME, b"\x32"))

    def test_battery(self):
        self.assertEqual(p.parse(h("06 00 01 06 06 4b")), p.Battery(75))

    def test_hub_alert(self):
        self.assertEqual(p.parse(h("06 00 03 01 04 ff")), p.HubAlert(0x01, True))
        self.assertEqual(p.parse(h("06 00 03 01 04 00")), p.HubAlert(0x01, False))

    def test_attached_io(self):
        self.assertEqual(
            p.parse(h("0f 00 04 34 01 5a 00 00 00 00 10 00 00 00 10")),
            p.AttachedIO(0x34, 1, 0x005A),
        )
        self.assertEqual(p.parse(h("07 00 04 10 02 2c 00")), p.AttachedIO(0x10, 2, 0x2C))
        self.assertEqual(p.parse(h("05 00 04 10 00")), p.AttachedIO(0x10, 0, None))

    def test_port_info(self):
        self.assertEqual(
            p.parse(h("0b 00 43 12 01 07 05 1f 00 00 00")),
            p.PortInfo(0x12, 0x07, 5, 0x1F, 0),
        )

    def test_mode_name(self):
        self.assertEqual(
            p.parse(h("11 00 44 12 01 00 43 20 54 41 47 00 00 00 00 00 00")),
            p.PortModeName(0x12, 1, "C TAG"),
        )

    def test_port_value(self):
        msg = p.parse(h("06 00 45 36 d6 ff"))
        self.assertEqual(msg, p.PortValue(0x36, h("d6 ff")))
        self.assertEqual(p.decode_signed(msg.raw), -42)
        self.assertEqual(p.decode_signed(h("2a 00")), 42)
        self.assertEqual(p.decode_signed(h("09")), 9)

    def test_error_and_feedback(self):
        self.assertEqual(p.parse(h("05 00 05 81 06")), p.GenericError(0x81, 0x06))
        self.assertEqual(p.parse(h("05 00 82 32 0a")), p.OutputFeedback(0x32, 0x0A))

    def test_long_length_and_garbage(self):
        self.assertEqual(p.parse(h("86 00 00 01 06 06 4b")), p.Battery(75))
        self.assertIsInstance(p.parse(h("02 00")), p.Unknown)
        self.assertIsInstance(p.parse(h("04 00 43 12")), p.Unknown)


class Discovery(unittest.TestCase):
    def test_system_type(self):
        self.assertEqual(p.system_type(h("00 21 00 00 00 00")), 0x21)
        self.assertIsNone(p.system_type(None))
        self.assertTrue(p.is_duplo(0x21))
        self.assertTrue(p.is_duplo(0x20))
        self.assertFalse(p.is_duplo(0x80))  # Technic hub
        self.assertFalse(p.is_duplo(0x41))  # Powered Up hub



class Tiles(unittest.TestCase):
    def test_codes_measured_on_the_train(self):
        self.assertEqual(
            p.TILE_CODES,
            {1: "lights", 21: "stop", 353: "house", 119: "tree", 324: "star",
             402: "clock", 191: "wrench", 37: "lightning", 321: "water"},
        )

    def test_real_tag_frames(self):
        # Frames captured from the train, 2026-12-12.
        codes = [p.decode_unsigned(p.parse(h(x)).raw) for x in (
            "06 00 45 33 01 00", "06 00 45 33 15 00", "06 00 45 33 61 01",
            "06 00 45 33 77 00", "06 00 45 33 44 01", "06 00 45 33 92 01",
            "06 00 45 33 bf 00", "06 00 45 33 25 00", "06 00 45 33 41 01",
        )]
        self.assertEqual(
            [p.TILE_CODES[c] for c in codes],
            ["lights", "stop", "house", "tree", "star", "clock", "wrench", "lightning", "water"],
        )

    def test_one_event_per_tile(self):
        t = p.TileTracker()
        events = [t.update(v) for v in [0, 21, 21, 353, 353, 999, 21]]
        self.assertEqual([e for e in events if e], ["stop", "house", "unknown", "stop"])


class Events(unittest.TestCase):
    def test_motor_event(self):
        self.assertEqual(p.motor_event(h("01 a0 a9 00")), 69)
        self.assertEqual(p.motor_event(h("01 a0 64 00")), 0)
        self.assertEqual(p.motor_event(h("01 a0 1f 00")), -69)
        self.assertIsNone(p.motor_event(h("00 00 00 00")))


if __name__ == "__main__":
    unittest.main()
