#!/bin/sh
# Build and test lake-frame in the dev image, for each interpreter and with GCC and clang:
#   1. a dev build in place (warnings are errors, test hooks in), tested from the tree;
#   2. a release wheel, installed in a fresh venv and tested from outside the tree.
# The source is mounted read-only and copied, so builds for two architectures never share
# a build directory.
#   docker run --rm -v "$PWD":/src:ro lake-frame-dev:arm64 sh /src/tools/dev_test.sh [cp313 ...]
set -eu
INTERPS=${*:-cp313 cp313t cp314 cp314t cp315 cp315t}
COMPILERS=${COMPILERS:-gcc clang}
PASS=0
for py in $INTERPS; do
    for cc in $COMPILERS; do
        echo "=== $py $cc $(uname -m)"
        w=$(mktemp -d)
        tar -C /src --exclude=.git --exclude=build --exclude=dist --exclude='*.so' --exclude=__pycache__ -cf - . | tar -C "$w" -xf -
        cd "$w"
        CC=$cc LKF_BUILD=dev "/opt/venv/$py/bin/python" setup.py -q build_ext --inplace >build.log 2>&1 || { cat build.log; exit 1; }
        PYTHONPATH=src "/opt/venv/$py/bin/python" "$w/tools/check_compiler.py" "$cc"
        LKF_EXPECT_TESTING=1 PYTHONPATH=src "/opt/venv/$py/bin/python" -m pytest tests
        CC=$cc uv build -q --wheel --no-build-isolation --python "/opt/venv/$py/bin/python" --out-dir "$w/dist" >wheel.log 2>&1 \
            || { cat wheel.log; exit 1; }
        uv venv -q --python "/opt/venv/$py/bin/python" "$w/wv"
        uv pip install -q --python "$w/wv/bin/python" -r /opt/requirements-test.txt "$w"/dist/*.whl
        case "$py" in *t) ;; *) uv pip install -q --python "$w/wv/bin/python" -r /opt/requirements-oracle.txt ;; esac
        echo "wheel: $(basename "$w"/dist/*.whl)"
        cd /
        "$w/wv/bin/python" "$w/tools/check_compiler.py" "$cc"
        LKF_EXPECT_TESTING=0 LKF_EXPECT_INSTALLED=1 "$w/wv/bin/python" -m pytest -p no:cacheprovider "$w/tests"
        rm -rf "$w"
        PASS=$((PASS + 1))
    done
done
echo "dev_test: $PASS build(s) passed on $(uname -m): $INTERPS x $COMPILERS"
