/* Build-time checks for the hosts lake-frame v1 supports (SPEC 1, section 2). */
#ifndef LKF_PLATFORM_H
#define LKF_PLATFORM_H

#if !defined(__BYTE_ORDER__) || __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "lake-frame supports little-endian hosts only (REQ-SYS-004)"
#endif

#if !defined(__linux__)
#error "lake-frame v1 builds on Linux only; FreeBSD and macOS come later"
#endif

#if !defined(__x86_64__) && !defined(__aarch64__)
#error "lake-frame v1 supports x86_64 and aarch64 only"
#endif

/* clang before 16 accepts target("+crc") without enabling the extension, and the
 * backend then fails on the CRC intrinsics. */
#if defined(__clang__) && __clang_major__ < 16
#error "clang 16 or later is required"
#endif

#if !defined(__STDC_VERSION__) || __STDC_VERSION__ < 201112L
#error "lake-frame is C11"
#endif

#endif /* LKF_PLATFORM_H */
