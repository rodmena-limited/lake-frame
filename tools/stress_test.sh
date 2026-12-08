#!/bin/sh
# Q4 stress gate without TSAN: 16 threads for LKF_STRESS_SECONDS (default 10) on each
# interpreter, from a dev build, then the REQ-SYS-007 writer-thread test for the same time.
# Each interpreter gets a fresh copy of the read-only source.
#   docker run --rm -v "$PWD":/src:ro lake-frame-dev:arm64 sh /src/tools/stress_test.sh [cp314t ...]
set -eu
INTERPS=${*:-cp313 cp313t cp314 cp314t cp315 cp315t}
export LKF_STRESS_SECONDS="${LKF_STRESS_SECONDS:-10}"
export LKF_SINGLE_FETCH_SECONDS="$LKF_STRESS_SECONDS"
for py in $INTERPS; do
    w=$(mktemp -d)
    tar -C /src --exclude=.git --exclude=build --exclude='*.so' --exclude=__pycache__ -cf - . | tar -C "$w" -xf -
    cd "$w"
    LKF_BUILD=dev "/opt/venv/$py/bin/python" setup.py -q build_ext --inplace >build.log 2>&1 || { cat build.log; exit 1; }
    echo "=== $py $(uname -m), $LKF_STRESS_SECONDS s"
    PYTHONPATH=src "/opt/venv/$py/bin/python" -m pytest -p no:cacheprovider -s tests/stress tests/test_frame_single_fetch.py
    cd /
done
echo "stress_test: passed on $(uname -m): $INTERPS"
