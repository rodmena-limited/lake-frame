/* The streaming types XXH3_64 and XXH3_128 (REQ-FRM-002). Each object guards its state
 * with its own PyMutex, held for the whole of each method, including while the thread
 * state is released (REQ-SYS-009). Arguments and buffers are taken before the lock and
 * released after it: a caller's __index__ or __buffer__ may call back into the object. */

typedef struct {
    PyObject_HEAD
    PyMutex mutex;
    int wide; /* 0 for XXH3_64, 1 for XXH3_128 */
    uint64_t seed;
    XXH3_state_t *state; /* from XXH3_createState(), which gives the 64-byte alignment it needs */
} ext_xxh3;

static void ext_xxh3_reset_locked(ext_xxh3 *self) {
    XXH_errorcode rc = self->wide ? XXH3_128bits_reset_withSeed(self->state, self->seed)
                                  : XXH3_64bits_reset_withSeed(self->state, self->seed);
    assert(rc == XXH_OK);
    (void)rc;
}

static void ext_xxh3_update_locked(ext_xxh3 *self, const uint8_t *p, size_t n) {
    XXH_errorcode rc = self->wide ? XXH3_128bits_update(self->state, p, n) : XXH3_64bits_update(self->state, p, n);
    assert(rc == XXH_OK);
    (void)rc;
}

static PyObject *ext_xxh3_new(PyTypeObject *type, PyObject *args, PyObject *kwargs, const ext_sig *sig, int wide) {
    PyObject *a[1];
    uint64_t seed = 0;
    if (ext_parse_tuple(sig, args, kwargs, a) < 0 ||
        (a[0] != NULL && ext_arg_range(sig, "seed", a[0], UINT64_MAX, &seed) < 0)) {
        return NULL;
    }
    ext_xxh3 *self = (ext_xxh3 *)type->tp_alloc(type, 0); /* zeroed: the mutex starts unlocked */
    if (self == NULL) {
        if (!PyErr_ExceptionMatches(PyExc_MemoryError)) {
            return NULL;
        }
        PyErr_Clear();
        return ext_raise(LKF_ERR_FRAME_NO_MEMORY, "%s object", sig->fname);
    }
    self->wide = wide;
    self->seed = seed;
    self->state = ext_test_fail_alloc(PyType_GetModuleState(type)) ? NULL : XXH3_createState();
    if (self->state == NULL) {
        Py_DECREF(self);
        return ext_raise(LKF_ERR_FRAME_NO_MEMORY, "%s state", sig->fname);
    }
    ext_xxh3_reset_locked(self); /* not yet visible to another thread */
    return (PyObject *)self;
}

static PyObject *ext_xxh3_64_new(PyTypeObject *type, PyObject *args, PyObject *kwargs) {
    static const char *const names[] = {"seed", NULL};
    static const ext_sig sig = {"XXH3_64", names, 0};
    return ext_xxh3_new(type, args, kwargs, &sig, 0);
}

static PyObject *ext_xxh3_128_new(PyTypeObject *type, PyObject *args, PyObject *kwargs) {
    static const char *const names[] = {"seed", NULL};
    static const ext_sig sig = {"XXH3_128", names, 0};
    return ext_xxh3_new(type, args, kwargs, &sig, 1);
}

static void ext_xxh3_dealloc(PyObject *op) {
    PyTypeObject *type = Py_TYPE(op);
    XXH3_freeState(((ext_xxh3 *)op)->state);
    type->tp_free(op);
    Py_DECREF(type);
}

static PyObject *ext_xxh3_update(PyObject *op, PyTypeObject *cls, PyObject *const *args, Py_ssize_t nargs,
                                 PyObject *kwnames) {
    static const char *const names[] = {"buf", NULL};
    static const ext_sig sig = {"update", names, 1};
    ext_xxh3 *self = (ext_xxh3 *)op;
    PyObject *a[1];
    Py_buffer view;
    if (ext_parse(&sig, args, nargs, kwnames, a) < 0 || ext_arg_buffer(&sig, "buf", a[0], &view) < 0) {
        return NULL;
    }
    const uint8_t *p = view.buf;
    size_t n = (size_t)view.len;
    PyMutex_Lock(&self->mutex);
    if (view.len > EXT_DETACH_ABOVE) {
        ext_note_detach(PyType_GetModuleState(cls));
        Py_BEGIN_ALLOW_THREADS
        ext_xxh3_update_locked(self, p, n);
        Py_END_ALLOW_THREADS
    } else {
        ext_xxh3_update_locked(self, p, n);
    }
    PyMutex_Unlock(&self->mutex);
    PyBuffer_Release(&view);
    Py_RETURN_NONE;
}

static PyObject *ext_xxh3_intdigest(PyObject *op, PyObject *noargs) {
    (void)noargs;
    ext_xxh3 *self = (ext_xxh3 *)op;
    PyMutex_Lock(&self->mutex);
    uint64_t h = XXH3_64bits_digest(self->state);
    PyMutex_Unlock(&self->mutex);
    return PyLong_FromUnsignedLongLong(h);
}

static PyObject *ext_xxh3_digest(PyObject *op, PyObject *noargs) {
    (void)noargs;
    ext_xxh3 *self = (ext_xxh3 *)op;
    PyMutex_Lock(&self->mutex);
    XXH128_hash_t h = XXH3_128bits_digest(self->state);
    PyMutex_Unlock(&self->mutex);
    XXH128_canonical_t canonical;
    XXH128_canonicalFromHash(&canonical, h);
    return PyBytes_FromStringAndSize((const char *)canonical.digest, 16);
}

static PyObject *ext_xxh3_reset(PyObject *op, PyObject *noargs) {
    (void)noargs;
    ext_xxh3 *self = (ext_xxh3 *)op;
    PyMutex_Lock(&self->mutex);
    ext_xxh3_reset_locked(self);
    PyMutex_Unlock(&self->mutex);
    Py_RETURN_NONE;
}

#define EXT_XXH3_UPDATE                                                                                   \
    {"update", (PyCFunction)(void (*)(void))ext_xxh3_update, METH_METHOD | METH_FASTCALL | METH_KEYWORDS, \
     "update($self, /, buf)\n--\n\nFeed buf into the digest."}
#define EXT_XXH3_RESET {"reset", ext_xxh3_reset, METH_NOARGS, "reset($self, /)\n--\n\nStart again with the same seed."}

static PyMethodDef ext_xxh3_64_methods[] = {
    EXT_XXH3_UPDATE,
    {"intdigest", ext_xxh3_intdigest, METH_NOARGS,
     "intdigest($self, /)\n--\n\nXXH3-64 of everything fed so far, as an int. Feeding can continue."},
    EXT_XXH3_RESET,
    {NULL, NULL, 0, NULL},
};

static PyMethodDef ext_xxh3_128_methods[] = {
    EXT_XXH3_UPDATE,
    {"digest", ext_xxh3_digest, METH_NOARGS,
     "digest($self, /)\n--\n\nXXH3-128 of everything fed so far, as 16 canonical bytes. Feeding can continue."},
    EXT_XXH3_RESET,
    {NULL, NULL, 0, NULL},
};

static PyType_Slot ext_xxh3_64_slots[] = {
    {Py_tp_new, ext_xxh3_64_new},
    {Py_tp_dealloc, ext_xxh3_dealloc},
    {Py_tp_methods, ext_xxh3_64_methods},
    {Py_tp_doc, "XXH3_64(seed=0)\n--\n\nStreaming XXH3-64. Safe to share between threads."},
    {0, NULL},
};

static PyType_Slot ext_xxh3_128_slots[] = {
    {Py_tp_new, ext_xxh3_128_new},
    {Py_tp_dealloc, ext_xxh3_dealloc},
    {Py_tp_methods, ext_xxh3_128_methods},
    {Py_tp_doc, "XXH3_128(seed=0)\n--\n\nStreaming XXH3-128. Safe to share between threads."},
    {0, NULL},
};

static PyType_Spec ext_xxh3_64_spec = {
    .name = "lake_frame.XXH3_64",
    .basicsize = sizeof(ext_xxh3),
    .flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_IMMUTABLETYPE,
    .slots = ext_xxh3_64_slots,
};

static PyType_Spec ext_xxh3_128_spec = {
    .name = "lake_frame.XXH3_128",
    .basicsize = sizeof(ext_xxh3),
    .flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_IMMUTABLETYPE,
    .slots = ext_xxh3_128_slots,
};
