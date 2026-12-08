/* Frame header encode and decode. Every multi-byte field is read and written with memcpy
 * in little-endian order (REQ-SYS-004); lkf_platform.h stops the build on a big-endian host. */
#include <string.h>

#include "core/lkf_crc32c.h"
#include "core/lkf_frame.h"
#include "core/lkf_wire.h"

static uint16_t lkf_load16(const uint8_t *p) {
    uint16_t v;
    memcpy(&v, p, sizeof v);
    return v;
}

static uint32_t lkf_load32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, sizeof v);
    return v;
}

static void lkf_store16(uint8_t *p, uint16_t v) { memcpy(p, &v, sizeof v); }

static void lkf_store32(uint8_t *p, uint32_t v) { memcpy(p, &v, sizeof v); }

/* The single fetch of REQ-SYS-007: each header byte is loaded from buf exactly once.
 * memcpy is not enough. C lets the compiler assume no other thread writes buf, and at -O3
 * GCC 14 on x86_64 dropped a memcpy copy and loaded bytes 8 to 15 from buf twice, once for
 * the checks and once for the result (SPEC 1, section 7). A volatile load cannot be
 * repeated or removed, so the checks and the result both come from these loads. */
static void lkf_fetch_header(uint8_t hdr[LKF_HEADER_BYTES], const uint8_t *buf) {
    const volatile uint8_t *src = buf;
    for (size_t i = 0; i < LKF_HEADER_BYTES; i++) {
        hdr[i] = src[i];
    }
}

lkf_status lkf_frame_peek(const uint8_t *buf, size_t len, lkf_frame_header *h) {
    if (len < LKF_HEADER_BYTES) { /* check 1 */
        return LKF_ERR_FRAME_TRUNCATED_HEADER;
    }
    uint8_t hdr[LKF_HEADER_BYTES]; /* nothing below reads buf */
    lkf_fetch_header(hdr, buf);
    if (lkf_load32(hdr) != LKF_MAGIC) { /* check 2 */
        return LKF_ERR_FRAME_BAD_MAGIC;
    }
    if (hdr[4] != LKF_WIRE_VERSION) { /* check 3 */
        return LKF_ERR_FRAME_BAD_VERSION;
    }
    uint16_t flags = lkf_load16(hdr + 6);
    if ((flags & ~LKF_FLAG_COMPRESSED) != 0) { /* check 4 */
        return LKF_ERR_FRAME_RESERVED_FLAGS;
    }
    if (lkf_crc32c(0, hdr, 20) != lkf_load32(hdr + 20)) { /* check 5 */
        return LKF_ERR_FRAME_HEADER_CRC;
    }
    if (hdr[5] == 0) { /* check 6 */
        return LKF_ERR_FRAME_BAD_PAYLOAD_TYPE;
    }
    uint32_t raw_length = lkf_load32(hdr + 8);
    uint32_t payload_length = lkf_load32(hdr + 12);
    if (payload_length > LKF_MAX_PAYLOAD_BYTES ||
        ((flags & LKF_FLAG_COMPRESSED) == 0 && raw_length != payload_length)) { /* check 7 */
        return LKF_ERR_FRAME_LENGTH;
    }
    h->payload_type = hdr[5];
    h->flags = flags;
    h->raw_length = raw_length;
    h->payload_length = payload_length;
    h->payload_crc32c = lkf_load32(hdr + 16);
    return LKF_OK;
}

lkf_status lkf_frame_bounds(const lkf_frame_header *h, size_t len, int64_t max_payload) {
    if (max_payload < 0 || (uint64_t)h->payload_length > (uint64_t)max_payload) { /* check 8 */
        return LKF_ERR_FRAME_PAYLOAD_TOO_LARGE;
    }
    /* check 9; check 1 passed, so len >= 24 and the subtraction cannot wrap */
    if (len - LKF_HEADER_BYTES < (size_t)h->payload_length) {
        return LKF_ERR_FRAME_TRUNCATED_PAYLOAD;
    }
    return LKF_OK;
}

lkf_status lkf_frame_payload_crc(const lkf_frame_header *h, const uint8_t *buf) {
    if (lkf_crc32c(0, buf + LKF_HEADER_BYTES, h->payload_length) != h->payload_crc32c) { /* check 10 */
        return LKF_ERR_FRAME_PAYLOAD_CRC;
    }
    return LKF_OK;
}

lkf_status lkf_frame_decode(const uint8_t *buf, size_t len, int64_t max_payload, lkf_frame_header *h) {
    lkf_status s = lkf_frame_peek(buf, len, h);
    if (s == LKF_OK) {
        s = lkf_frame_bounds(h, len, max_payload);
    }
    if (s == LKF_OK) {
        s = lkf_frame_payload_crc(h, buf);
    }
    return s;
}

lkf_status lkf_frame_encode_check(uint64_t payload_type, uint64_t flags, uint64_t raw_length, size_t payload_length) {
    if (payload_type < 1 || payload_type > 255 || (flags & ~(uint64_t)LKF_FLAG_COMPRESSED) != 0) {
        return LKF_ERR_FRAME_BAD_ARGUMENT;
    }
    if (raw_length > UINT32_MAX || payload_length > LKF_MAX_PAYLOAD_BYTES) {
        return LKF_ERR_FRAME_TOO_LARGE;
    }
    if ((flags & LKF_FLAG_COMPRESSED) == 0 && raw_length != payload_length) {
        return LKF_ERR_FRAME_BAD_ARGUMENT;
    }
    return LKF_OK;
}

void lkf_frame_write_header(uint8_t out[24], uint8_t payload_type, uint16_t flags, uint32_t raw_length,
                            uint32_t payload_length, uint32_t payload_crc32c) {
    lkf_store32(out, LKF_MAGIC);
    out[4] = (uint8_t)LKF_WIRE_VERSION;
    out[5] = payload_type;
    lkf_store16(out + 6, flags);
    lkf_store32(out + 8, raw_length);
    lkf_store32(out + 12, payload_length);
    lkf_store32(out + 16, payload_crc32c);
    lkf_store32(out + 20, lkf_crc32c(0, out, 20));
}
