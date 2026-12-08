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

#define EXT_TEST_METHODS                                                                    \
    {"_raise_status", ext_test_raise_status, METH_O, "Testing build only."},                \
    {"_status_names", ext_test_status_names, METH_NOARGS, "Testing build only."},
#define EXT_TESTING_FLAG 1
#else
#define EXT_TEST_METHODS
#define EXT_TESTING_FLAG 0
#endif
