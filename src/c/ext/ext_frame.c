/* encode_frame, frame_header, peek_header and decode_frame (REQ-FRM-003 to REQ-FRM-009).
 *
 * decode_frame exports the caller's buffer once, as a memoryview (SPEC 1, "Decode input").
 * The checks read that export, and the payload view it returns is a slice of the same
 * export, so the bytes checked are the bytes returned and the view keeps buf alive. */

/* A non-negative int argument. A value above 2^64 - 1 becomes UINT64_MAX, which the core
 * rejects with the status the spec gives an over-large value (gap G3). */
static int ext_frame_uint(const ext_sig *sig, const char *name, PyObject *obj, uint64_t *value) {
    ext_int_class cls;
    if (ext_arg_int(sig, name, obj, value, &cls) < 0) {
        return -1;
    }
    if (cls == EXT_INT_NEGATIVE) {
        (void)ext_raise(LKF_ERR_FRAME_RANGE, "%s() argument '%s' must not be negative", sig->fname, name);
        return -1;
    }
    return 0;
}

/* The message for a failed lkf_frame_encode_check, following its order of checks. */
static PyObject *ext_encode_error(lkf_status s, const ext_sig *sig, uint64_t payload_type, uint64_t flags,
                                  uint64_t raw_length) {
    const char *why;
    if (s == LKF_ERR_FRAME_TOO_LARGE) {
        why = raw_length > UINT32_MAX ? "raw_length must be at most 4294967295"
                                      : "payload is longer than MAX_PAYLOAD_BYTES (4294967271)";
    } else if (payload_type < 1 || payload_type > 255) {
        why = "payload_type must be in [1, 255]";
    } else if ((flags & ~(uint64_t)LKF_FLAG_COMPRESSED) != 0) {
        why = "flags may set only bit 0 (COMPRESSED)";
    } else {
        why = "raw_length must equal len(payload) when COMPRESSED is clear";
    }
    return ext_raise(s, "%s(): %s", sig->fname, why);
}

/* encode_frame and frame_header: one body, with or without the payload copied after the
 * header. encode_frame copies the payload first and computes its CRC from the copy, so the
 * frame it returns is consistent even if another thread writes to the payload meanwhile. */
static PyObject *ext_encode(PyObject *module, const ext_sig *sig, int with_payload, PyObject *const *args,
                            Py_ssize_t nargs, PyObject *kwnames) {
    PyObject *a[4];
    uint64_t payload_type = 0;
    uint64_t raw_length = 0;
    uint64_t flags = 0;
    Py_buffer view;
    if (ext_parse(sig, args, nargs, kwnames, a) < 0 || ext_frame_uint(sig, "payload_type", a[1], &payload_type) < 0 ||
        ext_frame_uint(sig, "raw_length", a[2], &raw_length) < 0 ||
        (a[3] != NULL && ext_frame_uint(sig, "flags", a[3], &flags) < 0) ||
        ext_arg_buffer(sig, "payload", a[0], &view) < 0) {
        return NULL;
    }
    size_t n = (size_t)view.len;
    lkf_status s = lkf_frame_encode_check(payload_type, flags, raw_length, n);
    if (s != LKF_OK) {
        PyBuffer_Release(&view);
        return ext_encode_error(s, sig, payload_type, flags, raw_length);
    }
    /* n <= MAX_PAYLOAD_BYTES, so 24 + n fits in 32 bits (REQ-SYS-005) */
    Py_ssize_t out_len = (Py_ssize_t)LKF_HEADER_BYTES + (with_payload ? (Py_ssize_t)n : 0);
    PyObject *out = PyBytes_FromStringAndSize(NULL, out_len);
    if (out == NULL) {
        PyBuffer_Release(&view);
        return ext_as_no_memory("%s() output of %zd bytes", sig->fname, out_len);
    }
    uint8_t *dst = (uint8_t *)PyBytes_AS_STRING(out);
    const uint8_t *src = view.buf;
    uint32_t crc;
    if (n > EXT_DETACH_ABOVE) {
        ext_note_detach(PyModule_GetState(module));
        Py_BEGIN_ALLOW_THREADS
        if (with_payload) {
            memcpy(dst + LKF_HEADER_BYTES, src, n);
            src = dst + LKF_HEADER_BYTES;
        }
        crc = lkf_crc32c(0, src, n);
        Py_END_ALLOW_THREADS
    } else {
        if (with_payload && n > 0) {
            memcpy(dst + LKF_HEADER_BYTES, src, n);
            src = dst + LKF_HEADER_BYTES;
        }
        crc = lkf_crc32c(0, src, n);
    }
    PyBuffer_Release(&view);
    lkf_frame_write_header(dst, (uint8_t)payload_type, (uint16_t)flags, (uint32_t)raw_length, (uint32_t)n, crc);
    return out;
}

static PyObject *ext_encode_frame(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    static const char *const names[] = {"payload", "payload_type", "raw_length", "flags", NULL};
    static const ext_sig sig = {"encode_frame", names, 3};
    return ext_encode(module, &sig, 1, args, nargs, kwnames);
}

static PyObject *ext_frame_header(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    static const char *const names[] = {"payload", "payload_type", "raw_length", "flags", NULL};
    static const ext_sig sig = {"frame_header", names, 3};
    return ext_encode(module, &sig, 0, args, nargs, kwnames);
}

/* The message for a failed decode check. Checks 8 and 9 have a parsed header to quote. */
static PyObject *ext_decode_error(lkf_status s, const char *fname, const lkf_frame_header *h, Py_ssize_t len,
                                  int64_t limit) {
    switch (s) {
    case LKF_ERR_FRAME_TRUNCATED_HEADER:
        return ext_raise(s, "%s(): need 24 header bytes, got %zd", fname, len);
    case LKF_ERR_FRAME_PAYLOAD_TOO_LARGE:
        if (limit < 0) {
            return ext_raise(s, "%s(): max_payload_bytes is negative, so no payload is accepted", fname);
        }
        return ext_raise(s, "%s(): payload_length %lu is above max_payload_bytes %lld", fname,
                         (unsigned long)h->payload_length, (long long)limit);
    case LKF_ERR_FRAME_TRUNCATED_PAYLOAD:
        return ext_raise(s, "%s(): need %lu bytes, got %zd", fname,
                         (unsigned long)h->payload_length + LKF_HEADER_BYTES, len);
    default:
        return ext_raise(s, "%s()", fname);
    }
}

/* peek_header(buf) -> (payload_type, flags, raw_length, payload_length): checks 1 to 7. */
static PyObject *ext_peek_header(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    (void)module;
    static const char *const names[] = {"buf", NULL};
    static const ext_sig sig = {"peek_header", names, 1};
    PyObject *a[1];
    Py_buffer view;
    if (ext_parse(&sig, args, nargs, kwnames, a) < 0 || ext_arg_buffer(&sig, "buf", a[0], &view) < 0) {
        return NULL;
    }
    lkf_frame_header h;
    lkf_status s = lkf_frame_peek(view.buf, (size_t)view.len, &h);
    Py_ssize_t len = view.len;
    PyBuffer_Release(&view);
    if (s != LKF_OK) {
        return ext_decode_error(s, sig.fname, &h, len, 0);
    }
    return Py_BuildValue("(iikk)", (int)h.payload_type, (int)h.flags, (unsigned long)h.raw_length,
                         (unsigned long)h.payload_length);
}

/* The payload as a read-only, one-dimensional 'B' memoryview sliced from mv, which shares
 * mv's export: no second export and no copy. */
static PyObject *ext_payload_view(PyObject *mv, Py_ssize_t start, Py_ssize_t stop) {
    const Py_buffer *v = PyMemoryView_GET_BUFFER(mv);
    PyObject *bytes_view;
    if (v->ndim == 1 && v->format != NULL && strcmp(v->format, "B") == 0) {
        bytes_view = Py_NewRef(mv);
    } else {
        bytes_view = PyObject_CallMethod(mv, "cast", "s", "B");
        if (bytes_view == NULL) {
            return NULL;
        }
    }
    PyObject *ro = bytes_view;
    if (!v->readonly) {
        ro = PyObject_CallMethod(bytes_view, "toreadonly", NULL);
        Py_DECREF(bytes_view);
        if (ro == NULL) {
            return NULL;
        }
    }
    PyObject *payload = PySequence_GetSlice(ro, start, stop);
    Py_DECREF(ro);
    return payload;
}

/* max_payload_bytes as the core's limit: values above MAX_PAYLOAD_BYTES act as that
 * ceiling, and a negative value is -1, which fails check 8 for every frame (gap G2). */
static int ext_max_payload(const ext_sig *sig, PyObject *obj, int64_t *limit) {
    uint64_t value;
    ext_int_class cls;
    if (ext_arg_int(sig, "max_payload_bytes", obj, &value, &cls) < 0) {
        return -1;
    }
    if (cls == EXT_INT_NEGATIVE) {
        *limit = -1;
    } else {
        *limit = (int64_t)(value < LKF_MAX_PAYLOAD_BYTES ? value : LKF_MAX_PAYLOAD_BYTES);
    }
    return 0;
}

/* decode_frame(buf, max_payload_bytes) -> Frame: all ten checks (REQ-FRM-005 to 007). */
static PyObject *ext_decode_frame(PyObject *module, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames) {
    static const char *const names[] = {"buf", "max_payload_bytes", NULL};
    static const ext_sig sig = {"decode_frame", names, 2};
    PyObject *a[2];
    int64_t limit;
    if (ext_parse(&sig, args, nargs, kwnames, a) < 0 || ext_max_payload(&sig, a[1], &limit) < 0) {
        return NULL;
    }
    if (!PyObject_CheckBuffer(a[0])) {
        return ext_raise(LKF_ERR_FRAME_TYPE, "decode_frame() argument 'buf' must be a buffer, not %T", a[0]);
    }
    PyObject *mv = PyMemoryView_FromObject(a[0]); /* the one export */
    if (mv == NULL) {
        return NULL;
    }
    const Py_buffer *v = PyMemoryView_GET_BUFFER(mv);
    if (!PyBuffer_IsContiguous(v, 'C')) {
        Py_DECREF(mv);
        return ext_raise(LKF_ERR_FRAME_BUFFER, "decode_frame() argument 'buf' must be C-contiguous");
    }
    const uint8_t *p = v->buf;
    Py_ssize_t len = v->len;
    lkf_frame_header h;
    lkf_status s = lkf_frame_peek(p, (size_t)len, &h);
    if (s == LKF_OK) {
        s = lkf_frame_bounds(&h, (size_t)len, limit);
    }
    if (s == LKF_OK) {
        if (h.payload_length > EXT_DETACH_ABOVE) {
            ext_note_detach(PyModule_GetState(module));
            Py_BEGIN_ALLOW_THREADS
            s = lkf_frame_payload_crc(&h, p);
            Py_END_ALLOW_THREADS
        } else {
            s = lkf_frame_payload_crc(&h, p);
        }
    }
    if (s != LKF_OK) {
        Py_DECREF(mv);
        return ext_decode_error(s, sig.fname, &h, len, limit);
    }
    Py_ssize_t consumed = (Py_ssize_t)LKF_HEADER_BYTES + (Py_ssize_t)h.payload_length;
    PyObject *payload = ext_payload_view(mv, LKF_HEADER_BYTES, consumed);
    Py_DECREF(mv);
    if (payload == NULL) {
        return NULL;
    }
    ext_state *st = PyModule_GetState(module);
    PyObject *frame = PyStructSequence_New(st->frame_type);
    if (frame == NULL) {
        Py_DECREF(payload);
        return NULL;
    }
    PyObject *items[4] = {PyLong_FromLong(h.payload_type), PyLong_FromLong(h.flags),
                          PyLong_FromUnsignedLong(h.raw_length), PyLong_FromSsize_t(consumed)};
    if (items[0] == NULL || items[1] == NULL || items[2] == NULL || items[3] == NULL) {
        for (int i = 0; i < 4; i++) {
            Py_XDECREF(items[i]);
        }
        Py_DECREF(payload);
        Py_DECREF(frame);
        return NULL;
    }
    PyStructSequence_SET_ITEM(frame, 0, items[0]);
    PyStructSequence_SET_ITEM(frame, 1, items[1]);
    PyStructSequence_SET_ITEM(frame, 2, items[2]);
    PyStructSequence_SET_ITEM(frame, 3, payload);
    PyStructSequence_SET_ITEM(frame, 4, items[3]);
    return frame;
}

static PyStructSequence_Field ext_frame_fields[] = {
    {"payload_type", "registry code of the payload, 1 to 255"},
    {"flags", "bit 0 is COMPRESSED"},
    {"raw_length", "decoded payload size in bytes"},
    {"payload", "read-only memoryview of the stored payload; it keeps buf alive"},
    {"consumed", "24 + payload_length: where the next frame starts in buf"},
    {NULL, NULL},
};

static PyStructSequence_Desc ext_frame_desc = {
    "lake_frame.Frame",
    "Frame(payload_type, flags, raw_length, payload, consumed)\n\nThe result of decode_frame(). It is a tuple.",
    ext_frame_fields,
    5,
};

#define EXT_FRAME_METHODS                                                                                           \
    {"encode_frame", (PyCFunction)(void (*)(void))ext_encode_frame, METH_FASTCALL | METH_KEYWORDS,                  \
     "encode_frame($module, /, payload, payload_type, raw_length, flags=0)\n--\n\n"                                \
     "The 24-byte header followed by payload, as one bytes object."},                                              \
        {"frame_header", (PyCFunction)(void (*)(void))ext_frame_header, METH_FASTCALL | METH_KEYWORDS,              \
         "frame_header($module, /, payload, payload_type, raw_length, flags=0)\n--\n\n"                            \
         "Only the 24 header bytes encode_frame() would write, so a large payload need not be copied."},           \
        {"peek_header", (PyCFunction)(void (*)(void))ext_peek_header, METH_FASTCALL | METH_KEYWORDS,                \
         "peek_header($module, /, buf)\n--\n\n"                                                                     \
         "(payload_type, flags, raw_length, payload_length) after decode checks 1 to 7. The payload is not read."}, \
        {"decode_frame", (PyCFunction)(void (*)(void))ext_decode_frame, METH_FASTCALL | METH_KEYWORDS,              \
         "decode_frame($module, /, buf, max_payload_bytes)\n--\n\n"                                                 \
         "Check the frame at the start of buf and return a Frame whose payload is a view into buf."},
