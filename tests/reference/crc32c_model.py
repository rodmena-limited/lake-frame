"""CRC-32C as the Common contract defines it (section 3).

Reflected polynomial 0x82F63B78, initial value 0xFFFFFFFF, final XOR 0xFFFFFFFF. Passing a
previous result as `crc` continues it, so crc32c(b, crc32c(a)) == crc32c(a + b).

crc32c_bitwise() follows the definition bit by bit. crc32c() is the same computation a
byte at a time, through a table this module builds from crc32c_bitwise's rule; the tests
check the two agree. Neither shares code with the C slice-by-8 tables or their generator.
"""

POLY = 0x82F63B78
MASK32 = 0xFFFFFFFF


def _shift_byte(reg):
    for _ in range(8):
        reg = (reg >> 1) ^ POLY if reg & 1 else reg >> 1
    return reg


_TABLE = [_shift_byte(i) for i in range(256)]


def _check(crc):
    if not 0 <= crc <= MASK32:
        raise OverflowError("crc out of range")


def crc32c_bitwise(data, crc=0):
    _check(crc)
    reg = crc ^ MASK32
    for byte in bytes(data):
        reg = _shift_byte(reg ^ byte)
    return reg ^ MASK32


def crc32c(data, crc=0):
    _check(crc)
    reg = crc ^ MASK32
    table = _TABLE
    for byte in bytes(data):
        reg = table[(reg ^ byte) & 0xFF] ^ (reg >> 8)
    return reg ^ MASK32
