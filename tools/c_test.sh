#!/bin/sh
# Build and run tests/c/test_core.c in the dev image: GCC and clang with warnings as
# errors, then clang with ASAN and UBSAN (REQ-SYS-008 exact-size sweeps).
#   docker run --rm -v "$PWD":/src:ro lake-frame-dev:arm64 sh /src/tools/c_test.sh
set -eu
cd /src
OUT=$(mktemp -d)
BASE="-std=c11 -ffp-contract=off -Isrc/c -isystem src/c/vendor -Wall -Wextra -Werror -g"
case "$(uname -m)" in x86_64) BASE="$BASE -march=x86-64 -mtune=generic" ;; esac
# One command per line: under set -e a failure inside "a && b" would not stop the script.
gcc $BASE -O2 tests/c/test_core.c -o "$OUT/gcc"
"$OUT/gcc"
clang $BASE -O2 tests/c/test_core.c -o "$OUT/clang"
"$OUT/clang"
clang $BASE -O1 -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all \
    tests/c/test_core.c -o "$OUT/asan"
"$OUT/asan"
echo "c_test: passed on $(uname -m) (gcc, clang, clang+ASAN+UBSAN)"
