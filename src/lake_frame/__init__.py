"""lake-frame (MOD-01 of the lake kernel): the 24-byte self-verifying frame header and the
CRC-32C and XXH3 digests the kernel uses. The functions arrive in milestones M1 and M2."""

from lake_frame._ext import MAX_FRAME_BYTES, MAX_PAYLOAD_BYTES, WIRE_VERSION, _build_info
from lake_frame._version import __version__

__all__ = ["MAX_FRAME_BYTES", "MAX_PAYLOAD_BYTES", "WIRE_VERSION", "__version__"]
