"""The generated sources match their generators."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "tools" / "gen_crc_tables.py"


@pytest.mark.skipif(not GEN.exists(), reason="needs the source tree")
def test_crc_tables_are_up_to_date():
    result = subprocess.run([sys.executable, str(GEN), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
