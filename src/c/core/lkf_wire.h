/* Wire constants of MOD-01. */
#ifndef LKF_WIRE_H
#define LKF_WIRE_H

#include <stdint.h>

#define LKF_WIRE_VERSION 1u         /* the frame header's version byte (REQ-SYS-011) */
#define LKF_HEADER_BYTES 24u
#define LKF_MAGIC 0x31464B4Cu       /* "LKF1" read as a little-endian uint32 */
#define LKF_FLAG_COMPRESSED 0x0001u
#define LKF_MAX_FRAME_BYTES UINT32_MAX
#define LKF_MAX_PAYLOAD_BYTES (UINT32_MAX - LKF_HEADER_BYTES)

#endif /* LKF_WIRE_H */
