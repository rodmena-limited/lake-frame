"""lake-frame (MOD-01 of the lake kernel): the 24-byte self-verifying frame header and the
CRC-32C and XXH3 digests the kernel uses. The frame functions arrive in milestone M2."""

from lake_frame._ext import (
    MAX_FRAME_BYTES,
    MAX_PAYLOAD_BYTES,
    WIRE_VERSION,
    XXH3_64,
    XXH3_128,
    _build_info,
    crc32c,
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
    "__version__",
    "crc32c",
    "xxh3_64",
    "xxh3_128",
]
