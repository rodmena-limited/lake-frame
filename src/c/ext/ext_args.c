/* Argument handling shared by every entry point. Each failure here is the module's own
 * error and carries a status (gap G1). An exception raised by the caller's own __index__
 * or __buffer__ is left as it is. */

/* REQ-SYS-003 and gap G4: release the thread state for more than this many input bytes. */
#define EXT_DETACH_ABOVE 4096

typedef struct {
    const char *fname;
    const char *const *names; /* NULL-terminated parameter names */
    int nrequired;            /* the first nrequired parameters have no default */
} ext_sig;

static int ext_nparams(const ext_sig *sig) {
    int n = 0;
    while (sig->names[n] != NULL) {
        n++;
    }
    return n;
}

static int ext_bind_keyword(const ext_sig *sig, int nparams, PyObject *key, PyObject *value, PyObject **out) {
    for (int j = 0; j < nparams; j++) {
        if (PyUnicode_Check(key) && PyUnicode_EqualToUTF8(key, sig->names[j])) {
            if (out[j] != NULL) {
                (void)ext_raise(LKF_ERR_FRAME_TYPE, "%s() got multiple values for argument '%s'", sig->fname,
                                sig->names[j]);
                return -1;
            }
            out[j] = value;
            return 0;
        }
    }
    (void)ext_raise(LKF_ERR_FRAME_TYPE, "%s() got an unexpected keyword argument '%S'", sig->fname, key);
    return -1;
}

static int ext_check_required(const ext_sig *sig, PyObject **out) {
    for (int j = 0; j < sig->nrequired; j++) {
        if (out[j] == NULL) {
            (void)ext_raise(LKF_ERR_FRAME_TYPE, "%s() missing required argument '%s'", sig->fname, sig->names[j]);
            return -1;
        }
    }
    return 0;
}

static int ext_bind_positional(const ext_sig *sig, int nparams, PyObject *const *args, Py_ssize_t nargs,
                               PyObject **out) {
    for (int j = 0; j < nparams; j++) {
        out[j] = NULL;
    }
    if (nargs > nparams) {
        (void)ext_raise(LKF_ERR_FRAME_TYPE, "%s() takes at most %d arguments (%zd given)", sig->fname, nparams, nargs);
        return -1;
    }
    for (Py_ssize_t i = 0; i < nargs; i++) {
        out[i] = args[i];
    }
    return 0;
}

/* METH_FASTCALL | METH_KEYWORDS arguments onto out[0, nparams); a missing optional is NULL.
 * The references are borrowed. */
static int ext_parse(const ext_sig *sig, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames, PyObject **out) {
    int nparams = ext_nparams(sig);
    if (ext_bind_positional(sig, nparams, args, nargs, out) < 0) {
        return -1;
    }
    Py_ssize_t nkw = kwnames == NULL ? 0 : PyTuple_GET_SIZE(kwnames);
    for (Py_ssize_t k = 0; k < nkw; k++) {
        if (ext_bind_keyword(sig, nparams, PyTuple_GET_ITEM(kwnames, k), args[nargs + k], out) < 0) {
            return -1;
        }
    }
    return ext_check_required(sig, out);
}

/* The same for tp_new's (tuple, dict) calling convention. */
static int ext_parse_tuple(const ext_sig *sig, PyObject *args, PyObject *kwargs, PyObject **out) {
    int nparams = ext_nparams(sig);
    if (ext_bind_positional(sig, nparams, ((PyTupleObject *)args)->ob_item, PyTuple_GET_SIZE(args), out) < 0) {
        return -1;
    }
    if (kwargs != NULL) {
        Py_ssize_t pos = 0;
        PyObject *key;
        PyObject *value;
        while (PyDict_Next(kwargs, &pos, &key, &value)) {
            if (ext_bind_keyword(sig, nparams, key, value, out) < 0) {
                return -1;
            }
        }
    }
    return ext_check_required(sig, out);
}

typedef enum { EXT_INT_IN_U64, EXT_INT_NEGATIVE, EXT_INT_ABOVE_U64 } ext_int_class;

/* An int argument, or any object with __index__, as a uint64 plus its class. Returns -1
 * for a non-integer (ERR_FRAME_TYPE) or an error from __index__. */
static int ext_arg_int(const ext_sig *sig, const char *name, PyObject *obj, uint64_t *value, ext_int_class *cls) {
    if (!PyIndex_Check(obj)) {
        (void)ext_raise(LKF_ERR_FRAME_TYPE, "%s() argument '%s' must be int, not %T", sig->fname, name, obj);
        return -1;
    }
    PyObject *idx = PyNumber_Index(obj);
    if (idx == NULL) {
        return -1;
    }
    int overflow = 0;
    long long v = PyLong_AsLongLongAndOverflow(idx, &overflow);
    int rc = 0;
    if (v == -1 && PyErr_Occurred()) {
        rc = -1;
    } else if (overflow < 0 || (overflow == 0 && v < 0)) {
        *cls = EXT_INT_NEGATIVE;
        *value = 0;
    } else if (overflow == 0) {
        *cls = EXT_INT_IN_U64;
        *value = (uint64_t)v;
    } else {
        unsigned long long u = PyLong_AsUnsignedLongLong(idx);
        if (u == (unsigned long long)-1 && PyErr_Occurred()) {
            if (PyErr_ExceptionMatches(PyExc_OverflowError)) {
                PyErr_Clear();
                *cls = EXT_INT_ABOVE_U64;
                *value = UINT64_MAX;
            } else {
                rc = -1;
            }
        } else {
            *cls = EXT_INT_IN_U64;
            *value = (uint64_t)u;
        }
    }
    Py_DECREF(idx);
    return rc;
}

/* An int argument in [0, max]; anything outside is ERR_FRAME_RANGE (OverflowError). */
static int ext_arg_range(const ext_sig *sig, const char *name, PyObject *obj, uint64_t max, uint64_t *value) {
    ext_int_class cls;
    if (ext_arg_int(sig, name, obj, value, &cls) < 0) {
        return -1;
    }
    if (cls != EXT_INT_IN_U64 || *value > max) {
        (void)ext_raise(LKF_ERR_FRAME_RANGE, "%s() argument '%s' must be in [0, %llu]", sig->fname, name,
                        (unsigned long long)max);
        return -1;
    }
    return 0;
}

/* A read-only, C-contiguous view of obj's bytes (REQ-SYS-002). Typed buffers are read as
 * raw bytes. The caller releases the view with PyBuffer_Release. */
static int ext_arg_buffer(const ext_sig *sig, const char *name, PyObject *obj, Py_buffer *view) {
    if (!PyObject_CheckBuffer(obj)) {
        (void)ext_raise(LKF_ERR_FRAME_TYPE, "%s() argument '%s' must be a buffer, not %T", sig->fname, name, obj);
        return -1;
    }
    if (PyObject_GetBuffer(obj, view, PyBUF_STRIDES) < 0) {
        return -1;
    }
    if (!PyBuffer_IsContiguous(view, 'C')) {
        PyBuffer_Release(view);
        (void)ext_raise(LKF_ERR_FRAME_BUFFER, "%s() argument '%s' must be C-contiguous", sig->fname, name);
        return -1;
    }
    return 0;
}
