/* The frame header (MOD-01 frame layout, REQ-FRM-003 to REQ-FRM-009).
 *
 * The decoder copies the 24 header bytes once and checks and parses only the copy, so
 * each field is fetched from the caller's buffer exactly once (REQ-SYS-007). The checks
 * run in the order of REQ-FRM-005 and stop at the first failure. */
#ifndef LKF_FRAME_H
#define LKF_FRAME_H

#include <stddef.h>
#include <stdint.h>

#include "core/lkf_status.h"

typedef struct {
    uint8_t payload_type;
    uint16_t flags;
    uint32_t raw_length;
    uint32_t payload_length;
    uint32_t payload_crc32c;
} lkf_frame_header;

/* Checks 1 to 7 on buf[0, len), filling *h when they pass (REQ-FRM-008). */
lkf_status lkf_frame_peek(const uint8_t *buf, size_t len, lkf_frame_header *h);

/* Checks 8 and 9 for a header that passed checks 1 to 7. max_payload below zero lets
 * no payload through, not even an empty one (gap G2). */
lkf_status lkf_frame_bounds(const lkf_frame_header *h, size_t len, int64_t max_payload);

/* Check 10: buf holds at least 24 + h->payload_length bytes (check 9 passed). */
lkf_status lkf_frame_payload_crc(const lkf_frame_header *h, const uint8_t *buf);

/* All ten checks, as decode_frame applies them. */
lkf_status lkf_frame_decode(const uint8_t *buf, size_t len, int64_t max_payload, lkf_frame_header *h);

/* Encoder arguments (REQ-FRM-004, gap G3), in this order: payload_type outside [1, 255]
 * and then a reserved flag bit are ERR_FRAME_BAD_ARGUMENT; raw_length above 2^32 - 1 and
 * then a payload above MAX_PAYLOAD_BYTES are ERR_FRAME_TOO_LARGE; last, raw_length unequal
 * to the payload length with COMPRESSED clear is ERR_FRAME_BAD_ARGUMENT. */
lkf_status lkf_frame_encode_check(uint64_t payload_type, uint64_t flags, uint64_t raw_length, size_t payload_length);

/* Writes the 24 header bytes for arguments that passed lkf_frame_encode_check. */
void lkf_frame_write_header(uint8_t out[24], uint8_t payload_type, uint16_t flags, uint32_t raw_length,
                            uint32_t payload_length, uint32_t payload_crc32c);

#endif /* LKF_FRAME_H */
