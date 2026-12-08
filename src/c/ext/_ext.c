/* lake_frame._ext: the CPython binding of lake-frame (MOD-01). The C core is included as
 * source, so the extension is one translation unit and exports only PyInit__ext. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#if PY_VERSION_HEX < 0x030D0000
#error "lake-frame needs CPython 3.13 or later (REQ-SYS-012)"
#endif

#include "core/core_unity.c"

#include "ext/ext_errors.c"
#include "ext/ext_testhooks.c"

#if defined(__x86_64__)
#define EXT_ARCH "x86_64"
#else
#define EXT_ARCH "aarch64"
#endif

#ifdef Py_GIL_DISABLED
#define EXT_FREE_THREADED 1
#else
#define EXT_FREE_THREADED 0
#endif

/* Per-module state (REQ-SYS-001: no mutable global state). The XXH3 heap types are added
 * in M1; M0 holds none, and traverse/clear are in place for them. */
typedef struct {
    PyObject *unused;
} ext_state;

static PyObject *ext_build_info(PyObject *module, PyObject *noargs) {
    (void)module;
    (void)noargs;
    unsigned xxh = XXH_versionNumber();
    char xxh_version[16];
    (void)snprintf(xxh_version, sizeof xxh_version, "%u.%u.%u", xxh / 10000u, xxh / 100u % 100u, xxh % 100u);
    return Py_BuildValue("{s:I,s:O,s:s,s:s,s:s,s:O}", "wire_version", (unsigned)LKF_WIRE_VERSION, "testing",
                         EXT_TESTING_FLAG ? Py_True : Py_False, "compiler", __VERSION__, "arch", EXT_ARCH,
                         "xxhash", xxh_version, "free_threaded", EXT_FREE_THREADED ? Py_True : Py_False);
}

static PyMethodDef ext_methods[] = {
    {"_build_info", ext_build_info, METH_NOARGS,
     "_build_info() -> dict\n\nWire version, compiler, architecture, vendored xxHash version, whether this is a "
     "free-threaded build, and whether test hooks are compiled in."},
    EXT_TEST_METHODS{NULL, NULL, 0, NULL},
};

static int ext_add_u32(PyObject *module, const char *name, uint32_t value) {
    return PyModule_Add(module, name, PyLong_FromUnsignedLong(value));
}

static int ext_exec(PyObject *module) {
    if (ext_add_u32(module, "WIRE_VERSION", LKF_WIRE_VERSION) < 0 ||
        ext_add_u32(module, "MAX_FRAME_BYTES", LKF_MAX_FRAME_BYTES) < 0 ||
        ext_add_u32(module, "MAX_PAYLOAD_BYTES", LKF_MAX_PAYLOAD_BYTES) < 0) {
        return -1;
    }
    return 0;
}

static int ext_traverse(PyObject *module, visitproc visit, void *arg) {
    ext_state *st = PyModule_GetState(module);
    Py_VISIT(st->unused);
    return 0;
}

static int ext_clear(PyObject *module) {
    ext_state *st = PyModule_GetState(module);
    Py_CLEAR(st->unused);
    return 0;
}

static void ext_free(void *module) { (void)ext_clear((PyObject *)module); }

static PyModuleDef_Slot ext_slots[] = {
    {Py_mod_exec, ext_exec},
    /* Not tested in sub-interpreters, so not offered to them. */
    {Py_mod_multiple_interpreters, Py_MOD_MULTIPLE_INTERPRETERS_NOT_SUPPORTED},
    /* REQ-SYS-009: the module keeps no state that needs the GIL. */
    {Py_mod_gil, Py_MOD_GIL_NOT_USED},
    {0, NULL},
};

static struct PyModuleDef ext_def = {
    PyModuleDef_HEAD_INIT,
    .m_name = "lake_frame._ext",
    .m_doc = "C core of lake_frame.",
    .m_size = sizeof(ext_state),
    .m_methods = ext_methods,
    .m_slots = ext_slots,
    .m_traverse = ext_traverse,
    .m_clear = ext_clear,
    .m_free = ext_free,
};

PyMODINIT_FUNC PyInit__ext(void) { return PyModuleDef_Init(&ext_def); }
