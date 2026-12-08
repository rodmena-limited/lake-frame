"""M0: the skeleton imports, exposes its constants and build facts, maps every status to
its exception, keeps the GIL off on free-threaded builds, and refuses sub-interpreters."""
import os
import platform
import re
import subprocess
import sys
import sysconfig

import pytest

import lake_frame
from lake_frame import _ext

TESTING = lake_frame._build_info()["testing"]
FREE_THREADED = bool(sysconfig.get_config_var("Py_GIL_DISABLED"))
needs_hooks = pytest.mark.skipif(not TESTING, reason="test hooks exist in testing builds only")

# MOD-01 "Status codes" in spec order, then the binding statuses proposed in gap G1.
STATUSES = [
    ("ERR_FRAME_TRUNCATED_HEADER", ValueError),
    ("ERR_FRAME_BAD_MAGIC", ValueError),
    ("ERR_FRAME_BAD_VERSION", ValueError),
    ("ERR_FRAME_RESERVED_FLAGS", ValueError),
    ("ERR_FRAME_HEADER_CRC", ValueError),
    ("ERR_FRAME_BAD_PAYLOAD_TYPE", ValueError),
    ("ERR_FRAME_LENGTH", ValueError),
    ("ERR_FRAME_PAYLOAD_TOO_LARGE", ValueError),
    ("ERR_FRAME_TRUNCATED_PAYLOAD", ValueError),
    ("ERR_FRAME_PAYLOAD_CRC", ValueError),
    ("ERR_FRAME_BAD_ARGUMENT", ValueError),
    ("ERR_FRAME_TOO_LARGE", OverflowError),
    ("ERR_FRAME_RANGE", OverflowError),
    ("ERR_FRAME_TYPE", TypeError),
    ("ERR_FRAME_BUFFER", BufferError),
    ("ERR_FRAME_NO_MEMORY", MemoryError),
]


def test_version_and_wire_constants():
    assert re.fullmatch(r"\d+\.\d+\.\d+(\.dev\d+)?", lake_frame.__version__)
    assert lake_frame.WIRE_VERSION == 1
    assert lake_frame.MAX_FRAME_BYTES == 2**32 - 1
    assert lake_frame.MAX_PAYLOAD_BYTES == 2**32 - 25
    assert lake_frame.MAX_FRAME_BYTES - lake_frame.MAX_PAYLOAD_BYTES == 24


def test_build_info_describes_this_build():
    info = lake_frame._build_info()
    assert set(info) == {"wire_version", "testing", "compiler", "arch", "xxhash", "free_threaded", "crc32c_hw"}
    assert info["wire_version"] == lake_frame.WIRE_VERSION
    assert info["arch"] == platform.machine()
    assert info["xxhash"] == "0.8.4"
    assert info["free_threaded"] is FREE_THREADED
    assert isinstance(info["testing"], bool)
    assert isinstance(info["compiler"], str) and info["compiler"]


@pytest.mark.skipif(not FREE_THREADED, reason="the GIL is always on in a default build")
def test_import_keeps_the_gil_disabled():
    env = {k: v for k, v in os.environ.items() if k != "PYTHON_GIL"}
    code = "import sys, warnings; warnings.simplefilter('error'); import lake_frame; print(sys._is_gil_enabled())"
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
    assert out.stderr == ""


@pytest.mark.skipif(sys.version_info < (3, 14), reason="concurrent.interpreters arrived in 3.14")
def test_subinterpreters_are_refused():
    from concurrent import interpreters

    interp = interpreters.create()
    try:
        with pytest.raises(interpreters.ExecutionFailed) as caught:
            interp.exec(f"import sys; sys.path[:0] = {sys.path!r}; import lake_frame._ext")
    finally:
        interp.close()
    assert "ImportError" in str(caught.value)
    assert "subinterpreter" in str(caught.value)


@needs_hooks
def test_status_names_follow_the_spec():
    assert _ext._status_names() == ("OK", *(name for name, _ in STATUSES))


@needs_hooks
@pytest.mark.parametrize(("code", "name", "exc_type"), [(i + 1, n, t) for i, (n, t) in enumerate(STATUSES)])
def test_each_status_raises_its_exception(code, name, exc_type):
    with pytest.raises(exc_type) as caught:
        _ext._raise_status(code)
    assert type(caught.value) is exc_type
    assert caught.value.status == name
    expected = name if code % 2 else f"{name}: detail for status {code}"
    assert str(caught.value) == expected


@needs_hooks
@pytest.mark.parametrize("code", [0, -1, len(STATUSES) + 1])
def test_raise_status_rejects_codes_outside_the_enum(code):
    with pytest.raises(ValueError, match=f"no status {code}") as caught:
        _ext._raise_status(code)
    assert not hasattr(caught.value, "status")
