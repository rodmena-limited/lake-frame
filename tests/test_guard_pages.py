"""REQ-SYS-008: no path reads a byte outside [0, len(buf)).

Each input sits directly against an inaccessible page, before it or after it, so a read
past either end kills the process. The checks run in a child process, and a crash becomes
a test failure that names the signal. The C tests repeat this with exact-size heap
allocations under ASAN (tests/c/test_core.c)."""
import subprocess
import sys
import textwrap

import lake_frame as lf

CHILD = textwrap.dedent(
    """
    import ctypes, mmap, random, sys
    import lake_frame as lf
    from lake_frame import _ext

    PAGE = mmap.PAGESIZE
    DATA = 2 * PAGE                      # room for inputs up to 4,097 bytes and more
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mprotect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    mm = mmap.mmap(-1, PAGE + DATA + PAGE)
    mm[PAGE:PAGE + DATA] = random.Random(5).randbytes(DATA)
    anchor = ctypes.c_char.from_buffer(mm)
    base = ctypes.addressof(anchor)
    assert libc.mprotect(base, PAGE, 0) == 0
    assert libc.mprotect(base + PAGE + DATA, PAGE, 0) == 0
    view = memoryview(mm)
    paths = ["soft", lf._build_info()["crc32c_hw"]] if lf._build_info()["testing"] else []
    lengths = sorted(set(range(0, 300)) | {511, 512, 513, 1023, 1024, 1025, 4095, 4096, 4097, DATA})
    checked = 0
    for n in lengths:
        for buf in (view[PAGE + DATA - n:PAGE + DATA], view[PAGE:PAGE + n]):   # against the end, then the start
            expected = lf.crc32c(bytes(buf))
            assert lf.crc32c(buf) == expected
            for path in paths:
                assert _ext._crc32c_via(path, buf) == expected
            lf.xxh3_64(buf); lf.xxh3_128(buf)
            h = lf.XXH3_128(); h.update(buf[: n // 3]); h.update(buf[n // 3:]); h.digest()
            checked += 1
    del view, buf, anchor
    print(checked)
    """
)


def test_no_read_outside_the_buffer():
    result = subprocess.run([sys.executable, "-c", CHILD], capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, f"child died with {result.returncode}: {result.stderr[-2000:]}"
    assert int(result.stdout) >= 2 * 300
    assert lf.crc32c(b"") == 0
