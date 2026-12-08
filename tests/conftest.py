"""Shared test setup.

LKF_EXPECT_INSTALLED=1 asserts that lake_frame comes from an installed wheel and not from
the source tree (Q9). LKF_EXPECT_TESTING=0 or 1 states which kind of build the run expects.
"""
import os
from pathlib import Path

import lake_frame

SRC = Path(__file__).resolve().parents[1] / "src"


def pytest_report_header(config):
    info = lake_frame._build_info()
    return f"lake_frame {lake_frame.__version__} from {Path(lake_frame.__file__).parent}: {info}"


def pytest_sessionstart(session):
    loaded = Path(lake_frame.__file__).resolve()
    if os.environ.get("LKF_EXPECT_INSTALLED") == "1":
        assert SRC not in loaded.parents, f"expected an installed wheel, imported {loaded}"
        assert "site-packages" in loaded.parts, f"expected an installed wheel, imported {loaded}"
    expect = os.environ.get("LKF_EXPECT_TESTING")
    if expect is not None:
        assert lake_frame._build_info()["testing"] is (expect == "1"), lake_frame._build_info()
