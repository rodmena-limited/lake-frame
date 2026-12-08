"""Q2 (gate 2): at least 10,000 seeded inputs per function agree with the pure-Python
models in tests/reference, and with PyPI crc32c and xxhash where they are installed."""
import random

import pytest

import lake_frame as lf
from lake_frame import _ext
from reference import crc32c_model, xxh3_model

try:
    import crc32c as pypi_crc32c
    import xxhash as pypi_xxhash
except ImportError:
    pypi_crc32c = pypi_xxhash = None

N = 10_000
M64 = (1 << 64) - 1
TESTING = lf._build_info()["testing"]
BOUNDARIES = [0, 1, 15, 16, 17, 127, 128, 129, 239, 240, 241, 255, 256, 257, 1023, 1024, 1025, 4095, 4096, 4097]


def lengths(rng, n, big_share=0.05, big_max=4200):
    """Every boundary length first, then mostly short inputs with a share of long ones."""
    out = list(BOUNDARIES)
    while len(out) < n:
        out.append(rng.randrange(241, big_max) if rng.random() < big_share else rng.randrange(0, 241))
    return out


def seeds(rng):
    while True:
        yield 0
        yield M64
        for _ in range(6):
            yield rng.getrandbits(64)


def test_crc32c_model_table_matches_its_bitwise_definition():
    rng = random.Random(1)
    for n in range(0, 80):
        data, start = rng.randbytes(n), rng.getrandbits(32)
        assert crc32c_model.crc32c(data, start) == crc32c_model.crc32c_bitwise(data, start)


def test_crc32c_agrees_with_the_model_on_every_path():
    rng = random.Random(20261208)
    paths = ["soft", lf._build_info()["crc32c_hw"]] if TESTING else []
    compared = 0
    for n in lengths(rng, N):
        data, start = rng.randbytes(n), rng.choice([0, 0xFFFFFFFF, rng.getrandbits(32)])
        expected = crc32c_model.crc32c(data, start)
        assert lf.crc32c(data, start) == expected, (n, start)
        for path in paths:
            assert _ext._crc32c_via(path, data, start) == expected, (path, n, start)
        if pypi_crc32c is not None:
            assert pypi_crc32c.crc32c(data, start) == expected
        compared += 1
    assert compared >= N


def test_crc32c_chaining_on_random_splits():
    rng = random.Random(7)
    for _ in range(2000):
        data = rng.randbytes(rng.randrange(0, 600))
        cut = rng.randrange(0, len(data) + 1)
        assert lf.crc32c(data[cut:], lf.crc32c(data[:cut])) == lf.crc32c(data)


@pytest.mark.parametrize("wide", [False, True], ids=["xxh3_64", "xxh3_128"])
def test_xxh3_one_shot_agrees_with_the_model(wide):
    rng = random.Random(64 + wide)
    seed_iter = seeds(rng)
    ours, model = (lf.xxh3_128, xxh3_model.xxh3_128) if wide else (lf.xxh3_64, xxh3_model.xxh3_64)
    compared = 0
    for n in lengths(rng, N, big_share=0.08, big_max=9000):
        data, seed = rng.randbytes(n), next(seed_iter)
        expected = model(data, seed)
        assert ours(data, seed) == expected, (n, seed)
        if pypi_xxhash is not None:
            theirs = pypi_xxhash.xxh3_128_digest if wide else pypi_xxhash.xxh3_64_intdigest
            assert theirs(data, seed=seed) == expected
        compared += 1
    assert compared >= N


def split_points(rng, n):
    """Cut points that often land on the 256-byte internal buffer and the 1,024-byte block."""
    cuts = set()
    for _ in range(rng.randrange(0, 6)):
        cuts.add(rng.choice([rng.randrange(0, n + 1), min(n, 256 * rng.randrange(1, 5)), min(n, 1024)]))
    return sorted(cuts)


@pytest.mark.parametrize("wide", [False, True], ids=["XXH3_64", "XXH3_128"])
def test_streaming_agrees_with_the_model(wide):
    rng = random.Random(128 + wide)
    seed_iter = seeds(rng)
    cls, model = (lf.XXH3_128, xxh3_model.xxh3_128) if wide else (lf.XXH3_64, xxh3_model.xxh3_64)
    compared = 0
    for n in lengths(rng, N, big_share=0.1, big_max=5000):
        data, seed = rng.randbytes(n), next(seed_iter)
        h = cls(seed)
        prev = 0
        for cut in [*split_points(rng, n), n]:
            h.update(data[prev:cut])
            prev = cut
        expected = model(data, seed)
        got = h.digest() if wide else h.intdigest()
        assert got == expected, (n, seed)
        assert (h.digest() if wide else h.intdigest()) == got  # a digest does not end the stream
        compared += 1
    assert compared >= N


@pytest.mark.parametrize("wide", [False, True], ids=["XXH3_64", "XXH3_128"])
def test_streaming_continues_after_a_digest_and_restarts_after_reset(wide):
    rng = random.Random(9)
    cls, model = (lf.XXH3_128, xxh3_model.xxh3_128) if wide else (lf.XXH3_64, xxh3_model.xxh3_64)
    for _ in range(200):
        seed = rng.getrandbits(64)
        a, b = rng.randbytes(rng.randrange(0, 700)), rng.randbytes(rng.randrange(0, 700))
        h = cls(seed=seed)
        h.update(a)
        assert (h.digest() if wide else h.intdigest()) == model(a, seed)
        h.update(b)
        assert (h.digest() if wide else h.intdigest()) == model(a + b, seed)
        h.reset()
        h.update(b)
        assert (h.digest() if wide else h.intdigest()) == model(b, seed)
