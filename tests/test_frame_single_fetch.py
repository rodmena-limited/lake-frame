"""REQ-SYS-007: while another thread rewrites the buffer, decode_frame and peek_header return
a header that was really written at some point, or raise ValueError with a decode status.
They never read outside the buffer and never crash.

The buffer is an mmap whose last byte sits directly before a PROT_NONE page, so any read
past its end kills the process. The scenario runs in a child process, and a crash fails
the test. The writer swaps in whole frames and headers of the same total size, among them
a header that claims 1,000 more payload bytes than the buffer holds. A decoder that
fetched payload_length a second time after check 9 could then read into the guard page.

Only a free-threaded build runs the writer truly alongside the decoder. On a default build
the writer runs while decode_frame has released the thread state for the payload CRC, so
the payloads are larger than 4,096 bytes."""
import json
import os
import subprocess
import sys
import textwrap

SECONDS = float(os.environ.get("LKF_SINGLE_FETCH_SECONDS", "1"))

CHILD = textwrap.dedent(
    """
    import ctypes, json, mmap, sys, threading, time
    import lake_frame as lf
    from reference import frame_model as fm

    SIZE = 8192  # payload bytes, above the 4,096-byte release threshold
    a = lf.encode_frame(b"a" * SIZE, 1, SIZE)
    frames = [
        a,
        lf.encode_frame(b"b" * SIZE, 2, SIZE, 1),
        fm.pack_header(3, 0, SIZE + 1000, SIZE + 1000, 0) + a[24:],  # claims more than there is
        lf.frame_header(b"", 4, 0) + a[24:],
        lf.frame_header(b"a" * 100, 5, 100) + a[24:],
    ]
    assert len({len(f) for f in frames}) == 1
    headers = {lf.peek_header(f) for f in frames}

    PAGE = mmap.PAGESIZE
    total = -(-len(a) // PAGE) * PAGE
    mm = mmap.mmap(-1, total + PAGE)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mprotect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    anchor = ctypes.c_char.from_buffer(mm)
    assert libc.mprotect(ctypes.addressof(anchor) + total, PAGE, 0) == 0
    start = total - len(a)
    mm[start:total] = a
    # One view per reader, made here before the threads start. Free-threaded CPython 3.13
    # to 3.15 can corrupt a memoryview that several threads slice at once (SPEC 1, section 7),
    # so the readers must not share one.
    views = [memoryview(mm)[start:total] for _ in range(3)]  # each ends at the guard page

    stop = threading.Event()
    outcomes = {"ok": 0}
    failures = []

    def writer():
        i = 0
        while not stop.is_set():
            f = frames[i % len(frames)]
            if i % 3 == 0:
                mm[start:start + 24] = f[:24]  # a new header over the old payload
            else:
                mm[start:total] = f
            i += 1

    def reader(buf):
        while not stop.is_set():
            for call in (lambda: lf.decode_frame(buf, lf.MAX_PAYLOAD_BYTES), lambda: lf.peek_header(buf)):
                try:
                    result = call()
                except ValueError as exc:
                    status = getattr(exc, "status", None)
                    if status not in fm.DECODE_STATUSES:
                        failures.append(repr(exc))
                    outcomes[status] = outcomes.get(status, 0) + 1
                    continue
                if isinstance(result, lf.Frame):
                    fields = (result.payload_type, result.flags, result.raw_length, result.payload.nbytes)
                    if fields not in headers or result.consumed != 24 + result.payload.nbytes:
                        failures.append(("decode", fields))
                    result.payload.release()
                elif result not in headers:
                    failures.append(("peek", result))
                outcomes["ok"] += 1

    threads = [threading.Thread(target=writer)] + [threading.Thread(target=reader, args=(v,)) for v in views]
    for t in threads:
        t.start()
    time.sleep(float(sys.argv[1]))
    stop.set()
    for t in threads:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in threads)
    del views, anchor
    print(json.dumps({"outcomes": outcomes, "failures": failures[:5]}))
    """
)


def test_a_concurrent_writer_cannot_cause_a_read_outside_the_buffer():
    tests_dir = os.path.dirname(os.path.abspath(__file__))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [tests_dir, os.environ.get("PYTHONPATH")]))}
    result = subprocess.run([sys.executable, "-c", CHILD, str(SECONDS)], capture_output=True, text=True,
                            timeout=SECONDS + 300, env=env)
    assert result.returncode == 0, f"child died with {result.returncode}: {result.stderr[-2000:]}"
    report = json.loads(result.stdout.splitlines()[-1])
    print("outcomes:", report["outcomes"])
    assert report["failures"] == []
    assert report["outcomes"]["ok"] > 0
    assert "ERR_FRAME_TRUNCATED_PAYLOAD" in report["outcomes"]  # the over-long header was seen and refused
