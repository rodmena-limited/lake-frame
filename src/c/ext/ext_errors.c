/* Status to exception mapping (REQ-SYS-006, gap G1). The message starts with the status
 * name and the exception carries the name as .status. Exceptions raised by a caller's own
 * __index__ or __buffer__ are not routed through here and pass through unchanged. */

static PyObject *ext_status_exception_type(lkf_status status) {
    switch (status) {
    case LKF_ERR_FRAME_TOO_LARGE:
    case LKF_ERR_FRAME_RANGE:
        return PyExc_OverflowError;
    case LKF_ERR_FRAME_TYPE:
        return PyExc_TypeError;
    case LKF_ERR_FRAME_BUFFER:
        return PyExc_BufferError;
    case LKF_ERR_FRAME_NO_MEMORY:
        return PyExc_MemoryError;
    default:
        return PyExc_ValueError;
    }
}

/* Sets the exception for `status` and returns NULL. `fmt` (PyUnicode_FromFormat syntax)
 * may be NULL for a message that is the bare status name. If building the exception
 * itself fails, the exception from that failure (normally MemoryError) is left set. */
static PyObject *ext_raise(lkf_status status, const char *fmt, ...) {
    const char *name = lkf_status_name((int)status);
    assert(name != NULL && status != LKF_OK);
    PyObject *msg;
    if (fmt == NULL) {
        msg = PyUnicode_FromString(name);
    } else {
        va_list ap;
        va_start(ap, fmt);
        PyObject *detail = PyUnicode_FromFormatV(fmt, ap);
        va_end(ap);
        msg = detail == NULL ? NULL : PyUnicode_FromFormat("%s: %U", name, detail);
        Py_XDECREF(detail);
    }
    if (msg == NULL) {
        return NULL;
    }
    PyObject *exc = PyObject_CallOneArg(ext_status_exception_type(status), msg);
    Py_DECREF(msg);
    if (exc == NULL) {
        return NULL;
    }
    PyObject *status_name = PyUnicode_InternFromString(name);
    if (status_name == NULL || PyObject_SetAttrString(exc, "status", status_name) < 0) {
        Py_XDECREF(status_name);
        Py_DECREF(exc);
        return NULL;
    }
    Py_DECREF(status_name);
    PyErr_SetRaisedException(exc); /* steals exc */
    return NULL;
}

/* After a failed CPython allocation: turn its MemoryError into ERR_FRAME_NO_MEMORY with a
 * detail, and leave any other exception as it is. Returns NULL. */
static PyObject *ext_as_no_memory(const char *fmt, ...) {
    if (!PyErr_ExceptionMatches(PyExc_MemoryError)) {
        return NULL;
    }
    PyErr_Clear();
    va_list ap;
    va_start(ap, fmt);
    PyObject *detail = PyUnicode_FromFormatV(fmt, ap);
    va_end(ap);
    if (detail == NULL) {
        return NULL;
    }
    (void)ext_raise(LKF_ERR_FRAME_NO_MEMORY, "%U", detail);
    Py_DECREF(detail);
    return NULL;
}
