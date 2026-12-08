from typing import Final

__version__: Final[str]
WIRE_VERSION: Final[int]
MAX_FRAME_BYTES: Final[int]
MAX_PAYLOAD_BYTES: Final[int]

def _build_info() -> dict[str, object]: ...
