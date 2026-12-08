"""Q4 (gate 4): sixteen threads over shared XXH3_64 and XXH3_128 objects, and over shared
read-only buffers and frames, with results that can be checked exactly.

Every thread feeds the same chunk into a shared object, so after k updates in total its
digest is the digest of the chunk repeated k times, whichever thread did them. A table of
those prefix digests, built single-threaded beforehand, checks each mid-run digest and the
final one. Each object gets a quota of updates so the table stays small; a thread that has
used its quota keeps hashing the shared read-only buffers until the time is up.

LKF_STRESS_SECONDS sets the run time (default 2; the gate run uses 10)."""
import os
import sys
import sysconfig
import threading
import time

import pytest

import lake_frame as lf

THREADS = 16
SECONDS = float(os.environ.get("LKF_STRESS_SECONDS", "2"))
FREE_THREADED = bool(sysconfig.get_config_var("Py_GIL_DISABLED"))
CHUNKS = {"4097B": bytes(range(256)) * 16 + b"!", "64B": bytes(range(64))}
QUOTA = {"4097B": 600, "64B": 6000}  # updates per thread per object


def digest(obj):
    return obj.digest() if isinstance(obj, lf.XXH3_128) else obj.intdigest()


def prefix_table(cls, chunk, total):
    ref, table = cls(11), {}
    for k in range(total + 1):
        table[digest(ref)] = k
        ref.update(chunk)
    assert len(table) == total + 1  # no two prefixes share a digest
    return table


@pytest.fixture(scope="module")
def shared():
    objects = []
    for pool, chunk in CHUNKS.items():
        for cls in (lf.XXH3_64, lf.XXH3_128):
            total = THREADS * QUOTA[pool]
            objects.append({"name": f"{cls.__name__}/{pool}", "obj": cls(11), "chunk": chunk, "quota": QUOTA[pool],
                            "table": prefix_table(cls, chunk, total), "counts": [0] * THREADS})
    return objects


def test_sixteen_threads_share_objects_and_buffers(shared):
    if FREE_THREADED:
        assert sys._is_gil_enabled() is False
    read_only = [bytes(range(256)) * 20, b"lake" * 16]  # 5,120 and 64 bytes: both sides of the threshold
    expected = [(lf.crc32c(b), lf.xxh3_64(b, 3), lf.xxh3_128(b, 3)) for b in read_only]
    frames = [lf.encode_frame(b, 9, len(b)) for b in read_only]
    failures = []
    start = threading.Barrier(THREADS)

    def worker(tid):
        seen = [0] * len(shared)
        start.wait()
        deadline = time.monotonic() + SECONDS
        step = 0
        while time.monotonic() < deadline:
            step += 1
            for i, s in enumerate(shared):
                if s["counts"][tid] < s["quota"]:
                    s["obj"].update(s["chunk"])
                    s["counts"][tid] += 1
                    if step % 8 == 0:
                        k = s["table"].get(digest(s["obj"]))
                        if k is None or k < seen[i] or k < s["counts"][tid]:
                            failures.append((s["name"], tid, k, seen[i], s["counts"][tid]))
                        seen[i] = k or seen[i]
            for b, (c, x64, x128) in zip(read_only, expected, strict=True):
                if (lf.crc32c(b), lf.xxh3_64(b, 3), lf.xxh3_128(b, 3)) != (c, x64, x128):
                    failures.append(("read-only", tid, len(b)))
            for b, frame in zip(read_only, frames, strict=True):
                f = lf.decode_frame(frame, lf.MAX_PAYLOAD_BYTES)
                if f.payload != b or lf.peek_header(frame) != (9, 0, len(b), len(b)):
                    failures.append(("frame", tid, len(b)))
                if step % 16 == 0 and lf.encode_frame(b, 9, len(b)) != frame:
                    failures.append(("encode", tid, len(b)))

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(THREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=SECONDS + 120)
    assert not any(t.is_alive() for t in threads), "a thread is stuck: deadlock?"
    assert failures == []
    for s in shared:
        total = sum(s["counts"])
        assert total > 0, s["name"]
        assert s["table"][digest(s["obj"])] == total, s["name"]
    print("updates per object:", {s["name"]: sum(s["counts"]) for s in shared})
    if FREE_THREADED:
        assert sys._is_gil_enabled() is False
