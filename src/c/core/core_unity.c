/* The C core, included by src/c/ext/_ext.c so the extension is one translation unit.
 * Nothing in the core includes Python.h. */
#include "core/lkf_platform.h"
#include "core/lkf_wire.h"
#include "core/lkf_status.c"
#include "core/lkf_xxh.c"
