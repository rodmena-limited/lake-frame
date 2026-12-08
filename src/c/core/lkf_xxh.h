/* XXH3 one-shot digests (REQ-FRM-002). The streaming state is xxHash's own XXH3_state_t,
 * used directly by the binding through XXH3_createState() for its 64-byte alignment. */
#ifndef LKF_XXH_H
#define LKF_XXH_H

#include <stddef.h>
#include <stdint.h>

uint64_t lkf_xxh3_64(const uint8_t *p, size_t n, uint64_t seed);

/* The 16-byte canonical form: high 64 bits first, each half big-endian (REQ-SYS-004). */
void lkf_xxh3_128(const uint8_t *p, size_t n, uint64_t seed, uint8_t out[16]);

#endif /* LKF_XXH_H */
