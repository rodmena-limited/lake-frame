"""Build script for the lake_frame C extension.

LKF_BUILD selects the build flavour:
  release   (default) optimised, no test hooks
  dev       optimised, warnings are errors, assertions on, test hooks compiled in
  coverage  -O0 with gcov instrumentation, test hooks compiled in
  asan      ASan + UBSan (use CC=clang), test hooks compiled in
  tsan      ThreadSanitizer (use CC=clang and a TSAN-built CPython), test hooks compiled in
"""
import os
import platform
from pathlib import Path

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext

ROOT = Path(__file__).parent
CSRC = ROOT / "src" / "c"
MODE = os.environ.get("LKF_BUILD", "release")

depends = sorted(
    str(p.relative_to(ROOT)) for p in CSRC.rglob("*") if p.suffix in {".c", ".h", ".inc"} and p.name != "_ext.c"
)

# REQ-SYS-010: no floating-point contraction. Vendored headers are system headers, so
# -Werror applies to our code and not to theirs.
cflags = ["-std=c11", "-ffp-contract=off", "-fvisibility=hidden", "-isystem", "src/c/vendor"]
ldflags = []
macros = []
if platform.machine() in {"x86_64", "AMD64"}:
    # Pin the baseline: a newer local default would hide failures on older CPUs and in
    # the manylinux image, and xxhash.h then selects SSE2.
    cflags += ["-march=x86-64", "-mtune=generic"]

# sysconfig's CFLAGS carry -DNDEBUG; the testing flavours want their assertions back.
testing = ["-UNDEBUG", "-Wall", "-Wextra", "-Werror"]
if MODE == "release":
    cflags += ["-O3"]
elif MODE == "dev":
    cflags += ["-O2", *testing]
    macros += [("LKF_TESTING", "1")]
elif MODE == "coverage":
    cflags += ["-O0", "-g", "--coverage", *testing]
    ldflags += ["--coverage"]
    macros += [("LKF_TESTING", "1")]
elif MODE == "asan":
    san = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-fno-sanitize-recover=all"]
    cflags += ["-O1", "-g", *san, *testing]
    # The ASAN CPython links the sanitizer runtime statically and exports its symbols, so
    # the extension resolves them from the interpreter and must not load a second runtime.
    ldflags += [*san]
    macros += [("LKF_TESTING", "1")]
elif MODE == "tsan":
    cflags += ["-O1", "-g", "-fsanitize=thread", *testing]
    ldflags += ["-fsanitize=thread"]
    macros += [("LKF_TESTING", "1")]
else:
    raise SystemExit(f"unknown LKF_BUILD={MODE!r}")


class BuildExt(build_ext):
    """Always recompile.

    Objects left in build/ may come from another flavour, compiler or interpreter, and a
    stale testing object must never reach a release wheel. The extension is one
    translation unit, so a forced rebuild costs a second.
    """

    def finalize_options(self):
        super().finalize_options()
        self.force = True


setup(
    cmdclass={"build_ext": BuildExt},
    ext_modules=[
        Extension(
            "lake_frame._ext",
            sources=["src/c/ext/_ext.c"],
            depends=depends,
            include_dirs=["src/c"],
            define_macros=macros,
            extra_compile_args=cflags,
            extra_link_args=ldflags,
        )
    ],
)
