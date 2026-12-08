"""What /proc/cpuinfo says about the CRC instructions, as an oracle that is independent
of the module's own detection (getauxval or __builtin_cpu_supports). Returns None when
cpuinfo is missing or has no feature line for this architecture. Rosetta, which runs the
emulated amd64 image on Apple silicon, writes x86 flags into cpuinfo, so the check runs
there too."""
import platform
from pathlib import Path


def expected_crc_path():
    try:
        text = Path("/proc/cpuinfo").read_text()
    except OSError:
        return None
    machine = platform.machine()
    key = {"aarch64": "Features", "x86_64": "flags"}.get(machine)
    lines = [line.split(":", 1)[1].split() for line in text.splitlines() if line.split(":")[0].strip() == key]
    if not lines:
        return None
    if machine == "aarch64":
        return "armv8" if all("crc32" in words for words in lines) else "soft"
    return "sse42" if all("sse4_2" in words for words in lines) else "soft"
