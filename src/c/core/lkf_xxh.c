/* XXH3 from the vendored xxhash.h 0.8.4 (src/c/vendor/README.md). XXH_INLINE_ALL makes
 * every xxHash function static, so the extension exports none of them. On x86_64 the
 * build pins -march=x86-64, so xxhash.h selects SSE2; on aarch64 it selects NEON. */
#include <string.h>

#include "core/lkf_xxh.h"

#define XXH_INLINE_ALL
#include "xxhash.h"

#if XXH_VERSION_NUMBER != 804
#error "src/c/vendor/xxhash.h is not xxHash 0.8.4"
#endif

uint64_t lkf_xxh3_64(const uint8_t *p, size_t n, uint64_t seed) { return XXH3_64bits_withSeed(p, n, seed); }

void lkf_xxh3_128(const uint8_t *p, size_t n, uint64_t seed, uint8_t out[16]) {
    XXH128_canonical_t canonical;
    XXH128_canonicalFromHash(&canonical, XXH3_128bits_withSeed(p, n, seed));
    memcpy(out, canonical.digest, 16);
}
