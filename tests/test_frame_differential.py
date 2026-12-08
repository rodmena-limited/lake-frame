"""Q2 (gate 2) for the frame: at least 10,000 seeded inputs each for encode_frame and
frame_header, decode_frame and peek_header, compared with tests/reference/frame_model.py.

Random bytes almost never pass the header CRC, so the decode inputs start from a valid
frame and apply one mutation. Some mutations rewrite a header field and then recompute
the header CRC ("sealed"), which is how inputs reach checks 6 to 10."""
import random
import struct

import pytest

import lake_frame as lf
from reference import frame_model as fm

N = 10_000
MAX = lf.MAX_PAYLOAD_BYTES
INT_EDGES = [-(2**70), -1, 0, 1, 2, 254, 255, 256, 2**16, 2**32 - 1, 2**32, 2**64 - 1, 2**64, 2**100]


def payload_length(rng):
    r = rng.random()
    if r < 0.05:
        return rng.choice([0, 1, 4095, 4096, 4097])
    if r < 0.1:
        return rng.randrange(4097, 9000)
    return rng.randrange(0, 300)


def check_encoder(payload, ptype, raw, flags):
    expected = fm.encode_status(len(payload), ptype, raw, flags)
    for ours, model in ((lf.encode_frame, fm.encode_frame), (lf.frame_header, fm.frame_header)):
        if expected is None:
            assert ours(payload, ptype, raw, flags) == model(payload, ptype, raw, flags)
        else:
            with pytest.raises(fm.EXCEPTION[expected]) as caught:
                ours(payload, ptype, raw, flags)
            assert caught.value.status == expected, (ptype, raw, flags, len(payload))


def test_encoder_agrees_with_the_model():
    rng = random.Random(3)
    outcomes = {}
    for _ in range(N):
        payload = rng.randbytes(payload_length(rng))
        r = rng.random()
        ptype = rng.randrange(1, 256) if r < 0.8 else rng.choice(INT_EDGES)
        flags = rng.choice([0, 1]) if rng.random() < 0.8 else rng.choice([2, 3, 0x8000, 0xFFFF, *INT_EDGES])
        raw = len(payload) if rng.random() < 0.7 else rng.choice([len(payload) + 1, len(payload) - 1, *INT_EDGES])
        check_encoder(payload, ptype, raw, flags)
        status = fm.encode_status(len(payload), ptype, raw, flags)
        outcomes[status] = outcomes.get(status, 0) + 1
    # every outcome is exercised, success included
    assert set(outcomes) == {None, "ERR_FRAME_RANGE", "ERR_FRAME_BAD_ARGUMENT", "ERR_FRAME_TOO_LARGE"}
    assert sum(outcomes.values()) >= N


FIELDS = {"type": (5, "<B"), "flags": (6, "<H"), "raw": (8, "<I"), "plen": (12, "<I"), "pcrc": (16, "<I")}


def mutate(rng, buf):
    """One mutation of a valid frame, and its name."""
    out = bytearray(buf)
    kind = rng.choice(["none", "flip", "byte", "truncate", "trail", "seal", "seal", "seal", "unsealed"])
    if kind == "flip":
        bit = rng.randrange(len(out) * 8)
        out[bit // 8] ^= 1 << (bit % 8)
    elif kind == "byte":
        out[rng.randrange(len(out))] = rng.randrange(256)
    elif kind == "truncate":
        del out[rng.randrange(len(out)) :]
    elif kind == "trail":
        out += rng.randbytes(rng.randrange(1, 40))
    elif kind in ("seal", "unsealed"):
        offset, fmt = FIELDS[rng.choice(list(FIELDS))]
        width = struct.calcsize(fmt)
        edges = [0, 1, 2, 2 ** (8 * width) - 1, len(buf) - 24, len(buf) - 23, len(buf) - 25, MAX, MAX + 1]
        value = rng.choice([v for v in edges if 0 <= v < 2 ** (8 * width)] + [rng.randrange(2 ** (8 * width))])
        struct.pack_into(fmt, out, offset, value)
        if kind == "seal":
            out[:24] = fm.reseal(out[:20])
    return kind, bytes(out)


def max_payload(rng, plen):
    return rng.choice([-(2**65), -1, 0, plen - 1, plen, plen + 1, MAX, MAX + 1, 2**64, 2**100, rng.randrange(MAX)])


def test_decoder_and_peek_agree_with_the_model():
    rng = random.Random(10)
    statuses = {}
    for _ in range(N):
        payload = rng.randbytes(payload_length(rng))
        flags = rng.choice([0, 1])
        raw = len(payload) if flags == 0 else rng.randrange(2**32)
        kind, buf = mutate(rng, fm.encode_frame(payload, rng.randrange(1, 256), raw, flags))
        limit = max_payload(rng, len(payload))

        expected, result = fm.decode(buf, limit)
        if expected is None:
            f = lf.decode_frame(buf, limit)
            assert (f.payload_type, f.flags, f.raw_length, bytes(f.payload), f.consumed) == result, kind
        else:
            with pytest.raises(ValueError) as caught:
                lf.decode_frame(buf, limit)
            assert caught.value.status == expected, (kind, limit)

        peek_status, fields = fm.peek(buf)
        if peek_status is None:
            assert lf.peek_header(buf) == fields
        else:
            with pytest.raises(ValueError) as caught:
                lf.peek_header(buf)
            assert caught.value.status == peek_status
        statuses[expected] = statuses.get(expected, 0) + 1
    # the mutations reach success and every one of the ten checks
    assert set(statuses) == {None, *fm.DECODE_STATUSES}, statuses
    assert sum(statuses.values()) >= N


def test_concatenated_frames_decode_in_sequence():
    rng = random.Random(12)
    for _ in range(200):
        payloads = [rng.randbytes(rng.randrange(0, 200)) for _ in range(rng.randrange(1, 6))]
        stream = memoryview(b"".join(fm.encode_frame(p, 7, len(p)) for p in payloads))
        offset = 0
        for p in payloads:
            f = lf.decode_frame(stream[offset:], MAX)
            assert bytes(f.payload) == p
            offset += f.consumed
        assert offset == len(stream)
