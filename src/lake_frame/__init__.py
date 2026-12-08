"""lake-frame (MOD-01 of the lake kernel): the 24-byte self-verifying frame header and the
CRC-32C and XXH3 digests the kernel uses."""

from lake_frame._ext import (
    MAX_FRAME_BYTES,
    MAX_PAYLOAD_BYTES,
    WIRE_VERSION,
    XXH3_64,
    XXH3_128,
    Frame,
    _build_info,
    crc32c,
    decode_frame,
    encode_frame,
    frame_header,
    peek_header,
    xxh3_64,
    xxh3_128,
)
from lake_frame._version import __version__

__all__ = [
    "MAX_FRAME_BYTES",
    "MAX_PAYLOAD_BYTES",
    "WIRE_VERSION",
    "XXH3_64",
    "XXH3_128",
    "Frame",
    "__version__",
    "crc32c",
    "decode_frame",
    "encode_frame",
    "frame_header",
    "peek_header",
    "xxh3_64",
    "xxh3_128",
]
