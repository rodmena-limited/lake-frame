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
            assert lf.frame_header(buf, 1, n) == lf.encode_frame(bytes(buf), 1, n)[:24]
            checked += 1
    # Frames against the guard: whole, every truncation, and headers claiming more payload
    # than the buffer holds. Only the bytes up to the guard are mapped.
    end = PAGE + DATA
    for plen in (0, 1, 5, 100, 4096, 4097):
        frame = lf.encode_frame(bytes(plen), 1, plen)
        liar = lf.frame_header(bytes(plen + 7), 1, plen + 7) + bytes(plen)
        for whole in (frame, liar):
            for cut in range(len(whole) + 1) if plen <= 100 else (0, 23, 24, 25, len(whole) - 1, len(whole)):
                mm[end - cut:end] = whole[:cut]
                buf = view[end - cut:end]
                try:
                    f = lf.decode_frame(buf, lf.MAX_PAYLOAD_BYTES)
                    assert whole is frame and cut == len(whole) and f.payload.nbytes == plen
                    f.payload.release()
                except ValueError as exc:
                    assert exc.status in ("ERR_FRAME_TRUNCATED_HEADER", "ERR_FRAME_TRUNCATED_PAYLOAD"), exc
                try:
                    lf.peek_header(buf)
                except ValueError as exc:
                    assert exc.status == "ERR_FRAME_TRUNCATED_HEADER" and cut < 24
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
