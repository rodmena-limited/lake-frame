/* CRC-32C paths and the per-call dispatch (REQ-FRM-001, REQ-SYS-001). Every multi-byte load
 * is a memcpy (REQ-SYS-004), and no path reads outside p[0, n) (REQ-SYS-008). */
#include <string.h>

#include "core/lkf_crc32c.h"
#include "gen/crc32c_tables.inc"

static const char *const lkf_crc_path_names[LKF_CRC_PATH_COUNT] = {"soft", "sse42", "armv8"};

const char *lkf_crc_path_name(int path) {
    if (path < 0 || path >= LKF_CRC_PATH_COUNT) {
        return NULL;
    }
    return lkf_crc_path_names[path];
}

/* All paths work on the register: the CRC with its final XOR undone. */
static uint32_t lkf_crc32c_soft(uint32_t reg, const uint8_t *p, size_t n) {
    const uint32_t(*t)[256] = lkf_crc32c_table;
    while (n >= 8) {
        uint64_t w;
        memcpy(&w, p, 8);
        w ^= reg;
        reg = t[7][w & 0xFF] ^ t[6][(w >> 8) & 0xFF] ^ t[5][(w >> 16) & 0xFF] ^ t[4][(w >> 24) & 0xFF] ^
              t[3][(w >> 32) & 0xFF] ^ t[2][(w >> 40) & 0xFF] ^ t[1][(w >> 48) & 0xFF] ^ t[0][w >> 56];
        p += 8;
        n -= 8;
    }
    while (n > 0) {
        reg = t[0][(reg ^ *p) & 0xFF] ^ (reg >> 8);
        p++;
        n--;
    }
    return reg;
}

#if defined(__x86_64__)
#include <nmmintrin.h>

__attribute__((target("sse4.2"))) static uint32_t lkf_crc32c_sse42(uint32_t reg, const uint8_t *p, size_t n) {
    uint64_t r = reg;
    while (n >= 8) {
        uint64_t w;
        memcpy(&w, p, 8);
        r = _mm_crc32_u64(r, w);
        p += 8;
        n -= 8;
    }
    uint32_t r32 = (uint32_t)r;
    while (n > 0) {
        r32 = _mm_crc32_u8(r32, *p);
        p++;
        n--;
    }
    return r32;
}

lkf_crc_path lkf_crc32c_hw_path(void) {
    return __builtin_cpu_supports("sse4.2") ? LKF_CRC_PATH_SSE42 : LKF_CRC_PATH_SOFT;
}

#elif defined(__aarch64__)
#include <arm_acle.h>
#include <sys/auxv.h>
#ifndef HWCAP_CRC32
#define HWCAP_CRC32 (1UL << 7)
#endif

__attribute__((target("+crc"))) static uint32_t lkf_crc32c_armv8(uint32_t reg, const uint8_t *p, size_t n) {
    while (n >= 8) {
        uint64_t w;
        memcpy(&w, p, 8);
        reg = __crc32cd(reg, w);
        p += 8;
        n -= 8;
    }
    while (n > 0) {
        reg = __crc32cb(reg, *p);
        p++;
        n--;
    }
    return reg;
}

lkf_crc_path lkf_crc32c_hw_path(void) {
    return (getauxval(AT_HWCAP) & HWCAP_CRC32) ? LKF_CRC_PATH_ARMV8 : LKF_CRC_PATH_SOFT;
}
#endif

static uint32_t lkf_crc32c_run(lkf_crc_path path, uint32_t crc, const uint8_t *p, size_t n) {
    uint32_t reg = ~crc;
    switch (path) {
#if defined(__x86_64__)
    case LKF_CRC_PATH_SSE42:
        reg = lkf_crc32c_sse42(reg, p, n);
        break;
#elif defined(__aarch64__)
    case LKF_CRC_PATH_ARMV8:
        reg = lkf_crc32c_armv8(reg, p, n);
        break;
#endif
    default:
        reg = lkf_crc32c_soft(reg, p, n);
        break;
    }
    return ~reg;
}

uint32_t lkf_crc32c_ex(uint32_t crc, const uint8_t *p, size_t n, lkf_crc_path *ran) {
    lkf_crc_path path = lkf_crc32c_hw_path();
    if (ran != NULL) {
        *ran = path;
    }
    return lkf_crc32c_run(path, crc, p, n);
}

uint32_t lkf_crc32c(uint32_t crc, const uint8_t *p, size_t n) { return lkf_crc32c_ex(crc, p, n, NULL); }

int lkf_crc32c_via(lkf_crc_path path, uint32_t crc, const uint8_t *p, size_t n, uint32_t *out) {
    if (path != LKF_CRC_PATH_SOFT && path != lkf_crc32c_hw_path()) {
        return 0;
    }
    *out = lkf_crc32c_run(path, crc, p, n);
    return 1;
}
