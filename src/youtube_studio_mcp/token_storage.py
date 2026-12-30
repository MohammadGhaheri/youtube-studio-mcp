"""Private local OAuth token serialization; Windows uses current-user DPAPI."""

from __future__ import annotations

import base64
import os

MAGIC = b"YTSTUDIO-DPAPI-1\n"


def _dpapi(data: bytes, decrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    source_buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = Blob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = Blob()
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [
        ctypes.POINTER(Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(Blob),
    ]
    function.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("Windows DPAPI could not access the current-user protected token")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))


def encode_token(payload: str) -> bytes:
    raw = payload.encode("utf-8")
    if os.name == "nt":
        return MAGIC + base64.b64encode(_dpapi(raw, False))
    return raw


def decode_token(raw: bytes) -> str:
    if raw.startswith(MAGIC):
        if os.name != "nt":
            raise ValueError("This token is bound to the Windows user who authorized it")
        raw = _dpapi(base64.b64decode(raw[len(MAGIC) :], validate=True), True)
    elif os.name == "nt":
        # Old plaintext tokens remain readable for compatibility; the next write encrypts them.
        pass
    return raw.decode("utf-8")
