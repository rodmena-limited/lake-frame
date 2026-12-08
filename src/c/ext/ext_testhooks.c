/* Test hooks, compiled only into testing builds (LKF_TESTING). A release wheel has none,
 * and _build_info()["testing"] says which kind of build is loaded (Q9). */
#ifdef LKF_TESTING

/* _raise_status(code): raise the mapped exception for one status, so the tests can check
 * the type, message and .status of every status. Odd codes get the bare name as the
 * message and even codes a detail suffix, so both message forms are covered. */
static PyObject *ext_test_raise_status(PyObject *module, PyObject *arg) {
    (void)module;
    int code = PyLong_AsInt(arg);
    if (code == -1 && PyErr_Occurred()) {
        return NULL;
    }
    if (code <= LKF_OK || code >= LKF_STATUS_COUNT) {
        PyErr_Format(PyExc_ValueError, "no status %d", code);
        return NULL;
    }
    if (code % 2) {
        return ext_raise((lkf_status)code, NULL);
    }
    return ext_raise((lkf_status)code, "detail for status %d", code);
}

/* _status_names(): every status name, indexed by code. */
static PyObject *ext_test_status_names(PyObject *module, PyObject *noargs) {
    (void)module;
    (void)noargs;
    PyObject *names = PyTuple_New(LKF_STATUS_COUNT);
    if (names == NULL) {
        return NULL;
    }
    for (int i = 0; i < LKF_STATUS_COUNT; i++) {
        PyObject *s = PyUnicode_FromString(lkf_status_name(i));
        if (s == NULL) {
            Py_DECREF(names);
            return NULL;
        }
        PyTuple_SET_ITEM(names, i, s);
    }
    return names;
}

/* _detach_count(): how many calls have released the thread state (gap G4). */
static PyObject *ext_test_detach_count(PyObject *module, PyObject *noargs) {
    (void)noargs;
    ext_state *st = PyModule_GetState(module);
    return PyLong_FromUnsignedLongLong(atomic_load_explicit(&st->detach_count, memory_order_relaxed));
}

/* _fail_next_alloc(): the next XXH3_64 or XXH3_128 construction fails as if malloc had. */
static PyObject *ext_test_fail_next_alloc(PyObject *module, PyObject *noargs) {
    (void)noargs;
    ext_state *st = PyModule_GetState(module);
    atomic_store_explicit(&st->fail_next_alloc, 1, memory_order_relaxed);
    Py_RETURN_NONE;
}

static int ext_test_path_from_name(const char *name) {
    for (int path = 0; path < LKF_CRC_PATH_COUNT; path++) {
        if (strcmp(name, lkf_crc_path_name(path)) == 0) {
            return path;
        }
    }
    PyErr_Format(PyExc_ValueError, "no CRC path %s", name);
    return -1;
}

/* _crc32c_via(path, buf, crc=0): CRC-32C through one named path, or None if the CPU lacks
 * it, so each path can be compared with the model (Q2). */
static PyObject *ext_test_crc32c_via(PyObject *module, PyObject *args) {
    (void)module;
    const char *name;
    Py_buffer view;
    unsigned int crc = 0;
    if (!PyArg_ParseTuple(args, "sy*|I", &name, &view, &crc)) {
        return NULL;
    }
    int path = ext_test_path_from_name(name);
    uint32_t out = 0;
    int ok = path >= 0 && lkf_crc32c_via((lkf_crc_path)path, crc, view.buf, (size_t)view.len, &out);
    PyBuffer_Release(&view);
    if (path < 0) {
        return NULL;
    }
    if (!ok) {
        Py_RETURN_NONE;
    }
    return PyLong_FromUnsignedLong(out);
}

/* _crc32c_ran(buf): (crc, path) from the dispatcher, so tests assert the path it took (Q6). */
static PyObject *ext_test_crc32c_ran(PyObject *module, PyObject *args) {
    (void)module;
    Py_buffer view;
    if (!PyArg_ParseTuple(args, "y*", &view)) {
        return NULL;
    }
    lkf_crc_path ran = LKF_CRC_PATH_COUNT;
    uint32_t out = lkf_crc32c_ex(0, view.buf, (size_t)view.len, &ran);
    PyBuffer_Release(&view);
    return Py_BuildValue("(ks)", (unsigned long)out, lkf_crc_path_name(ran));
}

#define EXT_TEST_METHODS                                                                         \
    {"_raise_status", ext_test_raise_status, METH_O, "Testing build only."},                     \
        {"_status_names", ext_test_status_names, METH_NOARGS, "Testing build only."},            \
        {"_detach_count", ext_test_detach_count, METH_NOARGS, "Testing build only."},            \
        {"_fail_next_alloc", ext_test_fail_next_alloc, METH_NOARGS, "Testing build only."},      \
        {"_crc32c_via", ext_test_crc32c_via, METH_VARARGS, "Testing build only."},               \
        {"_crc32c_ran", ext_test_crc32c_ran, METH_VARARGS, "Testing build only."},
#define EXT_TESTING_FLAG 1
#else
#define EXT_TEST_METHODS
#define EXT_TESTING_FLAG 0
#endif
