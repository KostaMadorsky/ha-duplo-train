"""Custom sounds for the DUPLO train's purple tile.

Pure Python with no Home Assistant imports, so it can be unit tested on its own.

The LEGO DUPLO app sends a recording to the train as a TI OAD image over the
hub's OAD service. The format and the exchange below were read from a phone
capture of the app uploading a sound on 2026-12-12; ``build_image`` rebuilds
that captured image byte for byte from its audio.

The image is the OAD header, a fixed security segment (the app sends the same
85 bytes with every sound, so the hub doesn't check it against the audio), a
contiguous segment with an asset table, and the audio: unsigned 8-bit mono PCM
at 22,050 Hz, at most 5 seconds, padded to a multiple of 128 samples.
"""

from __future__ import annotations

import io
import struct
import wave
import zlib

SAMPLE_RATE = 22050
PAD_TO = 128
# The app records at most 5 seconds.
MAX_SAMPLES = (SAMPLE_RATE * 5) // PAD_TO * PAD_TO
SILENCE = 0x80

OAD_SERVICE_UUID = "f000ffc0-0451-4000-b000-000000000000"
OAD_IDENTIFY_UUID = "f000ffc1-0451-4000-b000-000000000000"
OAD_BLOCK_UUID = "f000ffc2-0451-4000-b000-000000000000"
OAD_CONTROL_UUID = "f000ffc5-0451-4000-b000-000000000000"

# OAD control point commands and replies.
OAD_GET_SW_VERSION = 0x10
OAD_GET_BLOCK_SIZE = 0x01
OAD_START = 0x03
OAD_ENABLE_IMAGE = 0x04
OAD_FINISH = 0x05
OAD_BLOCK_REQUEST = 0x12
OAD_STATUS_OK = 0x00
OAD_STATUS_COMPLETE = 0x0E

# Everything before the audio, as the app builds it. The length fields and the
# CRC are filled in by build_image.
_HEADER = bytes.fromhex(
    "4c45474f20333300"  # image id "LEGO 33"
    "00000000"  # CRC32 of everything from offset 12
    "0301"  # BIM version 3, metadata version 1
    "feff"
    "ffff"  # copy and CRC status, set by the hub
    "1100"  # image type 0x11 (asset), image number 0
    "ffffffff"
    "00000000"  # image length
    "90000000"  # program entry
    "30303031"  # software version "0001"
    "00000000"  # image end: length - 1
    "2c00"  # header length
    "ffff"
    # Security segment, the same in every image the app sends.
    "03feffff55000000"
    "01802d7a5db0177d511dec108b4bc821ae48b4afb05c5aeaded5e28b5ceac7dd1902a88e"
    "fc53ec239623da8363239069e994644169c0057d966afae67a5ebb17d14a87e72b52c558"
    "63273ad506"
    # Contiguous segment: type 1, payload length, start address 0.
    "01feffff00000000"
    "00000000"
    # Asset table: an empty slot 2, then slot 1 holding the sound at 22,050 Hz.
    "020022008000000000000000"
    "010022008000000000000000"
)
_CRC_AT = 0x08
_CRC_FROM = 0x0C
_IMAGE_LENGTH_AT = 0x18
_IMAGE_END_AT = 0x24
_SEGMENT_START = 0x81
_SEGMENT_LENGTH_AT = 0x85
_AUDIO_LENGTH_AT = 0xA1
AUDIO_OFFSET = 0xA5
assert len(_HEADER) == AUDIO_OFFSET


def pad_audio(pcm: bytes, fill: int = SILENCE) -> bytes:
    """Trim to the longest sound the train takes and pad to a multiple of 128 samples."""
    pcm = bytes(pcm[:MAX_SAMPLES])
    if remainder := len(pcm) % PAD_TO:
        pcm += bytes([fill]) * (PAD_TO - remainder)
    return pcm


def build_image(pcm: bytes) -> bytes:
    """The OAD image for unsigned 8-bit 22,050 Hz audio."""
    audio = pad_audio(pcm)
    if not audio:
        raise ValueError("The sound is empty")
    image = bytearray(_HEADER + audio)
    total = len(image)
    struct.pack_into("<I", image, _IMAGE_LENGTH_AT, total)
    struct.pack_into("<I", image, _IMAGE_END_AT, total - 1)
    struct.pack_into("<I", image, _SEGMENT_LENGTH_AT, total - _SEGMENT_START)
    struct.pack_into("<I", image, _AUDIO_LENGTH_AT, len(audio))
    struct.pack_into("<I", image, _CRC_AT, zlib.crc32(image[_CRC_FROM:]))
    return bytes(image)


def image_identify(image: bytes) -> bytes:
    """The 22-byte image identify payload written before the blocks.

    Image id, BIM and metadata versions, copy and CRC status, image type and
    number, length and software version, taken from the image header.
    """
    return image[0:8] + image[0x0C:0x0E] + image[0x10:0x14] + image[0x18:0x1C] + image[0x20:0x24]


def block(image: bytes, number: int, block_size: int) -> bytes:
    """Block ``number``: its number (u32 LE), then up to block_size - 4 bytes of the image."""
    data_size = block_size - 4
    start = number * data_size
    return struct.pack("<I", number) + image[start : start + data_size]


def block_count(image: bytes, block_size: int) -> int:
    data_size = block_size - 4
    return (len(image) + data_size - 1) // data_size


def parse_block_request(data: bytes) -> tuple[int, int] | None:
    """(status, block number) from a control point notification, or None."""
    if len(data) >= 6 and data[0] == OAD_BLOCK_REQUEST:
        return data[1], int.from_bytes(data[2:6], "little")
    return None


def to_wav(pcm: bytes) -> bytes:
    """A WAV file of the audio, for listening to it in a browser."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(1)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(pcm)
    return buf.getvalue()


def from_wav(data: bytes) -> bytes:
    """The audio of an 8-bit mono 22,050 Hz WAV file, as the library stores it."""
    with wave.open(io.BytesIO(data), "rb") as src:
        if (src.getnchannels(), src.getsampwidth(), src.getframerate()) != (1, 1, SAMPLE_RATE):
            raise ValueError("The sound must be 8-bit mono 22,050 Hz")
        return src.readframes(src.getnframes())
