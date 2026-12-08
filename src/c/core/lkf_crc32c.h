/* CRC-32C (REQ-FRM-001): Castagnoli, reflected 0x82F63B78, init and final XOR 0xFFFFFFFF.
 * Three paths compute it: slice-by-8 everywhere, the SSE4.2 crc32 instruction on x86_64
 * and the CRC extension on aarch64. The CPU is asked on every call, so no state is kept. */
#ifndef LKF_CRC32C_H
#define LKF_CRC32C_H

#include <stddef.h>
#include <stdint.h>

typedef enum lkf_crc_path {
    LKF_CRC_PATH_SOFT = 0, /* slice-by-8 */
    LKF_CRC_PATH_SSE42,    /* x86_64 SSE4.2 */
    LKF_CRC_PATH_ARMV8,    /* aarch64 CRC extension */
    LKF_CRC_PATH_COUNT
} lkf_crc_path;

/* "soft", "sse42" or "armv8"; NULL outside the enum. */
const char *lkf_crc_path_name(int path);

/* The hardware path this CPU offers, or LKF_CRC_PATH_SOFT if it offers none. */
lkf_crc_path lkf_crc32c_hw_path(void);

/* CRC-32C of p[0, n) continuing `crc`, the result of an earlier call (0 to start). p may be
 * NULL when n is 0. If `ran` is not NULL it receives the path that computed the result. */
uint32_t lkf_crc32c_ex(uint32_t crc, const uint8_t *p, size_t n, lkf_crc_path *ran);
uint32_t lkf_crc32c(uint32_t crc, const uint8_t *p, size_t n);

/* The same through one named path. Returns 0, leaving *out unchanged, if this CPU lacks it. */
int lkf_crc32c_via(lkf_crc_path path, uint32_t crc, const uint8_t *p, size_t n, uint32_t *out);

#endif /* LKF_CRC32C_H */
