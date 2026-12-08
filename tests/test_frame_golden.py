"""Q1 for the frame: the MOD-01 golden vectors, every truncation and single-bit flip of the
29-byte frame, and crafted headers (with recomputed header CRCs) that reach each check."""
import struct

import pytest

import lake_frame as lf
from reference import frame_model as fm

HELLO = bytes.fromhex("4c4b46310101000005000000050000004cbb719a7ea66bcd68656c6c6f")
EMPTY = bytes.fromhex("4c4b463101010000000000000000000000000000824733ea")
MAX = lf.MAX_PAYLOAD_BYTES


def decode_status(buf, max_payload_bytes=MAX):
    """The status decode_frame raises for buf, checking the exception's type and message."""
    with pytest.raises(ValueError) as caught:
        lf.decode_frame(buf, max_payload_bytes)
    assert type(caught.value) is ValueError
    status = caught.value.status
    assert str(caught.value).startswith(status)
    return status


def test_the_spec_vectors():
    assert lf.encode_frame(b"hello", 0x01, 5) == HELLO
    assert lf.encode_frame(b"", 0x01, 0) == EMPTY
    assert lf.frame_header(b"hello", 0x01, 5) == HELLO[:24]
    assert lf.frame_header(b"", 0x01, 0) == EMPTY


def test_the_model_reproduces_the_spec_vectors():
    assert fm.encode_frame(b"hello", 0x01, 5) == HELLO
    assert fm.encode_frame(b"", 0x01, 0) == EMPTY


@pytest.mark.parametrize(("frame", "payload"), [(HELLO, b"hello"), (EMPTY, b"")], ids=["hello", "empty"])
def test_the_spec_vectors_decode(frame, payload):
    f = lf.decode_frame(frame, MAX)
    assert f == (1, 0, len(payload), f.payload, 24 + len(payload))
    assert bytes(f.payload) == payload
    assert lf.peek_header(frame) == (1, 0, len(payload), len(payload))


@pytest.mark.parametrize("cut", range(len(HELLO)))
def test_every_truncation_is_rejected(cut):
    expected = "ERR_FRAME_TRUNCATED_HEADER" if cut < 24 else "ERR_FRAME_TRUNCATED_PAYLOAD"
    assert decode_status(HELLO[:cut]) == expected == fm.decode(HELLO[:cut], MAX)[0]


@pytest.mark.parametrize("bit", range(len(HELLO) * 8))
def test_every_single_bit_flip_is_rejected_with_the_first_failing_check(bit):
    flipped = bytearray(HELLO)
    flipped[bit // 8] ^= 1 << (bit % 8)
    expected, _ = fm.decode(flipped, MAX)
    assert expected is not None
    assert decode_status(flipped) == expected


def frame(payload=b"hello", ptype=1, flags=0, raw=None, plen=None, pcrc=None):
    """A frame with any field values and a correct header CRC."""
    raw = len(payload) if raw is None else raw
    plen = len(payload) if plen is None else plen
    pcrc = lf.crc32c(payload) if pcrc is None else pcrc
    return fm.pack_header(ptype, flags, raw, plen, pcrc) + payload


def unsealed(buf, offset, mask):
    """buf with one byte XORed by mask (non-zero) and the header CRC left stale."""
    assert mask
    out = bytearray(buf)
    out[offset] ^= mask
    return bytes(out)


# (id, buffer, max_payload_bytes, status). Each row fails exactly the check it names; rows
# marked "order" also fail a later check, to show the earlier one wins.
CRAFTED = [
    ("1 empty", b"", MAX, "ERR_FRAME_TRUNCATED_HEADER"),
    ("1 23 bytes", HELLO[:23], MAX, "ERR_FRAME_TRUNCATED_HEADER"),
    ("2 magic", fm.reseal(b"LKF2" + HELLO[4:20]) + b"hello", MAX, "ERR_FRAME_BAD_MAGIC"),
    ("2 order: magic before crc", unsealed(HELLO, 0, 0xFF), MAX, "ERR_FRAME_BAD_MAGIC"),
    ("3 version 0", fm.reseal(unsealed(HELLO, 4, 1)) + b"hello", MAX, "ERR_FRAME_BAD_VERSION"),
    ("3 version 2", fm.reseal(unsealed(HELLO, 4, 3)) + b"hello", MAX, "ERR_FRAME_BAD_VERSION"),
    ("3 order: version before crc", unsealed(HELLO, 4, 3), MAX, "ERR_FRAME_BAD_VERSION"),
    ("4 flag bit 1", frame(flags=0x0002), MAX, "ERR_FRAME_RESERVED_FLAGS"),
    ("4 flag bit 15", frame(flags=0x8000), MAX, "ERR_FRAME_RESERVED_FLAGS"),
    ("4 order: flags before crc", unsealed(HELLO, 7, 0x80), MAX, "ERR_FRAME_RESERVED_FLAGS"),
    ("5 header crc", unsealed(HELLO, 20, 1), MAX, "ERR_FRAME_HEADER_CRC"),
    ("5 order: crc before type", unsealed(frame(ptype=0), 21, 1), MAX, "ERR_FRAME_HEADER_CRC"),
    ("6 payload type 0", frame(ptype=0), MAX, "ERR_FRAME_BAD_PAYLOAD_TYPE"),
    ("6 order: type before length", frame(ptype=0, raw=6), MAX, "ERR_FRAME_BAD_PAYLOAD_TYPE"),
    ("7 raw != payload, plain", frame(raw=6), MAX, "ERR_FRAME_LENGTH"),
    ("7 payload above max", frame(flags=1, plen=MAX + 1), MAX, "ERR_FRAME_LENGTH"),
    ("7 payload 2^32-1", frame(flags=1, plen=2**32 - 1), MAX, "ERR_FRAME_LENGTH"),
    ("7 order: length before limit", frame(raw=6), 0, "ERR_FRAME_LENGTH"),
    ("8 above the caller's limit", frame(), 4, "ERR_FRAME_PAYLOAD_TOO_LARGE"),
    ("8 negative limit, empty payload", frame(b""), -1, "ERR_FRAME_PAYLOAD_TOO_LARGE"),
    ("8 order: limit before truncation", frame(plen=6, raw=6), 5, "ERR_FRAME_PAYLOAD_TOO_LARGE"),
    ("9 one byte short", frame(plen=6, raw=6), MAX, "ERR_FRAME_TRUNCATED_PAYLOAD"),
    ("9 claims MAX_PAYLOAD_BYTES", frame(flags=1, raw=0, plen=MAX), MAX, "ERR_FRAME_TRUNCATED_PAYLOAD"),
    ("9 order: truncation before crc", frame(plen=6, raw=6, pcrc=0), MAX, "ERR_FRAME_TRUNCATED_PAYLOAD"),
    ("10 payload crc", frame(pcrc=0), MAX, "ERR_FRAME_PAYLOAD_CRC"),
    ("10 payload byte", HELLO[:-1] + b"O", MAX, "ERR_FRAME_PAYLOAD_CRC"),
]


@pytest.mark.parametrize(("buf", "limit", "status"), [row[1:] for row in CRAFTED], ids=[row[0] for row in CRAFTED])
def test_crafted_headers_reach_each_check(buf, limit, status):
    assert fm.decode(buf, limit)[0] == status
    assert decode_status(buf, limit) == status
    check = fm.DECODE_STATUSES.index(status) + 1
    if check <= 7:
        with pytest.raises(ValueError) as caught:
            lf.peek_header(buf)
        assert caught.value.status == status
    else:
        assert lf.peek_header(buf) == fm.peek(buf)[1]


def test_every_decode_status_is_reached():
    assert {row[3] for row in CRAFTED} == set(fm.DECODE_STATUSES)


def test_compressed_frames_carry_their_own_raw_length():
    buf = frame(b"zz", flags=1, raw=1000)
    f = lf.decode_frame(buf, MAX)
    assert (f.payload_type, f.flags, f.raw_length, bytes(f.payload), f.consumed) == (1, 1, 1000, b"zz", 26)
    assert lf.encode_frame(b"zz", 1, 1000, 1) == buf
    assert struct.unpack_from("<I", buf, 8)[0] == 1000
