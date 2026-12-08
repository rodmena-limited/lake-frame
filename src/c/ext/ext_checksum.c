/* crc32c(), xxh3_64() and xxh3_128() (REQ-FRM-001, REQ-FRM-002). The input is pinned by
 * its Py_buffer for the whole computation, and the thread state is released when the
 * input is longer than EXT_DETACH_ABOVE bytes (REQ-SYS-003). */

typedef enum { EXT_SUM_CRC32C, EXT_SUM_XXH3_64, EXT_SUM_XXH3_128 } ext_sum_kind;

typedef struct {
    uint64_t value;  /* CRC-32C or XXH3-64 */
    uint8_t wide[16]; /* XXH3-128, canonical */
} ext_sum_result;

static void ext_sum_compute(ext_sum_kind kind, uint64_t arg, const uint8_t *p, size_t n, ext_sum_result *r) {
    switch (kind) {
    case EXT_SUM_CRC32C:
        r->value = lkf_crc32c((uint32_t)arg, p, n);
        break;
    case EXT_SUM_XXH3_64:
        r->value = lkf_xxh3_64(p, n, arg);
        break;
    case EXT_SUM_XXH3_128:
        lkf_xxh3_128(p, n, arg, r->wide);
        break;
    }
}

/* argname is "crc" (CRC-32C, at most 2^32 - 1) or "seed" (XXH3, at most 2^64 - 1). */
static PyObject *ext_sum(PyObject *module, const ext_sig *sig, ext_sum_kind kind, PyObject *const *args,
                         Py_ssize_t nargs, PyObject *kwnames) {
    PyObject *a[2];
    uint64_t arg = 0;
    uint64_t max = kind == EXT_SUM_CRC32C ? UINT32_MAX : UINT64_MAX;
    Py_buffer view;
    if (ext_parse(sig, args, nargs, kwnames, a) < 0 ||
        (a[1] != NULL && ext_arg_range(sig, sig->names[1], a[1], max, &arg) < 0) ||
        ext_arg_buffer(sig, "buf", a[0], &view) < 0) {
        return NULL;
    }
    const uint8_t *p = view.buf;
    size_t n = (size_t)view.len;
    ext_sum_result r;
    if (view.len > EXT_DETACH_ABOVE) {
        ext_note_detach(PyModule_GetState(module));
        Py_BEGIN_ALLOW_THREADS
        ext_sum_compute(kind, arg, p, n, &r);
        Py_END_ALLOW_THREADS
    } else {
        ext_sum_compute(kind, arg, p, n, &r);
    }
    PyBuffer_Release(&view);
    if (kind == EXT_SUM_XXH3_128) {
        return PyBytes_FromStringAndSize((const char *)r.wide, 16);
    }
    return PyLong_FromUnsignedLongLong(r.value);
}

static PyObject *ext_crc32c(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    static const char *const names[] = {"buf", "crc", NULL};
    static const ext_sig sig = {"crc32c", names, 1};
    return ext_sum(module, &sig, EXT_SUM_CRC32C, args, nargs, kwnames);
}

static PyObject *ext_xxh3_64(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    static const char *const names[] = {"buf", "seed", NULL};
    static const ext_sig sig = {"xxh3_64", names, 1};
    return ext_sum(module, &sig, EXT_SUM_XXH3_64, args, nargs, kwnames);
}

static PyObject *ext_xxh3_128(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    static const char *const names[] = {"buf", "seed", NULL};
    static const ext_sig sig = {"xxh3_128", names, 1};
    return ext_sum(module, &sig, EXT_SUM_XXH3_128, args, nargs, kwnames);
}

#define EXT_CHECKSUM_METHODS                                                                                         \
    {"crc32c", (PyCFunction)(void (*)(void))ext_crc32c, METH_FASTCALL | METH_KEYWORDS,                               \
     "crc32c($module, /, buf, crc=0)\n--\n\nCRC-32C (Castagnoli) of buf. Pass an earlier result as crc to continue "  \
     "it: crc32c(b, crc32c(a)) == crc32c(a + b)."},                                                                  \
        {"xxh3_64", (PyCFunction)(void (*)(void))ext_xxh3_64, METH_FASTCALL | METH_KEYWORDS,                         \
         "xxh3_64($module, /, buf, seed=0)\n--\n\nXXH3-64 of buf as an int."},                                       \
        {"xxh3_128", (PyCFunction)(void (*)(void))ext_xxh3_128, METH_FASTCALL | METH_KEYWORDS,                       \
         "xxh3_128($module, /, buf, seed=0)\n--\n\nXXH3-128 of buf as 16 bytes, high 64 bits first, each half "      \
         "big-endian."},
