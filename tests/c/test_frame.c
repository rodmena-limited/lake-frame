/* C tests of the frame core, built without Python. Under ASAN, every decode input is a heap
 * block of exactly its own length, so a read past the end of a truncated frame, or of a
 * frame whose header claims more payload than there is, is reported (REQ-SYS-008). */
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

static const uint8_t HELLO[29] = {0x4c, 0x4b, 0x46, 0x31, 0x01, 0x01, 0x00, 0x00, 0x05, 0x00, 0x00, 0x00, 0x05, 0x00, 0x00,
                                  0x00, 0x4c, 0xbb, 0x71, 0x9a, 0x7e, 0xa6, 0x6b, 0xcd, 'h',  'e',  'l',  'l',  'o'};
static const uint8_t EMPTY[24] = {0x4c, 0x4b, 0x46, 0x31, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                                  0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x82, 0x47, 0x33, 0xea};

/* A frame in a heap block of exactly 24 + n bytes (at least 1, never malloc(0)). */
static uint8_t *make_frame(const uint8_t *payload, size_t n, uint8_t type, uint16_t flags, uint32_t raw) {
    uint8_t *f = malloc(LKF_HEADER_BYTES + n);
    if (f == NULL) {
        abort();
    }
    if (n > 0) {
        memcpy(f + LKF_HEADER_BYTES, payload, n);
    }
    lkf_frame_write_header(f, type, flags, raw, (uint32_t)n, lkf_crc32c(0, payload, n));
    return f;
}

/* decode_frame on a copy of buf[0, len) in a block of exactly len bytes. */
static lkf_status decode_exact(const uint8_t *buf, size_t len, int64_t max, lkf_frame_header *h) {
    uint8_t *copy = malloc(len == 0 ? 1 : len);
    if (copy == NULL) {
        abort();
    }
    if (len > 0) {
        memcpy(copy, buf, len);
    }
    lkf_status s = lkf_frame_decode(copy, len, max, h);
    free(copy);
    return s;
}

static void test_vectors(void) {
    uint8_t *f = make_frame((const uint8_t *)"hello", 5, 1, 0, 5);
    CHECK(memcmp(f, HELLO, 29) == 0);
    free(f);
    f = make_frame(NULL, 0, 1, 0, 0);
    CHECK(memcmp(f, EMPTY, 24) == 0);
    free(f);
    lkf_frame_header h;
    CHECK(decode_exact(HELLO, 29, LKF_MAX_PAYLOAD_BYTES, &h) == LKF_OK);
    CHECK(h.payload_type == 1 && h.flags == 0 && h.raw_length == 5 && h.payload_length == 5);
    CHECK(decode_exact(EMPTY, 24, 0, &h) == LKF_OK && h.payload_length == 0);
}

static void test_truncations_and_flips(void) {
    lkf_frame_header h;
    for (size_t cut = 0; cut < 29; cut++) {
        lkf_status want = cut < 24 ? LKF_ERR_FRAME_TRUNCATED_HEADER : LKF_ERR_FRAME_TRUNCATED_PAYLOAD;
        CHECK(decode_exact(HELLO, cut, LKF_MAX_PAYLOAD_BYTES, &h) == want);
        CHECK(lkf_frame_peek(HELLO, cut, &h) == (cut < 24 ? want : LKF_OK));
    }
    uint8_t flipped[29];
    for (int bit = 0; bit < 29 * 8; bit++) {
        memcpy(flipped, HELLO, 29);
        flipped[bit / 8] ^= (uint8_t)(1u << (bit % 8));
        lkf_status s = decode_exact(flipped, 29, LKF_MAX_PAYLOAD_BYTES, &h);
        CHECK(s != LKF_OK);
        if (bit < 4 * 8) {
            CHECK(s == LKF_ERR_FRAME_BAD_MAGIC);
        } else if (bit >= 24 * 8) {
            CHECK(s == LKF_ERR_FRAME_PAYLOAD_CRC);
        }
    }
}

static void test_exact_size_sweep(void) {
    uint8_t payload[64];
    for (size_t i = 0; i < sizeof payload; i++) {
        payload[i] = (uint8_t)(i * 37u + 11u);
    }
    lkf_frame_header h;
    for (size_t n = 0; n <= 64; n++) {
        uint8_t *f = make_frame(payload, n, 7, (uint16_t)(n & 1), (n & 1) ? 99999u : (uint32_t)n);
        for (size_t cut = 0; cut <= 24 + n; cut++) {
            lkf_status s = decode_exact(f, cut, LKF_MAX_PAYLOAD_BYTES, &h);
            CHECK(s == (cut < 24 ? LKF_ERR_FRAME_TRUNCATED_HEADER
                                 : cut < 24 + n ? LKF_ERR_FRAME_TRUNCATED_PAYLOAD : LKF_OK));
        }
        CHECK(h.payload_length == n && h.payload_type == 7);
        /* a header that claims 1 to 8 more payload bytes than the block holds */
        for (uint32_t extra = 1; extra <= 8; extra++) {
            uint8_t hdr[24];
            lkf_frame_write_header(hdr, 7, 1, 0, (uint32_t)n + extra, 0);
            memcpy(f, hdr, 24);
            CHECK(decode_exact(f, 24 + n, LKF_MAX_PAYLOAD_BYTES, &h) == LKF_ERR_FRAME_TRUNCATED_PAYLOAD);
        }
        free(f);
    }
}

static void test_limits(void) {
    lkf_frame_header h;
    CHECK(decode_exact(HELLO, 29, 5, &h) == LKF_OK);
    CHECK(decode_exact(HELLO, 29, 4, &h) == LKF_ERR_FRAME_PAYLOAD_TOO_LARGE);
    CHECK(decode_exact(EMPTY, 24, -1, &h) == LKF_ERR_FRAME_PAYLOAD_TOO_LARGE);
    uint8_t hdr[24];
    lkf_frame_write_header(hdr, 1, 1, 0, LKF_MAX_PAYLOAD_BYTES, 0);
    CHECK(lkf_frame_peek(hdr, 24, &h) == LKF_OK && h.payload_length == LKF_MAX_PAYLOAD_BYTES);
    CHECK(decode_exact(hdr, 24, LKF_MAX_PAYLOAD_BYTES, &h) == LKF_ERR_FRAME_TRUNCATED_PAYLOAD);
    lkf_frame_write_header(hdr, 1, 1, 0, LKF_MAX_PAYLOAD_BYTES + 1, 0);
    CHECK(lkf_frame_peek(hdr, 24, &h) == LKF_ERR_FRAME_LENGTH);
    lkf_frame_write_header(hdr, 1, 0, 6, 5, 0);
    CHECK(lkf_frame_peek(hdr, 24, &h) == LKF_ERR_FRAME_LENGTH);
    lkf_frame_write_header(hdr, 0, 0, 5, 5, 0);
    CHECK(lkf_frame_peek(hdr, 24, &h) == LKF_ERR_FRAME_BAD_PAYLOAD_TYPE);
}

static void test_encode_check(void) {
    const uint64_t big = UINT64_MAX;
    CHECK(lkf_frame_encode_check(1, 0, 5, 5) == LKF_OK);
    CHECK(lkf_frame_encode_check(255, 1, UINT32_MAX, 0) == LKF_OK);
    CHECK(lkf_frame_encode_check(1, 0, LKF_MAX_PAYLOAD_BYTES, LKF_MAX_PAYLOAD_BYTES) == LKF_OK);
    CHECK(lkf_frame_encode_check(0, 0, 5, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(256, 0, 5, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(big, 0, 5, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(1, 2, 5, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(1, big, 5, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(1, 0, 4, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(1, 0, (uint64_t)UINT32_MAX + 1, 5) == LKF_ERR_FRAME_TOO_LARGE);
    CHECK(lkf_frame_encode_check(1, 1, big, 5) == LKF_ERR_FRAME_TOO_LARGE);
    CHECK(lkf_frame_encode_check(1, 1, 5, (size_t)LKF_MAX_PAYLOAD_BYTES + 1) == LKF_ERR_FRAME_TOO_LARGE);
    /* order: argument errors before size errors, and the raw_length match last */
    CHECK(lkf_frame_encode_check(0, 0, big, 5) == LKF_ERR_FRAME_BAD_ARGUMENT);
    CHECK(lkf_frame_encode_check(1, 0, big, 5) == LKF_ERR_FRAME_TOO_LARGE);
}

int main(void) {
    test_vectors();
    test_truncations_and_flips();
    test_exact_size_sweep();
    test_limits();
    test_encode_check();
    printf("test_frame: %d checks, %d failures\n", checks, failures);
    return failures != 0;
}
