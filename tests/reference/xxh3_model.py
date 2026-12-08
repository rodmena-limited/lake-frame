"""XXH3-64 and XXH3-128 with a seed, written from xxHash's doc/xxhash_spec.md (v0.8.4).

Section and function names follow that document. The model is for testing only: it is
slow, and it shares no code with the vendored xxhash.h.
"""

M64 = (1 << 64) - 1
M32 = (1 << 32) - 1

PRIME32_1 = 0x9E3779B1
PRIME32_2 = 0x85EBCA77
PRIME32_3 = 0xC2B2AE3D
PRIME64_1 = 0x9E3779B185EBCA87
PRIME64_2 = 0xC2B2AE3D27D4EB4F
PRIME64_3 = 0x165667B19E3779F9
PRIME64_4 = 0x85EBCA77C2B2AE63
PRIME64_5 = 0x27D4EB2F165667C5
PRIME_MX1 = 0x165667919E3779F9
PRIME_MX2 = 0x9FB21C651E98DF25

DEFAULT_SECRET = bytes.fromhex(
    "b8fe6c3923a44bbe7c01812cf721ad1cded46de9839097db7240a4a4b7b3671f"
    "cb79e64eccc0e578825ad07dccff7221b8084674f743248ee03590e6813a264c"
    "3c2852bb91c300cb88d0658b1b532ea371644897a20df94e3819ef46a9deacd8"
    "a8fa763fe39c343ff9dcbbc7c70b4f1d8a51e04bcdb45931c89f7ec9d9787364"
    "eac5ac8334d3ebc3c581a0fffa1363eb170ddd51b7f0da49d316552629d4689e"
    "2b16be587d47a1fc8ff8b8d17ad031ce45cb3a8f95160428afd7fbcabb4b407e"
)
assert len(DEFAULT_SECRET) == 192


def _u32(b, off):
    return int.from_bytes(b[off : off + 4], "little")


def _u64(b, off):
    return int.from_bytes(b[off : off + 8], "little")


def _bswap32(x):
    return int.from_bytes(x.to_bytes(4, "little"), "big")


def _bswap64(x):
    return int.from_bytes(x.to_bytes(8, "little"), "big")


def _rotl32(x, r):
    return ((x << r) | (x >> (32 - r))) & M32


def _rotl64(x, r):
    return ((x << r) | (x >> (64 - r))) & M64


def _mul128_fold64(a, b):
    p = a * b
    return (p & M64) ^ (p >> 64)


def avalanche(x):
    x ^= x >> 37
    x = (x * PRIME_MX1) & M64
    return x ^ (x >> 32)


def avalanche_xxh64(x):
    x ^= x >> 33
    x = (x * PRIME64_2) & M64
    x ^= x >> 29
    x = (x * PRIME64_3) & M64
    return x ^ (x >> 32)


def derive_secret(seed):
    words = [_u64(DEFAULT_SECRET, 8 * i) for i in range(24)]
    for i in range(12):
        words[2 * i] = (words[2 * i] + seed) & M64
        words[2 * i + 1] = (words[2 * i + 1] - seed) & M64
    return b"".join(w.to_bytes(8, "little") for w in words)


# ---- small inputs (0 to 16 bytes) ----


def _small(data, seed, wide):
    s, n = DEFAULT_SECRET, len(data)
    if n == 0:
        lo = avalanche_xxh64(seed ^ _u64(s, 56) ^ _u64(s, 64))
        if not wide:
            return lo
        return (avalanche_xxh64(seed ^ _u64(s, 64) ^ _u64(s, 72)), avalanche_xxh64(seed ^ _u64(s, 80) ^ _u64(s, 88)))
    if n <= 3:
        combined = data[n - 1] | (n << 8) | (data[0] << 16) | (data[n >> 1] << 24)
        lo = (((_u32(s, 0) ^ _u32(s, 4)) + seed) & M64) ^ combined
        if not wide:
            return avalanche_xxh64(lo)
        hi = (((_u32(s, 8) ^ _u32(s, 12)) - seed) & M64) ^ _rotl32(_bswap32(combined), 13)
        return (avalanche_xxh64(lo), avalanche_xxh64(hi))
    if n <= 8:
        first, last = _u32(data, 0), _u32(data, n - 4)
        modified_seed = seed ^ (_bswap32(seed & M32) << 32)
        if not wide:
            combined = last | (first << 32)
            v = (((_u64(s, 8) ^ _u64(s, 16)) - modified_seed) & M64) ^ combined
            v ^= _rotl64(v, 49) ^ _rotl64(v, 24)
            v = (v * PRIME_MX2) & M64
            v ^= (v >> 35) + n
            v = (v * PRIME_MX2) & M64
            return v ^ (v >> 28)
        combined = first | (last << 32)
        v = (((_u64(s, 16) ^ _u64(s, 24)) + modified_seed) & M64) ^ combined
        m = v * ((PRIME64_1 + (n << 2)) & M64)
        hi, lo = m >> 64, m & M64
        hi = (hi + (lo << 1)) & M64
        lo ^= hi >> 3
        lo ^= lo >> 35
        lo = (lo * PRIME_MX2) & M64
        lo ^= lo >> 28
        return (lo, avalanche(hi))
    first, last = _u64(data, 0), _u64(data, n - 8)
    if not wide:
        lo = (((_u64(s, 24) ^ _u64(s, 32)) + seed) & M64) ^ first
        hi = (((_u64(s, 40) ^ _u64(s, 48)) - seed) & M64) ^ last
        m = lo * hi
        v = (n + _bswap64(lo) + hi + ((m & M64) ^ (m >> 64))) & M64
        return avalanche(v)
    val1 = (((_u64(s, 32) ^ _u64(s, 40)) - seed) & M64) ^ first ^ last
    val2 = (((_u64(s, 48) ^ _u64(s, 56)) + seed) & M64) ^ last
    m = val1 * PRIME64_1
    lo = ((m & M64) + ((n - 1) << 54)) & M64
    hi = ((m >> 64) + ((val2 >> 32) << 32) + (val2 & M32) * PRIME32_2) & M64
    lo ^= _bswap64(hi)
    m2 = lo * PRIME64_2
    lo = m2 & M64
    hi = ((m2 >> 64) + hi * PRIME64_2) & M64
    return (avalanche(lo), avalanche(hi))


# ---- medium inputs (17 to 240 bytes) ----


def _mix_step(data, off, secret_off, seed):
    s = DEFAULT_SECRET
    a = _u64(data, off) ^ ((_u64(s, secret_off) + seed) & M64)
    b = _u64(data, off + 8) ^ ((_u64(s, secret_off + 8) - seed) & M64)
    return _mul128_fold64(a, b)


def _mix_two_chunks(acc, data, off1, off2, secret_off, seed):
    acc[0] = (acc[0] + _mix_step(data, off1, secret_off, seed)) & M64
    acc[1] = (acc[1] + _mix_step(data, off2, secret_off + 16, seed)) & M64
    acc[0] ^= (_u64(data, off2) + _u64(data, off2 + 8)) & M64
    acc[1] ^= (_u64(data, off1) + _u64(data, off1 + 8)) & M64


def _medium(data, seed, wide):
    n = len(data)
    if not wide:
        acc = (n * PRIME64_1) & M64
        if n <= 128:
            for i in range((n - 1) >> 5, -1, -1):
                acc = (acc + _mix_step(data, i * 16, i * 32, seed)) & M64
                acc = (acc + _mix_step(data, n - i * 16 - 16, i * 32 + 16, seed)) & M64
        else:
            for i in range(8):
                acc = (acc + _mix_step(data, i * 16, i * 16, seed)) & M64
            acc = avalanche(acc)
            for i in range(8, n >> 4):
                acc = (acc + _mix_step(data, i * 16, (i - 8) * 16 + 3, seed)) & M64
            acc = (acc + _mix_step(data, n - 16, 119, seed)) & M64
        return avalanche(acc)
    acc = [(n * PRIME64_1) & M64, 0]
    if n <= 128:
        for i in range((n - 1) >> 5, -1, -1):
            _mix_two_chunks(acc, data, i * 16, n - i * 16 - 16, i * 32, seed)
    else:
        for i in range(4):
            _mix_two_chunks(acc, data, i * 32, i * 32 + 16, i * 32, seed)
        acc = [avalanche(acc[0]), avalanche(acc[1])]
        for i in range(4, n >> 5):
            _mix_two_chunks(acc, data, i * 32, i * 32 + 16, (i - 4) * 32 + 3, seed)
        _mix_two_chunks(acc, data, n - 16, n - 32, 103, (-seed) & M64)
    lo = (acc[0] + acc[1]) & M64
    hi = (acc[0] * PRIME64_1 + acc[1] * PRIME64_4 + ((n - seed) & M64) * PRIME64_2) & M64
    return (avalanche(lo), (-avalanche(hi)) & M64)


# ---- large inputs (more than 240 bytes) ----


def _accumulate(acc, data, off, secret, secret_off):
    for i in range(8):
        lane = _u64(data, off + 8 * i)
        v = lane ^ _u64(secret, secret_off + 8 * i)
        acc[i ^ 1] = (acc[i ^ 1] + lane) & M64
        acc[i] = (acc[i] + (v & M32) * (v >> 32)) & M64


def _scramble(acc, secret):
    for i in range(8):
        a = acc[i]
        a ^= a >> 47
        a ^= _u64(secret, len(secret) - 64 + 8 * i)
        acc[i] = (a * PRIME32_1) & M64


def _final_merge(acc, init, secret, secret_off):
    result = init
    for i in range(4):
        result = (
            result
            + _mul128_fold64(acc[2 * i] ^ _u64(secret, secret_off + 16 * i), acc[2 * i + 1] ^ _u64(secret, secret_off + 16 * i + 8))
        ) & M64
    return avalanche(result)


def _large(data, seed, wide):
    secret = DEFAULT_SECRET if seed == 0 else derive_secret(seed)
    n = len(data)
    stripes_per_block = (len(secret) - 64) // 8
    block = 64 * stripes_per_block
    acc = [PRIME32_3, PRIME64_1, PRIME64_2, PRIME64_3, PRIME64_4, PRIME32_2, PRIME64_5, PRIME32_1]
    pos = 0
    while n - pos > block:
        for s in range(stripes_per_block):
            _accumulate(acc, data, pos + 64 * s, secret, 8 * s)
        _scramble(acc, secret)
        pos += block
    last = n - pos
    for s in range((last - 1) // 64):
        _accumulate(acc, data, pos + 64 * s, secret, 8 * s)
    _accumulate(acc, data, n - 64, secret, len(secret) - 71)
    lo = _final_merge(acc, (n * PRIME64_1) & M64, secret, 11)
    if not wide:
        return lo
    return (lo, _final_merge(acc, (~(n * PRIME64_2)) & M64, secret, len(secret) - 75))


def _hash(data, seed, wide):
    if not 0 <= seed <= M64:
        raise OverflowError("seed out of range")
    data = bytes(data)
    if len(data) <= 16:
        return _small(data, seed, wide)
    if len(data) <= 240:
        return _medium(data, seed, wide)
    return _large(data, seed, wide)


def xxh3_64(data, seed=0):
    return _hash(data, seed, False)


def xxh3_128(data, seed=0):
    """The 16-byte canonical digest: high 64 bits first, each half big-endian."""
    lo, hi = _hash(data, seed, True)
    return hi.to_bytes(8, "big") + lo.to_bytes(8, "big")
