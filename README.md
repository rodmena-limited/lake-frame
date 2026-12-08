# lake-frame

**Lake Kernel MOD-01: framing and integrity checksums.** `lake-frame` wraps one encoded payload in a 24-byte self-verifying header and provides the CRC-32C and XXH3 digests used across the kernel.

Status: specification version 1.0 (5 December 2026). Under construction. The build plan, acceptance criteria and milestones are in [SPECS/1-lake-frame-v1.md](SPECS/1-lake-frame-v1.md). Milestone M0 gave an importable module with its constants and error mapping. M1 added `crc32c`, `xxh3_64`, `xxh3_128` and the streaming `XXH3_64` and `XXH3_128` types. M2 adds the frame functions `encode_frame`, `frame_header`, `peek_header` and `decode_frame`. The fuzzing, TSAN, coverage and benchmark gates come in M3.

## Start here

Read these in order. Together they are everything needed to build this module without the other teams.

| Step | Document | What it gives you |
| --- | --- | --- |
| 1 | [spec/PROJECT.md](spec/PROJECT.md) | What the lake kernel is for and how the 13 modules fit together |
| 2 | [spec/COMMON-CONTRACT.md](spec/COMMON-CONTRACT.md) | Rules every module obeys: system requirements, shared definitions, registries, CI gates. Binding |
| 3 | [spec/MODULE-SPEC.md](spec/MODULE-SPEC.md) | This module's wire layout, Python API, requirements and golden vectors. Binding |
| 4 | Reference model (below) | Executable Python version of the rules, to seed your tests |

## What to build

- One C11 library exposed to CPython 3.13 or later as one extension module. Suggested names: distribution `lake-frame`, import package `lake_frame`.
- The public API exactly as listed under "Python API" in the module specification.
- No file, socket or HTTP access, no threads, and no import or link of any other `lake-*` module (REQ-SYS-001, REQ-SYS-012). Shared algorithms are vendored and pinned by the vectors in the Common contract, section 3.
- Identical bytes on x86_64 and aarch64, and identical behaviour on default and free-threaded CPython builds (REQ-SYS-009, REQ-SYS-010).

## Where it fits

Tier 1, the minimum write and read path. Write path, step 2 (Frame), and read path, step 3 (Decode).

- `lake-s3writer` validates this frame header before it stores a frame, so the header layout is a shared contract.
- Codec blocks, zone-map tables, bitmaps, sketches and transducers all travel inside frames. `payload_type` values come from the Common contract registry.

## Definition of done

The module is done when it passes the five CI gates in the Common contract, section 6:

1. **Golden vectors:** output matches the frozen hex fixtures byte for byte on x86_64 and aarch64.
2. **Differential property tests:** at least 10,000 randomised inputs agree with a pure-Python reference model.
3. **Fuzzing under sanitisers:** every decode or deserialise entry point, under ASAN and UBSAN, with no leak, out-of-bounds access or undefined behaviour.
4. **Concurrency stress:** sixteen threads for 10 seconds, on the default and the free-threaded build.
5. **Integration scenarios:** every cross-module scenario that names this module.

Scenarios that name this module (Common contract, section 7):

- **I-1** Write: encode column chunks, frame them, emit parts, join parts into an object.
- **I-2** Read: tail bytes, trailer, directory, coalesced ranges, slices, frames, values.

## Open decisions

These design choices are written into the specification but still await the owner's confirmation. Build to the specification as written, and do not freeze fixtures that depend on one of them until it is closed.

| ID | Choice in the specification | Alternative under consideration |
| --- | --- | --- |
| D9 | Concurrent calls on one object block on a per-object lock (REQ-SYS-009). | Raise `RuntimeError` on concurrent use instead. |

## Reference model

A pure-Python model of this module's rules is included. It is a starting point for the gate 2 reference model, not a finished one: it favours clarity over speed and does not cover every API. Where the model and the specification disagree, the specification wins; report the difference.

| File | What it does |
| --- | --- |
| [spec/codec_ref.py](spec/codec_ref.py) | Models `encode_frame` and `decode_frame` with the ten ordered checks and prints the golden vectors. It also models the `lake-codec` bodies, which this module does not need. |

```sh
pip install crc32c
python3 spec/codec_ref.py
```

## Working rules

- **What is binding.** Wire layouts, requirement text, status names and golden vectors are normative. Sections titled Notes or Guidance are advice.
- **Cite requirement IDs.** Tests, commits and reviews refer to them, for example `REQ-FRM-001`.
- **Gaps and contradictions.** Open an issue in this repository with the requirement ID in the title. Do not patch the documents under `spec` locally; they are replaced as a whole when a new version is issued.
- **Shared definitions.** Payload types, stream kinds, logical types, hash bytes and predicate semantics change only in the Common contract, for every team at once.

## Layout

```
src/c/core/      the C11 library; it does not include Python.h
src/c/ext/       the CPython binding (one translation unit with the core)
src/c/gen/       CRC-32C tables written by tools/gen_crc_tables.py (do not edit)
src/c/vendor/    xxhash.h 0.8.4, pinned by SHA-256 (see its README)
src/lake_frame/  the importable package
tests/           pytest suite; run against the source tree and against the installed wheel
tests/reference/ pure-Python CRC-32C, XXH3 and frame models, the oracles for the differential tests
tests/c/         C tests of the core, built without Python
tools/           build and gate scripts
docker/          the Linux images the gates run in
SPECS/           the build plan and its decision record
spec/            the hand-over documents and reference model
```

## Build and test

Development and gate runs happen in Linux containers. Linux on x86_64 and aarch64 is the only supported platform for
now; FreeBSD and macOS come later.

```sh
make image      # docker/Dockerfile.dev: GCC 14, clang 19, CPython 3.13, 3.14 and 3.15, default and free-threaded
make matrix     # every interpreter with GCC and clang: a dev build tested in place, then a release wheel
                # installed in a fresh venv and tested from outside the tree
make ctest      # the C tests of the core with GCC, clang, and clang with ASAN and UBSAN
make image-asan # adds a debug CPython 3.14 built with ASAN
make asan       # the Python suite against an ASAN and UBSAN build of the extension, under that CPython
make stress     # 16 threads for 10 s over shared XXH3 objects and buffers, on every interpreter
```

`ARCH=amd64` runs any of these in the x86_64 image, which Docker emulates on Apple silicon. `PYS=cp314t` narrows
`matrix` and `stress` to one interpreter.

`LKF_BUILD` selects the build flavour (`release`, `dev`, `coverage`, `asan`, `tsan`); see `setup.py`. Testing builds
carry test hooks, and `lake_frame._build_info()["testing"]` says whether the loaded build has them.

## Sibling repositories

| Module | Repository |
| --- | --- |
| MOD-01 | [lake-frame](https://github.com/rodmena-limited/lake-frame) (this repository) |
| MOD-02 | [lake-zonemap](https://github.com/rodmena-limited/lake-zonemap) |
| MOD-03 | [lake-roaring](https://github.com/rodmena-limited/lake-roaring) |
| MOD-04 | [lake-codec](https://github.com/rodmena-limited/lake-codec) |
| MOD-05 | [lake-sketch](https://github.com/rodmena-limited/lake-sketch) |
| MOD-06 | [lake-fst](https://github.com/rodmena-limited/lake-fst) |
| MOD-07 | [lake-kmerge](https://github.com/rodmena-limited/lake-kmerge) |
| MOD-08 | [lake-schema](https://github.com/rodmena-limited/lake-schema) |
| MOD-09 | [lake-compact](https://github.com/rodmena-limited/lake-compact) |
| MOD-10 | [lake-s3coalesce](https://github.com/rodmena-limited/lake-s3coalesce) |
| MOD-11 | [lake-s3writer](https://github.com/rodmena-limited/lake-s3writer) |
| `datashard` | [DataShard](https://github.com/rodmena-limited/DataShard) |
