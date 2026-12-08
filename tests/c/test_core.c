/* C tests of the core, built without Python. Under ASAN, the exact-size sweeps check
 * REQ-SYS-008: every input is a heap block of exactly its own size, so a read one byte past
 * the end, or before the start, is reported. */
#include "core/core_unity.c"

#include <stdio.h>
#include <stdlib.h>

static int checks;
static int failures;

#define CHECK(cond)                                                                \
    do {                                                                           \
        checks++;                                                                  \
        if (!(cond)) {                                                             \
            failures++;                                                            \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                          \
    } while (0)

/* An independent CRC-32C, bit by bit from the definition. */
static uint32_t crc_bitwise(uint32_t crc, const uint8_t *p, size_t n) {
    uint32_t reg = ~crc;
    for (size_t i = 0; i < n; i++) {
        reg ^= p[i];
        for (int b = 0; b < 8; b++) {
            reg = (reg & 1u) ? (reg >> 1) ^ 0x82F63B78u : reg >> 1;
        }
    }
    return ~reg;
}

static void fill(uint8_t *p, size_t n, unsigned salt) {
    for (size_t i = 0; i < n; i++) {
        p[i] = (uint8_t)(i * 131u + salt * 7u + 1u);
    }
}

static void test_status_names(void) {
    CHECK(strcmp(lkf_status_name(LKF_OK), "OK") == 0);
    for (int s = 1; s < LKF_STATUS_COUNT; s++) {
        CHECK(lkf_status_name(s) != NULL && strncmp(lkf_status_name(s), "ERR_FRAME_", 10) == 0);
    }
    CHECK(lkf_status_name(LKF_STATUS_COUNT) == NULL);
    CHECK(lkf_status_name(-1) == NULL);
}

static void test_crc_paths(void) {
    const uint8_t *v = (const uint8_t *)"123456789";
    lkf_crc_path hw = lkf_crc32c_hw_path();
    for (int path = 0; path < LKF_CRC_PATH_COUNT; path++) {
        uint32_t out = 0;
        int ok = lkf_crc32c_via((lkf_crc_path)path, 0, v, 9, &out);
        CHECK(ok == (path == LKF_CRC_PATH_SOFT || path == (int)hw));
        if (ok) {
            CHECK(out == 0xE3069283u);
        }
    }
    lkf_crc_path ran = LKF_CRC_PATH_COUNT;
    CHECK(lkf_crc32c_ex(lkf_crc32c(0, v, 4), v + 4, 5, &ran) == 0xE3069283u);
    CHECK(ran == hw);
    CHECK(lkf_crc32c(0, NULL, 0) == 0);
    CHECK(lkf_crc_path_name(LKF_CRC_PATH_COUNT) == NULL && lkf_crc_path_name(-1) == NULL);
#if defined(__aarch64__)
    CHECK(strcmp(lkf_crc_path_name(hw), "soft") == 0 || strcmp(lkf_crc_path_name(hw), "armv8") == 0);
#else
    CHECK(strcmp(lkf_crc_path_name(hw), "soft") == 0 || strcmp(lkf_crc_path_name(hw), "sse42") == 0);
#endif
}

static void test_crc_exact_sizes(void) {
    lkf_crc_path paths[2] = {LKF_CRC_PATH_SOFT, lkf_crc32c_hw_path()};
    for (size_t n = 0; n <= 64; n++) {
        for (size_t off = 0; off < 8; off++) {
            uint8_t *exact = malloc(off + n == 0 ? 1 : off + n); /* never malloc(0) */
            CHECK(exact != NULL);
            if (exact == NULL) {
                return;
            }
            uint8_t *p = exact + off;
            fill(p, n, (unsigned)(n + off));
            uint32_t want = crc_bitwise(0x1234u, p, n);
            for (int i = 0; i < 2; i++) {
                uint32_t got = 0;
                CHECK(lkf_crc32c_via(paths[i], 0x1234u, p, n, &got) == 1);
                CHECK(got == want);
            }
            free(exact);
        }
    }
}

static void test_xxh3_exact_sizes(void) {
    for (size_t n = 0; n <= 2100; n += (n < 300 ? 1 : 97)) {
        for (size_t off = 0; off < 8; off++) {
            uint8_t *exact = malloc(off + n == 0 ? 1 : off + n);
            uint8_t *aligned = malloc(n == 0 ? 1 : n);
            CHECK(exact != NULL && aligned != NULL);
            if (exact == NULL || aligned == NULL) {
                free(exact);
                free(aligned);
                return;
            }
            uint8_t *p = exact + off;
            fill(p, n, (unsigned)n);
            memcpy(aligned, p, n);
            uint64_t seed = 0x9E3779B97F4A7C15u * (uint64_t)(n + 1);
            CHECK(lkf_xxh3_64(p, n, seed) == lkf_xxh3_64(aligned, n, seed)); /* alignment does not matter */
            uint8_t a[16];
            uint8_t b[16];
            lkf_xxh3_128(p, n, seed, a);
            lkf_xxh3_128(aligned, n, seed, b);
            CHECK(memcmp(a, b, 16) == 0);
            XXH3_state_t *st = XXH3_createState();
            CHECK(st != NULL && XXH3_64bits_reset_withSeed(st, seed) == XXH_OK);
            CHECK(XXH3_64bits_update(st, p, n / 3) == XXH_OK && XXH3_64bits_update(st, p + n / 3, n - n / 3) == XXH_OK);
            CHECK(XXH3_64bits_digest(st) == lkf_xxh3_64(p, n, seed)); /* streaming equals one-shot */
            XXH3_freeState(st);
            free(aligned);
            free(exact);
        }
    }
}

static void test_xxh3_vectors(void) {
    static const uint8_t empty128[16] = {0x99, 0xaa, 0x06, 0xd3, 0x01, 0x47, 0x98, 0xd8,
                                         0x60, 0x01, 0xc3, 0x24, 0x46, 0x8d, 0x49, 0x7f};
    uint8_t out[16];
    CHECK(lkf_xxh3_64(NULL, 0, 0) == 0x2D06800538D394C2u);
    CHECK(lkf_xxh3_64((const uint8_t *)"abc", 3, 0) == 0x78AF5F94892F3950u);
    lkf_xxh3_128(NULL, 0, 0, out);
    CHECK(memcmp(out, empty128, 16) == 0);
}

int main(void) {
    test_status_names();
    test_crc_paths();
    test_crc_exact_sizes();
    test_xxh3_vectors();
    test_xxh3_exact_sizes();
    printf("test_core (%s path): %d checks, %d failures\n", lkf_crc_path_name(lkf_crc32c_hw_path()), checks, failures);
    return failures != 0;
}
