"""Arguments, buffers, errors and results of the frame functions: REQ-FRM-003, REQ-FRM-004,
REQ-FRM-007, REQ-FRM-008, REQ-FRM-009, REQ-SYS-002, REQ-SYS-003 and gaps G1 to G4."""
import array
import contextlib
import gc
import inspect
import mmap
import tracemalloc

import pytest

import lake_frame as lf
from lake_frame import _ext
from reference import frame_model as fm

TESTING = lf._build_info()["testing"]
needs_hooks = pytest.mark.skipif(not TESTING, reason="test hooks exist in testing builds only")
MAX = lf.MAX_PAYLOAD_BYTES
HELLO = lf.encode_frame(b"hello", 1, 5)


@contextlib.contextmanager
def raises_status(exc_type, status):
    with pytest.raises(exc_type) as info:
        yield info
    assert type(info.value) is exc_type
    assert info.value.status == status
    assert str(info.value).startswith(status)


def test_signatures_are_introspectable():
    assert str(inspect.signature(lf.encode_frame)) == "(payload, payload_type, raw_length, flags=0)"
    assert str(inspect.signature(lf.frame_header)) == "(payload, payload_type, raw_length, flags=0)"
    assert str(inspect.signature(lf.peek_header)) == "(buf)"
    assert str(inspect.signature(lf.decode_frame)) == "(buf, max_payload_bytes)"


def test_keywords_bind_like_positionals():
    assert lf.encode_frame(payload=b"hi", raw_length=2, payload_type=3, flags=0) == lf.encode_frame(b"hi", 3, 2)
    assert lf.decode_frame(max_payload_bytes=10, buf=HELLO) == lf.decode_frame(HELLO, 10)
    assert lf.peek_header(buf=HELLO) == lf.peek_header(HELLO)


# ---- the encoder (REQ-FRM-003, REQ-FRM-004, gap G3) ----


def test_frame_header_is_the_head_of_encode_frame():
    for payload, ptype, raw, flags in [(b"", 1, 0, 0), (b"x" * 5000, 255, 5000, 0), (b"zz", 9, 2**32 - 1, 1)]:
        assert lf.frame_header(payload, ptype, raw, flags) == lf.encode_frame(payload, ptype, raw, flags)[:24]
        assert len(lf.frame_header(payload, ptype, raw, flags)) == 24


ENCODER_ERRORS = [
    ((b"ab", 0, 2), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 256, 2), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 2**70, 2), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 1, 2, 2), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 1, 2, 0x8001), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 1, 2, 2**64), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 1, 3), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 1, 1), ValueError, "ERR_FRAME_BAD_ARGUMENT"),
    ((b"ab", 1, 2**32), OverflowError, "ERR_FRAME_TOO_LARGE"),
    ((b"ab", 1, 2**32, 1), OverflowError, "ERR_FRAME_TOO_LARGE"),
    ((b"ab", 1, 2**100), OverflowError, "ERR_FRAME_TOO_LARGE"),
    ((b"ab", -1, 2), OverflowError, "ERR_FRAME_RANGE"),
    ((b"ab", 1, -2), OverflowError, "ERR_FRAME_RANGE"),
    ((b"ab", 1, 2, -1), OverflowError, "ERR_FRAME_RANGE"),
]


@pytest.mark.parametrize(("args", "exc", "status"), ENCODER_ERRORS)
@pytest.mark.parametrize("fn", [lf.encode_frame, lf.frame_header])
def test_encoder_argument_errors(fn, args, exc, status):
    assert fm.encode_status(len(args[0]), *args[1:]) == status
    with raises_status(exc, status):
        fn(*args)


@pytest.mark.parametrize("fn", [lf.encode_frame, lf.frame_header])
def test_encoder_type_and_buffer_errors(fn):
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        fn("text", 1, 4)
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        fn(b"ab", 1.0, 2)
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        fn(b"ab", 1)
    with raises_status(BufferError, "ERR_FRAME_BUFFER"):
        fn(memoryview(b"abcd")[::2], 1, 2)


def test_typed_payloads_are_framed_as_their_bytes():
    arr = array.array("Q", range(10))
    raw = arr.tobytes()
    assert lf.encode_frame(arr, 4, len(raw)) == lf.encode_frame(raw, 4, len(raw))
    with raises_status(ValueError, "ERR_FRAME_BAD_ARGUMENT"):
        lf.encode_frame(arr, 4, len(arr))  # raw_length counts bytes, not items


def big_mapping(size):
    """An anonymous mapping whose pages are never written, so it costs no memory."""
    try:
        return mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | getattr(mmap, "MAP_NORESERVE", 0))
    except (OSError, OverflowError) as exc:
        pytest.skip(f"cannot map {size} bytes here: {exc}")


@pytest.mark.parametrize("fn", [lf.encode_frame, lf.frame_header])
def test_a_payload_above_max_payload_bytes_is_too_large(fn):
    mm = big_mapping(MAX + 1)
    try:
        with raises_status(OverflowError, "ERR_FRAME_TOO_LARGE"):
            fn(mm, 1, MAX + 1)
    finally:
        mm.close()


def test_frame_header_accepts_a_payload_of_exactly_max_payload_bytes():
    mm = big_mapping(MAX)
    try:
        header = lf.frame_header(mm, 1, MAX)
    finally:
        mm.close()
    assert lf.peek_header(header) == (1, 0, MAX, MAX)
    with raises_status(ValueError, "ERR_FRAME_TRUNCATED_PAYLOAD"):
        lf.decode_frame(header, MAX)


# ---- decode arguments (REQ-SYS-002, gap G2) ----


def test_decode_type_and_buffer_errors():
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        lf.decode_frame("text", MAX)
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        lf.decode_frame(HELLO, 5.0)
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        lf.decode_frame(HELLO)
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        lf.peek_header(None)
    with raises_status(BufferError, "ERR_FRAME_BUFFER"):
        lf.decode_frame(memoryview(HELLO + HELLO)[::2], MAX)
    with raises_status(BufferError, "ERR_FRAME_BUFFER"):
        lf.peek_header(memoryview(HELLO + HELLO)[::2])


@pytest.mark.parametrize(("limit", "ok"), [(5, True), (4, False), (0, False), (-1, False), (-(2**80), False),
                                           (MAX, True), (MAX + 1, True), (2**64, True), (2**200, True)])
def test_max_payload_bytes_takes_any_int(limit, ok):
    if ok:
        assert bytes(lf.decode_frame(HELLO, limit).payload) == b"hello"
    else:
        with raises_status(ValueError, "ERR_FRAME_PAYLOAD_TOO_LARGE"):
            lf.decode_frame(HELLO, limit)


def test_a_negative_limit_refuses_even_an_empty_payload():
    empty = lf.encode_frame(b"", 1, 0)
    assert lf.decode_frame(empty, 0).consumed == 24
    with raises_status(ValueError, "ERR_FRAME_PAYLOAD_TOO_LARGE") as caught:
        lf.decode_frame(empty, -7)
    assert "max_payload_bytes is negative" in str(caught.value)
    with raises_status(ValueError, "ERR_FRAME_PAYLOAD_TOO_LARGE") as caught:
        lf.decode_frame(HELLO, 4)
    assert str(caught.value).endswith("payload_length 5 is above max_payload_bytes 4")


# ---- the result (REQ-FRM-007) ----


def test_frame_is_a_named_tuple():
    f = lf.decode_frame(HELLO, MAX)
    assert type(f) is lf.Frame
    assert isinstance(f, tuple)
    assert len(f) == 5
    payload_type, flags, raw_length, payload, consumed = f
    assert (payload_type, flags, raw_length, consumed) == (1, 0, 5, 29)
    assert payload is f.payload
    assert f == (1, 0, 5, f.payload, 29)
    assert lf.Frame.__module__ == "lake_frame"


def test_payload_is_a_read_only_zero_copy_view_that_keeps_buf_alive():
    buf = bytearray(HELLO + b"trailing bytes")
    f = lf.decode_frame(buf, MAX)
    assert f.consumed == 29  # the trailing bytes are ignored
    view = f.payload
    assert view.readonly and view.format == "B" and view.ndim == 1 and view.nbytes == 5
    assert view.obj is buf  # a view of the caller's object, not of a copy
    with pytest.raises(TypeError):
        view[0] = 0
    buf[24] = ord("j")
    assert bytes(view) == b"jello"  # the caller's writes show through
    with pytest.raises(BufferError):
        buf.append(0)  # the view pins buf
    del buf
    gc.collect()
    assert bytes(view) == b"jello"


def test_the_pin_ends_with_the_view():
    buf = bytearray(HELLO)
    f = lf.decode_frame(buf, MAX)
    f.payload.release()
    del f
    buf.append(0)
    assert len(buf) == 30


def typed_inputs(frame):
    padded = frame + bytes(-len(frame) % 8)
    mm = mmap.mmap(-1, len(padded))
    mm.write(padded)
    return {
        "bytes": padded,
        "bytearray": bytearray(padded),
        "array Q": array.array("Q", padded),
        "2-D view": memoryview(padded).cast("B", (len(padded) // 8, 8)),
        "view of a typed view": memoryview(array.array("I", padded)),
        "mmap": mm,
    }


def test_any_c_contiguous_input_gives_a_flat_byte_payload():
    payload = bytes(range(200))
    frame = lf.encode_frame(payload, 2, 200)
    for name, obj in typed_inputs(frame).items():
        f = lf.decode_frame(obj, MAX)
        assert bytes(f.payload) == payload, name
        assert (f.payload.format, f.payload.ndim, f.payload.readonly) == ("B", 1, True), name
        assert lf.peek_header(obj) == (2, 0, 200, 200), name
        del f
        if isinstance(obj, mmap.mmap):
            obj.close()


class CountingExporter:
    """Gives a valid frame on the first export and garbage on any later one."""

    def __init__(self, frame):
        self.frame = frame
        self.exports = 0

    def __buffer__(self, flags):
        self.exports += 1
        return memoryview(self.frame if self.exports == 1 else bytes(len(self.frame)))


def test_buf_is_exported_once_and_the_checked_bytes_are_the_returned_bytes():
    obj = CountingExporter(HELLO)
    f = lf.decode_frame(obj, MAX)
    assert obj.exports == 1
    assert bytes(f.payload) == b"hello"


class BrokenExporter:
    def __buffer__(self, flags):
        raise KeyError("from __buffer__")


def test_an_exporter_error_passes_through():
    for call in (lambda: lf.decode_frame(BrokenExporter(), MAX), lambda: lf.peek_header(BrokenExporter())):
        with pytest.raises(KeyError, match="from __buffer__") as caught:
            call()
        assert not hasattr(caught.value, "status")


# ---- peek_header (REQ-FRM-008) ----


def test_peek_reads_a_header_without_its_payload():
    big = lf.encode_frame(b"p" * 1000, 3, 1000)
    assert lf.peek_header(big[:24]) == (3, 0, 1000, 1000)
    with raises_status(ValueError, "ERR_FRAME_TRUNCATED_PAYLOAD"):
        lf.decode_frame(big[:24], MAX)


def test_peek_does_not_check_the_payload_crc():
    corrupt = HELLO[:-1] + b"!"
    assert lf.peek_header(corrupt) == (1, 0, 5, 5)
    with raises_status(ValueError, "ERR_FRAME_PAYLOAD_CRC"):
        lf.decode_frame(corrupt, MAX)


# ---- memory and threads (REQ-FRM-009, REQ-SYS-003, gap G4) ----


def test_decoding_a_64_mib_payload_allocates_no_copy():
    frame = lf.encode_frame(bytes(64 << 20), 5, 64 << 20)
    tracemalloc.start()
    try:
        f = lf.decode_frame(frame, MAX)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert f.payload.nbytes == 64 << 20
    assert peak < 64 << 10, peak


@needs_hooks
@pytest.mark.parametrize("name", ["decode_frame", "encode_frame", "frame_header"])
def test_thread_state_is_released_above_4096_payload_bytes_only(name):
    def call(n):
        if name == "decode_frame":
            lf.decode_frame(lf.encode_frame(bytes(n), 1, n), MAX)
        else:
            getattr(lf, name)(bytes(n), 1, n)

    before = _ext._detach_count()
    call(4096)
    after_4096 = _ext._detach_count()
    call(4097)
    # decode_frame's own encode_frame call releases once at 4,097 too
    expected = 2 if name == "decode_frame" else 1
    assert (after_4096 - before, _ext._detach_count() - after_4096) == (0, expected)


@needs_hooks
def test_peek_header_never_releases_the_thread_state():
    frame = lf.encode_frame(bytes(10_000), 1, 10_000)
    before = _ext._detach_count()
    lf.peek_header(frame)
    assert _ext._detach_count() == before
