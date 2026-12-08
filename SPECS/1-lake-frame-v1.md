# SPEC 1: lake-frame v1 (MOD-01)

Ticket: issuedb #1 in this repository (epic). Milestone tickets #2 (M0) to #6 (M4).
Kernel spec: `spec/MODULE-SPEC.md` (MOD-01) and `spec/COMMON-CONTRACT.md` v1.0. Hub: `rodmena-limited/lake-kernel`.
Status: approved 2026-12-07 after two rounds of adversarial falsification (log at the end).

## 1. EARS spec

### Binding requirements from the kernel spec

The module meets REQ-FRM-001 to REQ-FRM-009 and REQ-SYS-001 to REQ-SYS-012 as written in `spec/`. They are not
restated here. The five spec gaps found while planning (G1 to G5, section 4) are raised in the hub, and this module
implements the proposed answers until the kernel owner rules.

### Acceptance criteria added by this ticket

Lines marked *house* are not in the kernel spec.

- **Q1 Golden vectors.** The module shall reproduce the CRC-32C and XXH3 vectors of Common contract section 3 and both
  MOD-01 frame vectors byte for byte, on Linux aarch64 and x86_64, built with GCC and with clang. When any truncation
  or single-bit flip of the 29-byte frame is decoded, the module shall raise `ValueError` with the status of the first
  failing check. A table of crafted headers with recomputed CRCs shall reach each status of checks 6 to 9.
- **Q2 Differential.** At least 10,000 seeded inputs shall agree with pure-Python reference models in
  `tests/reference/` for each of: `crc32c` on each code path; `xxh3_64` and `xxh3_128`; the streaming types with
  random splits; `encode_frame`, `decode_frame` and `peek_header`. The models are written from the spec and from
  xxHash's `doc/xxhash_spec.md`. Where PyPI `crc32c` and `xxhash` install (default builds), they are a second oracle.
  Lengths include 0, 1, 15-17, 127-129, 239-241, 255-257, 1023-1025 and 4095-4097. Seeds include 0 and 2^64-1.
- **Q3 Fuzzing.** `decode_frame` and `peek_header` each get three libFuzzer harnesses (raw bytes; sealed, with the
  checksums repaired; fields, built from a header recipe) and one Python-boundary harness that embeds an ASAN debug
  CPython and checks for a result or a mapped exception and a stable total refcount. Under ASAN and UBSAN, each
  harness shall run 60 s per pull request and at least 1 h nightly, reach at least 100,000 executions per run, keep
  its corpus, and report zero findings. *House:* planted defects in checks 7, 8 and 9 shall each be found.
- **Q4 Concurrency.** Sixteen threads for 10 s shall run over shared read-only buffers and over shared `XXH3_64` and
  `XXH3_128` objects. All threads feed the same chunk (4,097 bytes in one pool, 64 bytes in another). The final digest
  shall equal the digest of the chunk repeated N times, and each mid-run digest shall match a precomputed prefix
  digest. There shall be zero races and zero deadlocks on the 3.14 and 3.15 default builds and on 3.14t under TSAN.
  Free-threaded runs assert `sys._is_gil_enabled() is False` at start and end.
- **Q5 Coverage** (*house*): at least 95% of lines and 85% of branches in the C core, and at least 90% of lines in
  the binding. `_testcapi.set_nomemory` drives the `MemoryError` paths.
- **Q6 Mutation** (*house*): kill rate at least 0.80, with justified equivalent mutants capped at 10%. Tests assert
  which CRC path ran, so a mutant that swaps paths dies.
- **Q7 Static checks** (*house*): `-Wall -Wextra -Werror`, `clang --analyze` and clang-tidy report zero warnings; at
  least 0.5 assertions per test and no test without one; no hand-written file over 500 lines.
- **Q8 Performance** (*house*, Linux containers): `crc32c` on 1 MiB at least 4 GiB/s on the hardware path and
  1 GiB/s on slice-by-8; `xxh3_*` on 1 MiB within 10% of PyPI `xxhash` on aarch64 (both NEON) and at least 8 GiB/s
  on x86_64 with the SSE2 baseline; `decode_frame` of the 29-byte frame at most 1.5 us median.
- **Q9 Installed wheel.** The full suite shall pass against the installed wheel, outside the source tree, for
  manylinux_2_28 wheels cp313, cp314, cp314t, cp315 and cp315t (aarch64 locally, x86_64 through house CI), and for a
  locally built cp313t wheel labelled non-manylinux (cibuildwheel 4.x dropped 3.13t). `_build_info()` shall report
  the test hooks absent.
- **Q10 Requirement tests.** Each of these shall have a test that fails when the requirement breaks:

  | Requirement | Test |
  | --- | --- |
  | REQ-SYS-001 | the API under `strace -f -e trace=file,network` shows no such call during API calls; the thread count is unchanged; the writable symbols of the `.so` match an allowlist |
  | REQ-SYS-007 | a thread rewrites a `bytearray` during a decode of more than 4,096 bytes; the result is valid bytes or a `ValueError`; run under ASAN |
  | REQ-SYS-008 | exact-size allocations at lengths 0 to 64 and offsets 0 to 7 on every CRC path, under ASAN |
  | REQ-FRM-003 | `frame_header(...) == encode_frame(...)[:24]` |
  | REQ-FRM-007 | the view is read-only, survives `del buf`, ignores trailing bytes, and `consumed` is right |
  | REQ-FRM-008 | `peek_header` succeeds on a header-only buffer and on a bad payload CRC |
  | REQ-FRM-009 | the tracemalloc peak while decoding a 64 MiB payload is under 64 KiB |
  | G4 | a testing-build counter shows the thread state released at 4,097 bytes and not at 4,096 |

## 2. Synthesis

### Technical problems, in build order

1. A CPython extension skeleton that meets REQ-SYS: heap types in module state, no GIL, status-to-exception mapping,
   buffer pinning and thread-state release.
2. CRC-32C with run-time CPU dispatch and no global state.
3. XXH3-64 and XXH3-128, one-shot and streaming, with a per-object lock.
4. A frame codec: ordered decode checks over a header fetched once, and a zero-copy result that pins its source.
5. Gate tooling that runs in Linux containers now and on house CI later.

### Solution domains

- CPython C API for free threading (`Py_mod_gil`, `PyMutex`, critical sections, heap types, `PyMemoryView_*`).
- `external/rodmena-bloomfilter`, the house precedent: unity build, vendored xxHash pinned by SHA-256, test hooks,
  raw/sealed/fields fuzzing, planted defects, mutation and coverage tools.
- xxHash 0.8.4 and its algorithm description `doc/xxhash_spec.md`.
- CRC-32C: the SSE4.2 `crc32` instruction, the ARMv8 CRC extension (`crc32c[bhwx]`), slice-by-8 tables.
- libFuzzer with ASAN and UBSAN.
- CPython builds with `--disable-gil --with-thread-sanitizer` and `--with-pydebug --with-address-sanitizer`.

### Alternatives

| Concept | Chosen | Rejected, and why |
| --- | --- | --- |
| Build | setuptools `setup.py`; `_ext.c` includes the core so the extension is one translation unit (house precedent) | scikit-build-core, meson-python: a second build system for one C file |
| Package layout | `src/lake_frame/` (house precedent; tests import the installed wheel, not the tree) | `lake_frame/` at the root, as the plan first said: the source tree shadows the installed wheel in Q9 |
| XXH3 source | vendored `xxhash.h` 0.8.4, byte-identical to upstream, SHA-256 pinned, `XXH_INLINE_ALL`; NEON or scalar on aarch64, SSE2 on x86_64 | upstream `xxh_x86dispatch.c`: static mutable dispatch tables break REQ-SYS-001. 0.8.3: older for no gain |
| XXH3 on x86_64 | SSE2 baseline in v1 | per-call AVX2 selection over a second namespaced copy: deferred; the spec sets no speed target |
| Streaming state | `XXH3_createState()` in `tp_new`, `XXH3_freeState()` in `tp_dealloc` | state embedded in the object: breaks the 64-byte alignment `XXH3_state_t` needs (UBSAN reported it) |
| CRC dispatch | ask the CPU on each call: `__builtin_cpu_supports("sse4.2")` on x86_64, `getauxval(AT_HWCAP) & HWCAP_CRC32` on aarch64 | a function pointer set at init: mutable global state |
| CRC attributes | `target("sse4.2")` on x86_64, `target("+crc")` on aarch64; clang 19 in the images; `#error` below clang 16 | `target("crc")`: GCC rejects it. clang before 16 ignores `+crc` and then the backend crashes |
| CRC tables | slice-by-8 tables generated by `tools/gen_crc_tables.py` into `src/c/gen/`, verified by `--check` | built at run time: global state. Written by hand: break the 500-line cap |
| Python types | heap types in module state; sub-interpreters declared NOT_SUPPORTED | static `PyTypeObject`: global state |
| Decode input | export once with `PyMemoryView_FromObject(buf)`; check `PyMemoryView_GET_BUFFER(mv)` and raise `BufferError` if not C-contiguous; build `cast('B')`, `toreadonly()` and the slice from that `mv` | two exports: a `__buffer__` object can hand back different bytes the second time, so the view would hold unchecked bytes (reproduced). Casting a strided view gives `TypeError`, not `BufferError` |
| Object locking | a `PyMutex` field on both builds, held for the whole method including while detached; arguments and buffers taken before the lock and released after it | lock only under `Py_GIL_DISABLED`: the default build also detaches above 4,096 bytes. Lock first: re-entry from `__index__` or `__buffer__` deadlocks |
| Header parse | copy the 24 header bytes once, then check and parse the copy | reading fields from the live buffer: a field can be fetched twice (REQ-SYS-007) |
| Errors | built-in exceptions with `.status` for the module's own errors; exceptions from user `__index__` or `__buffer__` pass through unchanged | custom exception subclasses: API not in the spec |
| Oracles | pure-Python models on every interpreter, plus PyPI `crc32c` and `xxhash` on default builds | PyPI only: they are C, and `xxhash` wraps the same library, so it is not an independent check |
| Containers | `docker/Dockerfile.dev` (Debian 13, GCC 14.2, clang 19.1 with compiler-rt, uv-managed CPython 3.13.18, 3.14.10 and 3.15.2 in default and free-threaded builds) for arm64 and emulated amd64; `Dockerfile.tsan` (CPython 3.14t with TSAN); `Dockerfile.asan` (CPython 3.14 debug with ASAN) | native macOS: the platform decision is Linux first |

### Flags

`-std=c11 -ffp-contract=off -fvisibility=hidden`, plus `-march=x86-64 -mtune=generic` on x86_64 only. The build stops
with `#error` on a big-endian host and on clang older than 16.

## 3. Milestones

Each milestone has its own branch and pull request. The owner merges.

| Ticket | Milestone | Content | Gate |
| --- | --- | --- | --- |
| #2 | M0 setup | AgentBus identity in the hub; tickets; this file; LICENSE and NOTICE; the G1-G5 hub issue; the three container images; an empty module with `__version__`, `WIRE_VERSION`, `Py_mod_gil` and module state | the skeleton builds and imports with GCC and clang on 3.13, 3.13t, 3.14, 3.14t, 3.15 and 3.15t |
| #3 | M1 checksums | CRC-32C (three paths, generated tables); XXH3 one-shot and streaming; locking and thread-state release with its counter; pure-Python models; golden, differential, path and C unit tests; ASAN exact-size sweep; non-TSAN 16-thread stress | Q1 and Q2 for checksums, Q10 rows SYS-008 and G4 |
| #4 | M2 frame | the four frame functions; export-once decode; the frame model; crafted-header, truncation and bit-flip tables; REQ-FRM-003, 007, 008, 009 and REQ-SYS-007 tests | Q1, Q2 and Q10 for the frame |
| #5 | M3 gates | raw, sealed, fields and Python-boundary fuzzers with planted controls; TSAN stress on 3.14t; the REQ-SYS-001 test; coverage, mutation, static checks, benchmarks; wheels and the installed-wheel suite | Q3 to Q9 |
| #6 | M4 hub | `fixtures/` in the hub with the vectors s3writer must accept; the submodule bump after merge; the CI request through AgentBus when the owner says; close #1 with measured numbers | all of section 1 |

## 4. Spec gaps raised in the hub

One issue in the hub tracker covers these, with the proposed answer for each.

- **G1 (REQ-SYS-006).** MOD-01 names no status for some errors. Proposed: `ERR_FRAME_RANGE` (`OverflowError`) for a
  seed, `crc` or other integer argument out of range; `ERR_FRAME_TYPE` (`TypeError`); `ERR_FRAME_BUFFER`
  (`BufferError`) for a non-contiguous buffer; `ERR_FRAME_NO_MEMORY` (`MemoryError`).
- **G2.** `max_payload_bytes` accepts any int. A value above `MAX_PAYLOAD_BYTES` acts as that ceiling. A negative
  value makes check 8 fail in its place (`ERR_FRAME_PAYLOAD_TOO_LARGE`), so the check order holds.
- **G3 (encoder).** `ValueError` `ERR_FRAME_BAD_ARGUMENT` for `payload_type` outside [1, 255], a reserved flag bit,
  or `raw_length != len(payload)` with COMPRESSED clear. `OverflowError` `ERR_FRAME_TOO_LARGE` for `raw_length`
  above 2^32-1 or a payload over `MAX_PAYLOAD_BYTES`, tested with a 4 GiB anonymous `mmap` whose pages are never
  touched. `OverflowError` `ERR_FRAME_RANGE` for a negative integer.
- **G4.** The thread state is released when the input is more than 4,096 bytes.
- **G5.** `ref/codec_ref.py` disagrees with MOD-01: it raises `ERR_FRAME_RAW_LENGTH` where the spec says
  `ERR_FRAME_LENGTH`, its encoder checks with `assert`, and it imports `crc32c` at module level. The file is copied
  into five module repositories, so the fix belongs in the hub. Until then this module uses its own model.

## 5. Inspection

Each pull request quotes its gate numbers. The installed wheel is checked in a fresh venv outside the source tree in
a Linux arm64 container through the real API: the golden vectors, a round trip, a corrupted frame showing `.status`,
streaming digests, and the GIL state on free-threaded builds. Emulated amd64 runs are labelled emulated. x86_64 on
real hardware is reported as not inspected until house CI runs it. I-1 and I-2 are reported as not run until their
modules exist.

## 6. Falsification log

### Round 1 (own experiments)

| # | Claim | Result | Change |
| --- | --- | --- | --- |
| 1 | The memoryview cast works for any C-contiguous buffer | held on 3.13 to 3.15 with six exporter kinds | none |
| 2 | Non-contiguous input raises `BufferError` | held | none |
| 3 | The oracles reproduce the vectors and chaining | held | none |
| 4 | The PyPI oracles cannot run free-threaded | wrong: cp314t and cp315t wheels exist; only 3.13t has none | superseded by pure-Python models |
| 5 | PyPI `xxhash` rejects out-of-range seeds | failed: it accepts 2^64 | range tests follow the spec |
| 6 | `target("crc")` is portable | failed on GCC | `target("+crc")` |
| 7 | Hardware CRC and auxv detection work in the Docker VM | held (`e3069283`) | none |
| 8 | TSAN is usable in Docker | plausible (`mmap_rnd_bits` 18) | confirmed in M0 and M3 |
| 9 | xxHash 0.8.3 is current | failed: 0.8.4 is out | vendor 0.8.4 |

### Round 2 (two independent adversarial reviewers; each finding re-checked before acceptance)

| Finding | Status | Change |
| --- | --- | --- |
| A `__buffer__` object gives unchecked bytes when exported twice; a strided cast gives `TypeError` | confirmed by re-run | export once |
| Checks 6 to 9 are unreachable by random sweeps | accepted | crafted headers; sealed and fields fuzzers |
| `codec_ref.py` uses a status MOD-01 does not define | confirmed | G5 and a local model |
| G2 as first written broke the check order | accepted | revised G2 |
| XXH3 state misaligned inside the object | confirmed (`xxhash.h` note, reviewer's UBSAN run) | `XXH3_createState` |
| Gate 2 requires pure-Python models | accepted (contract text) | models plus a second oracle |
| The Python boundary is not fuzzed | accepted | `py_boundary.c` |
| Eight requirements had no failing test | accepted | Q10 |
| The x86_64 xxh3 target against PyPI is unmeetable (python-xxhash links the AVX2 dispatch) | confirmed | aarch64 comparison plus an x86_64 floor |
| clang 14 crashes on `+crc` | accepted (reviewer's experiment) | clang 18 or later pinned, `#error` below 16 |
| cibuildwheel 4.x dropped 3.13t | accepted | local 3.13t wheel |
| The stress test had no deterministic expected result | accepted | identical chunks with a prefix table |
| Tools are x86-only; path-swap mutants survive; tables break the line cap | accepted | arch-aware tools, path assertions, generated tables |
| Stress and TSAN came too late | accepted | non-TSAN stress in M1, images in M0 |
| Wording and coverage points (`_build_info`, zero-assert tests, streaming boundaries) | accepted | folded in |

Confirmed sound by the reviewers: `PyMutex_Lock` while detached; the skeleton building with GCC 12 `-std=c11
-Werror`; `xxhash.h` 0.8.4 compiling cleanly under both compilers; the CRC speeds in the VM; the view pinning its
buffer at about 120 ns per call; `.status` on built-in exceptions.

## 7. Changes after approval

- 2026-12-07: package moved from `lake_frame/` to `src/lake_frame/` (row "Package layout" above).
- 2026-12-08: the dev image is Debian 13 with GCC 14.2 and clang 19.1 instead of GCC 12 with a separately installed
  clang 18. Debian 13 ships clang 19 and its compiler-rt, and GCC 14 is closer to the compiler of the manylinux_2_28
  wheel builder.
- 2026-12-08: hypothesis is not used. Version 6.170 ships a PyO3 extension that refuses to build for free-threaded
  3.13, so it cannot install on cp313t. The differential tests use seeded `random.Random` generators, which Q2 asks
  for anyway.
- 2026-12-08 (M1): the `MemoryError` path of `XXH3_64()` and `XXH3_128()` is covered by a testing-build hook,
  `_fail_next_alloc()`, which makes the next state allocation fail. `_testcapi.set_nomemory` cannot reach it because
  `XXH3_createState()` calls the C library's `malloc`, which CPython's allocator hooks do not replace. Q5 still uses
  `set_nomemory` for the binding's own allocations.
- 2026-12-08 (M1): the second oracles are pinned at PyPI `crc32c==2.9.post0` and `xxhash==4.1.0`
  (`docker/requirements-oracle.txt`), installed in the default-build venvs only.
- 2026-12-08 (M1): besides the C exact-size sweep, REQ-SYS-008 has a Python test that places each input against a
  `PROT_NONE` page on either side (`tests/test_guard_pages.py`), so the binding's buffer handling is covered too.
- 2026-12-08 (M1): the stress test runs for 2 s by default so the matrix stays short. The Q4 gate run sets
  `LKF_STRESS_SECONDS=10`.
- 2026-12-08 (M2): `decode_frame` returns `lake_frame.Frame`, a struct sequence (a `tuple` subclass with named
  fields), created per module in module state. The spec names the result `Frame` and describes it as a tuple. A plain
  tuple was the alternative and lost because callers would have to index `frame[3]` for the payload, while a struct
  sequence unpacks and compares exactly like the tuple. `peek_header` returns a plain 4-tuple, as the spec says.
- 2026-12-08 (M2): `encode_frame` copies the payload into the output first and computes the payload CRC from that
  copy. The frame it returns is then consistent even if another thread writes to the caller's buffer meanwhile.
  `frame_header` reads the caller's payload once, for the CRC.
- 2026-12-08 (M2): for `decode_frame` the 4,096-byte release threshold (G4) applies to `payload_length`, the bytes
  the payload CRC reads, not to `len(buf)`. `peek_header` reads 24 bytes and never releases the thread state.
- 2026-12-08 (M2): the REQ-SYS-007 writer-thread test puts the shared buffer against a `PROT_NONE` page and runs in a
  child process, so a double fetch that reads past the buffer crashes on every build. The planned ASAN run could not
  catch it: the ASAN CPython has a GIL, and there the writer cannot run inside the decoder's short window.
- 2026-12-08 (M2): found while testing, a CPython defect outside this module. On free-threaded 3.13.18 and 3.14.10
  (3 of 3 runs each) and 3.15.2 (1 of 3), three threads that slice and release views of one shared `memoryview`
  leave it marked released, and every later use raises `ValueError: operation forbidden on released memoryview
  object`. The default 3.14 build never did. Plain Python reproduces it without lake-frame. The likely cause is the
  memoryview export counter, which concurrent views update without synchronisation. `decode_frame` on a shared
  memoryview is affected the same way, so each thread should hold its own view. Not yet reported upstream.
- 2026-12-08 (M2): the emulated x86_64 matrix found a compiler-made double fetch. The header was copied with
  `memcpy` into a local and checked from the copy. At `-O3`, GCC 14 removed the copy, which C allows because it may
  assume no other thread writes `buf`. It then loaded bytes 8 to 15 from `buf` twice: once for checks 5 and 7, and
  once for the `raw_length` and `payload_length` it returned. Under the writer test, `decode_frame` returned a
  header no thread had written (type 3 with lengths 0). The copy now uses `volatile` byte loads
  (`lkf_fetch_header`). The disassembly of GCC and clang at `-O3`, on x86_64 and aarch64, shows each header byte
  loaded once and nothing read from `buf` afterwards. Before the fix, 1 of 3 ten-second writer runs on cp313t (GCC,
  emulated x86_64) failed. After it, 6 of 6 passed. `make stress` now runs the writer test for 10 s per interpreter,
  because a 1-second run seldom hits the window.
