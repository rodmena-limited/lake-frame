#!/bin/sh
# Build and run each tests/c/test_*.c in the dev image: GCC and clang with warnings as
# errors, then clang with ASAN and UBSAN (REQ-SYS-008 exact-size sweeps).
#   docker run --rm -v "$PWD":/src:ro lake-frame-dev:arm64 sh /src/tools/c_test.sh
set -eu
cd /src
OUT=$(mktemp -d)
BASE="-std=c11 -ffp-contract=off -Isrc/c -isystem src/c/vendor -Wall -Wextra -Werror -g"
case "$(uname -m)" in x86_64) BASE="$BASE -march=x86-64 -mtune=generic" ;; esac
SAN="-O1 -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all"
# One command per line: under set -e a failure inside "a && b" would not stop the script.
for t in tests/c/test_*.c; do
    name=$(basename "$t" .c)
    gcc $BASE -O2 "$t" -o "$OUT/$name.gcc"
    "$OUT/$name.gcc"
    clang $BASE -O2 "$t" -o "$OUT/$name.clang"
    "$OUT/$name.clang"
    clang $BASE $SAN "$t" -o "$OUT/$name.asan"
    "$OUT/$name.asan"
done
echo "c_test: passed on $(uname -m) (gcc, clang, clang+ASAN+UBSAN)"
