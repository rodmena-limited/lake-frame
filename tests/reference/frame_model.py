"""The MOD-01 frame, written from spec/MODULE-SPEC.md (frame layout, REQ-FRM-003 to
REQ-FRM-008) and the gap answers G2 and G3 in SPECS/1-lake-frame-v1.md.

spec/codec_ref.py is not used: it names a status the spec does not define (gap G5).
The functions return a status name, or None on success, so the tests can compare the
module's exception with the model's status directly.
"""

import struct

from reference.crc32c_model import crc32c

MAGIC = 0x31464B4C  # b"LKF1" read as a little-endian uint32
VERSION = 1
HEADER = 24
MAX_PAYLOAD = 2**32 - 25
COMPRESSED = 0x0001
U32 = 2**32 - 1

DECODE_STATUSES = [
    "ERR_FRAME_TRUNCATED_HEADER",
    "ERR_FRAME_BAD_MAGIC",
    "ERR_FRAME_BAD_VERSION",
    "ERR_FRAME_RESERVED_FLAGS",
    "ERR_FRAME_HEADER_CRC",
    "ERR_FRAME_BAD_PAYLOAD_TYPE",
    "ERR_FRAME_LENGTH",
    "ERR_FRAME_PAYLOAD_TOO_LARGE",
    "ERR_FRAME_TRUNCATED_PAYLOAD",
    "ERR_FRAME_PAYLOAD_CRC",
]

EXCEPTION = {
    **dict.fromkeys(DECODE_STATUSES, ValueError),
    "ERR_FRAME_BAD_ARGUMENT": ValueError,
    "ERR_FRAME_TOO_LARGE": OverflowError,
    "ERR_FRAME_RANGE": OverflowError,
}


def encode_status(payload_len, payload_type, raw_length, flags=0):
    """The status encode_frame and frame_header raise for these arguments, or None.

    Negative integers come first, in argument order (G3: ERR_FRAME_RANGE). Then
    REQ-FRM-004 in the order of lkf_frame_encode_check."""
    if payload_type < 0 or raw_length < 0 or flags < 0:
        return "ERR_FRAME_RANGE"
    if not 1 <= payload_type <= 255 or flags & ~COMPRESSED:
        return "ERR_FRAME_BAD_ARGUMENT"
    if raw_length > U32 or payload_len > MAX_PAYLOAD:
        return "ERR_FRAME_TOO_LARGE"
    if not flags & COMPRESSED and raw_length != payload_len:
        return "ERR_FRAME_BAD_ARGUMENT"
    return None


def pack_header(payload_type, flags, raw_length, payload_length, payload_crc):
    """Header bytes with a correct header CRC, for any field values that fit their widths."""
    first20 = struct.pack("<IBBHIII", MAGIC, VERSION, payload_type, flags, raw_length, payload_length, payload_crc)
    return first20 + struct.pack("<I", crc32c(first20))


def reseal(header20):
    """The first 20 header bytes followed by their CRC: a header whose check 5 passes."""
    return bytes(header20[:20]) + struct.pack("<I", crc32c(bytes(header20[:20])))


def frame_header(payload, payload_type, raw_length, flags=0):
    payload = bytes(payload)
    status = encode_status(len(payload), payload_type, raw_length, flags)
    if status is not None:
        raise EXCEPTION[status](status)
    return pack_header(payload_type, flags, raw_length, len(payload), crc32c(payload))


def encode_frame(payload, payload_type, raw_length, flags=0):
    return frame_header(payload, payload_type, raw_length, flags) + bytes(payload)


def peek(buf):
    """Checks 1 to 7 (REQ-FRM-008): (status, None) or (None, (type, flags, raw, payload_length))."""
    buf = bytes(buf)
    if len(buf) < HEADER:
        return "ERR_FRAME_TRUNCATED_HEADER", None
    magic, version, ptype, flags, raw, plen, _pcrc, hcrc = struct.unpack_from("<IBBHIIII", buf)
    if magic != MAGIC:
        return "ERR_FRAME_BAD_MAGIC", None
    if version != VERSION:
        return "ERR_FRAME_BAD_VERSION", None
    if flags & ~COMPRESSED:
        return "ERR_FRAME_RESERVED_FLAGS", None
    if crc32c(buf[:20]) != hcrc:
        return "ERR_FRAME_HEADER_CRC", None
    if ptype == 0:
        return "ERR_FRAME_BAD_PAYLOAD_TYPE", None
    if plen > MAX_PAYLOAD or (not flags & COMPRESSED and raw != plen):
        return "ERR_FRAME_LENGTH", None
    return None, (ptype, flags, raw, plen)


def decode(buf, max_payload_bytes):
    """All ten checks (REQ-FRM-005): (status, None) or
    (None, (payload_type, flags, raw_length, payload_bytes, consumed))."""
    buf = bytes(buf)
    status, fields = peek(buf)
    if status is not None:
        return status, None
    ptype, flags, raw, plen = fields
    limit = -1 if max_payload_bytes < 0 else min(max_payload_bytes, MAX_PAYLOAD)  # gap G2
    if plen > limit:
        return "ERR_FRAME_PAYLOAD_TOO_LARGE", None
    if len(buf) < HEADER + plen:
        return "ERR_FRAME_TRUNCATED_PAYLOAD", None
    payload = buf[HEADER : HEADER + plen]
    if crc32c(payload) != struct.unpack_from("<I", buf, 16)[0]:
        return "ERR_FRAME_PAYLOAD_CRC", None
    return None, (ptype, flags, raw, payload, HEADER + plen)
