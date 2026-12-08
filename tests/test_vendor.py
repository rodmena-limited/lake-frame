"""The vendored xxhash.h is byte-identical to the pinned upstream release."""
import hashlib
import re
from pathlib import Path

import pytest

VENDOR = Path(__file__).resolve().parents[1] / "src" / "c" / "vendor"


@pytest.mark.skipif(not (VENDOR / "xxhash.h").exists(), reason="needs the source tree")
def test_xxhash_matches_its_pin():
    table = (VENDOR / "README.md").read_text()
    pin = re.search(r"\| `xxhash\.h` \|[^|]*\| v0\.8\.4 \| `([0-9a-f]{64})` \|", table)
    assert pin is not None, "the README table has no v0.8.4 row with a SHA-256"
    digest = hashlib.sha256((VENDOR / "xxhash.h").read_bytes()).hexdigest()
    assert digest == pin.group(1)
