/* Status codes (REQ-SYS-006). 0 is success. The binding maps every other value to
 * one Python exception whose message starts with lkf_status_name(). */
#ifndef LKF_STATUS_H
#define LKF_STATUS_H

typedef enum lkf_status {
    LKF_OK = 0,
    /* decode checks 1 to 10 of REQ-FRM-005, in order: ValueError */
    LKF_ERR_FRAME_TRUNCATED_HEADER,
    LKF_ERR_FRAME_BAD_MAGIC,
    LKF_ERR_FRAME_BAD_VERSION,
    LKF_ERR_FRAME_RESERVED_FLAGS,
    LKF_ERR_FRAME_HEADER_CRC,
    LKF_ERR_FRAME_BAD_PAYLOAD_TYPE,
    LKF_ERR_FRAME_LENGTH,
    LKF_ERR_FRAME_PAYLOAD_TOO_LARGE,
    LKF_ERR_FRAME_TRUNCATED_PAYLOAD,
    LKF_ERR_FRAME_PAYLOAD_CRC,
    /* encoder, REQ-FRM-004 and gap G3 */
    LKF_ERR_FRAME_BAD_ARGUMENT, /* ValueError */
    LKF_ERR_FRAME_TOO_LARGE,    /* OverflowError */
    /* binding, gap G1 */
    LKF_ERR_FRAME_RANGE,     /* OverflowError */
    LKF_ERR_FRAME_TYPE,      /* TypeError */
    LKF_ERR_FRAME_BUFFER,    /* BufferError */
    LKF_ERR_FRAME_NO_MEMORY, /* MemoryError */
    LKF_STATUS_COUNT
} lkf_status;

/* "OK" or the status name without the LKF_ prefix, e.g. "ERR_FRAME_BAD_MAGIC".
 * Returns NULL for a value outside the enum. */
const char *lkf_status_name(int status);

#endif /* LKF_STATUS_H */
