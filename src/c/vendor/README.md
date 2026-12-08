# Vendored code

| File | Upstream | Version | SHA-256 |
|---|---|---|---|
| `xxhash.h` | https://github.com/Cyan4973/xxHash (`xxhash.h` at tag `v0.8.4`) | v0.8.4 | `3dc8d161e867a62d3417f7885b55fdaded8b7b497e2f165d05c94f4fe24f2ca4` |

`xxhash.h` is byte-identical to the upstream file at that tag, and `tests/test_vendor.py` checks the hash. It is BSD
2-Clause licensed, with the licence text at the top of the file. It is included once, from `src/c/core/lkf_xxh.c`,
with `XXH_INLINE_ALL`, so the extension exports no xxHash symbol.

The upstream x86 dispatcher (`xxh_x86dispatch.c`) is not vendored: it keeps the selected implementation in static
mutable tables, which REQ-SYS-001 forbids. On x86_64 the SSE2 baseline is used.

Do not edit a vendored file. To upgrade, replace the file, update this table and `NOTICE`, and rerun the known-answer
tests. The Common contract pins XXH3 output by the vectors in its section 3.
