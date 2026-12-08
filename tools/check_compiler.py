"""Exit non-zero unless the imported lake_frame was compiled by the named compiler (gcc or clang)."""
import sys

import lake_frame

wanted = sys.argv[1]
compiler = lake_frame._build_info()["compiler"]
print(f"compiler: {compiler}")
if ("clang" in compiler.lower()) != (wanted == "clang"):
    sys.exit(f"expected a {wanted} build, got {compiler!r}")
