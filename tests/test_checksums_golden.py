"""Q1: the checksum vectors of Common contract section 3, on every path and API."""
import pytest

import lake_frame as lf
from lake_frame import _ext

TESTING = lf._build_info()["testing"]
needs_hooks = pytest.mark.skipif(not TESTING, reason="test hooks exist in testing builds only")

CRC_VECTOR = (b"123456789", 0xE3069283)
XXH3_64_VECTORS = [(b"", 0x2D06800538D394C2), (b"abc", 0x78AF5F94892F3950)]
XXH3_128_VECTORS = [(b"", "99aa06d3014798d86001c324468d497f"), (b"abc", "06b05ab6733a618578af5f94892f3950")]


def test_crc32c_vector():
    data, expected = CRC_VECTOR
    assert lf.crc32c(data) == expected
    assert lf.crc32c(data, 0) == expected


def test_crc32c_chaining_reproduces_the_vector():
    data, expected = CRC_VECTOR
    for cut in range(len(data) + 1):
        assert lf.crc32c(data[cut:], lf.crc32c(data[:cut])) == expected


@pytest.mark.parametrize(("data", "expected"), XXH3_64_VECTORS)
def test_xxh3_64_vectors(data, expected):
    assert lf.xxh3_64(data) == expected
    h = lf.XXH3_64()
    h.update(data)
    assert h.intdigest() == expected


@pytest.mark.parametrize(("data", "expected"), XXH3_128_VECTORS)
def test_xxh3_128_vectors(data, expected):
    assert lf.xxh3_128(data).hex() == expected
    h = lf.XXH3_128()
    h.update(data)
    assert h.digest().hex() == expected


def test_xxh3_64_is_the_low_half_of_xxh3_128_for_long_input():
    # xxhash_spec.md: for inputs over 240 bytes XXH3-64 is the low half of XXH3-128.
    data = bytes(range(256)) * 4
    assert lf.xxh3_128(data)[8:] == lf.xxh3_64(data).to_bytes(8, "big")


@needs_hooks
@pytest.mark.parametrize("path", ["soft", "sse42", "armv8"])
def test_crc32c_vector_on_each_path(path):
    data, expected = CRC_VECTOR
    got = _ext._crc32c_via(path, data)
    available = path == "soft" or path == lf._build_info()["crc32c_hw"]
    assert (got is not None) is available
    if available:
        assert got == expected
        assert _ext._crc32c_via(path, data[4:], _ext._crc32c_via(path, data[:4])) == expected
