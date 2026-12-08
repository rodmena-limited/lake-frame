"""Arguments, buffers, errors and objects of the checksum API (REQ-FRM-001, REQ-FRM-002,
REQ-SYS-002, REQ-SYS-003, REQ-SYS-006, REQ-SYS-009, gaps G1 and G4)."""
import array
import contextlib
import copy
import inspect
import mmap
import pickle

import pytest
from cpu import expected_crc_path

import lake_frame as lf
from lake_frame import _ext

TESTING = lf._build_info()["testing"]
needs_hooks = pytest.mark.skipif(not TESTING, reason="test hooks exist in testing builds only")
M64 = (1 << 64) - 1
ONE_SHOTS = [lf.crc32c, lf.xxh3_64, lf.xxh3_128]


@contextlib.contextmanager
def raises_status(exc_type, status):
    """The block raises exactly exc_type, carrying .status and a message that starts with it."""
    with pytest.raises(exc_type) as info:
        yield info
    assert type(info.value) is exc_type
    assert info.value.status == status
    assert str(info.value).startswith(status)


# ---- signatures and argument binding ----


def test_signatures_are_introspectable():
    assert str(inspect.signature(lf.crc32c)) == "(buf, crc=0)"
    assert str(inspect.signature(lf.xxh3_64)) == "(buf, seed=0)"
    assert str(inspect.signature(lf.xxh3_128)) == "(buf, seed=0)"
    assert str(inspect.signature(lf.XXH3_64)) == "(seed=0)"
    assert str(inspect.signature(lf.XXH3_128.update)) == "(self, /, buf)"


def test_keywords_bind_like_positionals():
    assert lf.crc32c(buf=b"abc", crc=5) == lf.crc32c(b"abc", 5)
    assert lf.xxh3_64(seed=9, buf=b"abc") == lf.xxh3_64(b"abc", 9)
    assert lf.xxh3_128(b"abc", seed=9) == lf.xxh3_128(b"abc", 9)
    assert lf.XXH3_64(seed=3).intdigest() == lf.XXH3_64(3).intdigest() == lf.xxh3_64(b"", 3)


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda: lf.crc32c(), "crc32c() missing required argument 'buf'"),
        (lambda: lf.crc32c(b"", 0, 1), "crc32c() takes at most 2 arguments (3 given)"),
        (lambda: lf.crc32c(b"", buf=b""), "crc32c() got multiple values for argument 'buf'"),
        (lambda: lf.crc32c(b"", seed=1), "crc32c() got an unexpected keyword argument 'seed'"),
        (lambda: lf.xxh3_64(b"", crc=1), "xxh3_64() got an unexpected keyword argument 'crc'"),
        (lambda: lf.XXH3_64(1, 2), "XXH3_64() takes at most 1 arguments (2 given)"),
        (lambda: lf.XXH3_128(salt=1), "XXH3_128() got an unexpected keyword argument 'salt'"),
        (lambda: lf.XXH3_64().update(), "update() missing required argument 'buf'"),
    ],
)
def test_bad_argument_lists_raise_type_errors_with_status(call, message):
    with raises_status(TypeError, "ERR_FRAME_TYPE") as caught:
        call()
    assert str(caught.value) == f"ERR_FRAME_TYPE: {message}"


# ---- integer arguments ----


@pytest.mark.parametrize("crc", [-1, 2**32, 2**200, -(2**200)])
def test_crc_outside_uint32_is_a_range_error(crc):
    with raises_status(OverflowError, "ERR_FRAME_RANGE"):
        lf.crc32c(b"", crc)


@pytest.mark.parametrize("call", [lf.xxh3_64, lf.xxh3_128, lambda b, s: lf.XXH3_64(s), lambda b, s: lf.XXH3_128(s)])
@pytest.mark.parametrize("seed", [-1, 2**64, 2**200])
def test_seed_outside_uint64_is_a_range_error(call, seed):
    # REQ-FRM-002: OverflowError outside [0, 2^64 - 1].
    with raises_status(OverflowError, "ERR_FRAME_RANGE"):
        call(b"", seed)


def test_integer_edges_are_accepted():
    assert lf.crc32c(b"x", 0xFFFFFFFF) == lf.crc32c(b"x", 2**32 - 1)
    assert lf.xxh3_64(b"x", M64) != lf.xxh3_64(b"x", 0)
    assert lf.xxh3_64(b"x", True) == lf.xxh3_64(b"x", 1)


class Index:
    def __init__(self, value):
        self.value = value

    def __index__(self):
        return self.value


class BadIndex:
    def __index__(self):
        raise LookupError("from __index__")


def test_objects_with_index_are_integers():
    assert lf.xxh3_64(b"x", Index(5)) == lf.xxh3_64(b"x", 5)
    assert lf.crc32c(b"x", Index(7)) == lf.crc32c(b"x", 7)


def test_an_error_from_index_passes_through_unchanged():
    with pytest.raises(LookupError, match="from __index__") as caught:
        lf.crc32c(b"x", BadIndex())
    assert not hasattr(caught.value, "status")


@pytest.mark.parametrize("value", [1.0, "1", None, b"1"])
def test_non_integers_are_type_errors(value):
    with raises_status(TypeError, "ERR_FRAME_TYPE"):
        lf.xxh3_64(b"x", value)


# ---- buffers (REQ-SYS-002) ----


@pytest.mark.parametrize("fn", ONE_SHOTS)
def test_every_c_contiguous_exporter_is_read_as_its_bytes(fn):
    raw = bytes(range(48))
    arr = array.array("I", raw)
    assert arr.itemsize == 4
    mm = mmap.mmap(-1, len(raw))
    mm.write(raw)
    exporters = [raw, bytearray(raw), memoryview(raw), arr, memoryview(raw).cast("B", (6, 8)), mm]
    try:
        for obj in exporters:
            assert fn(obj) == fn(raw), type(obj)
        assert fn(memoryview(raw)[5:20]) == fn(raw[5:20])
    finally:
        mm.close()


@pytest.mark.parametrize("fn", ONE_SHOTS)
def test_a_strided_buffer_is_a_buffer_error(fn):
    with raises_status(BufferError, "ERR_FRAME_BUFFER"):
        fn(memoryview(b"abcdef")[::2])


def test_a_strided_buffer_is_refused_by_update_too():
    with raises_status(BufferError, "ERR_FRAME_BUFFER"):
        lf.XXH3_64().update(memoryview(bytes(64))[1::3])


@pytest.mark.parametrize("value", ["text", None, 5, [1, 2]])
def test_non_buffers_are_type_errors(value):
    for fn in ONE_SHOTS:
        with raises_status(TypeError, "ERR_FRAME_TYPE"):
            fn(value)


class Exporter:
    def __init__(self, payload):
        self.payload = payload

    def __buffer__(self, flags):
        return memoryview(self.payload)


class BrokenExporter:
    def __buffer__(self, flags):
        raise KeyError("from __buffer__")


def test_python_level_exporters_work_and_their_errors_pass_through():
    assert lf.crc32c(Exporter(b"abc")) == lf.crc32c(b"abc")
    with pytest.raises(KeyError, match="from __buffer__") as caught:
        lf.xxh3_64(BrokenExporter())
    assert not hasattr(caught.value, "status")


# ---- the streaming objects ----


@pytest.mark.parametrize("cls", [lf.XXH3_64, lf.XXH3_128])
def test_streaming_objects_are_final_immutable_and_not_copyable(cls):
    assert cls.__module__ == "lake_frame"
    with pytest.raises(TypeError):
        type("Sub", (cls,), {})
    with pytest.raises(TypeError):
        cls.extra = 1
    h = cls(3)
    assert h.update(b"abc") is None
    for clone in (copy.copy, copy.deepcopy, pickle.dumps):
        with pytest.raises(TypeError):
            clone(h)


@needs_hooks
@pytest.mark.parametrize("cls", [lf.XXH3_64, lf.XXH3_128])
def test_a_failed_state_allocation_is_a_memory_error_with_status(cls):
    _ext._fail_next_alloc()
    with raises_status(MemoryError, "ERR_FRAME_NO_MEMORY"):
        cls()
    assert cls().update(b"after") is None


# ---- thread-state release (REQ-SYS-003, gap G4) and CRC paths (Q6) ----


def release_callers():
    return [lf.crc32c, lf.xxh3_64, lf.xxh3_128, lf.XXH3_64().update, lf.XXH3_128().update]


@needs_hooks
@pytest.mark.parametrize("call", release_callers(), ids=["crc32c", "xxh3_64", "xxh3_128", "XXH3_64", "XXH3_128"])
def test_thread_state_is_released_above_4096_bytes_only(call):
    before = _ext._detach_count()
    call(bytes(4096))
    assert _ext._detach_count() == before
    call(bytes(4097))
    assert _ext._detach_count() == before + 1


@needs_hooks
def test_the_dispatcher_takes_the_hardware_path_the_cpu_reports():
    crc, path = _ext._crc32c_ran(b"123456789")
    assert crc == 0xE3069283
    assert path == lf._build_info()["crc32c_hw"]
    expected = expected_crc_path()
    if expected is None:
        pytest.skip("/proc/cpuinfo does not describe this CPU (emulation)")
    assert path == expected


@needs_hooks
def test_crc32c_via_rejects_an_unknown_path():
    with pytest.raises(ValueError, match="no CRC path nope"):
        _ext._crc32c_via("nope", b"")
