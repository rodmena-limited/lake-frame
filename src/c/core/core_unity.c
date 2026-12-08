/* The C core, included by src/c/ext/_ext.c and by the C tests, so each is one translation
 * unit. Nothing in the core includes Python.h. */
#include "core/lkf_platform.h"
#include "core/lkf_wire.h"
#include "core/lkf_status.c"
#include "core/lkf_crc32c.c"
#include "core/lkf_xxh.c"
#include "core/lkf_frame.c"
