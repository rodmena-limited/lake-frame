/* XXH3 from the vendored xxhash.h 0.8.4 (src/c/vendor/README.md). XXH_INLINE_ALL makes
 * every xxHash function static, so the extension exports none of them. On x86_64 the
 * build pins -march=x86-64, so xxhash.h selects SSE2; on aarch64 it selects NEON. */
#define XXH_INLINE_ALL
#include "xxhash.h"

#if XXH_VERSION_NUMBER != 804
#error "src/c/vendor/xxhash.h is not xxHash 0.8.4"
#endif
