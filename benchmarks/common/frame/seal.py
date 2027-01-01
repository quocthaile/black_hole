"""Windows CNG interoperability for the one-use renderer key. No renderer launch."""
import ctypes as ct
from hashlib import sha256

from common.session import require


def check(status):
    require(status == 0, f"Windows CNG error {status:#x}")


def create_key():
    """Export a P-256 pair in the native format consumed by BCryptImportKeyPair."""
    api = ct.WinDLL("bcrypt")
    algorithm = ct.c_void_p()
    key = ct.c_void_p()
    check(api.BCryptOpenAlgorithmProvider(ct.byref(algorithm), "ECDSA_P256", None, 0))

    def export(kind):
        size = ct.c_ulong()
        check(api.BCryptExportKey(key, None, kind, None, 0, ct.byref(size), 0))
        blob = ct.create_string_buffer(size.value)
        check(api.BCryptExportKey(key, None, kind, blob, len(blob), ct.byref(size), 0))
        return blob.raw

    try:
        check(api.BCryptGenerateKeyPair(algorithm, ct.byref(key), 256, 0))
        check(api.BCryptFinalizeKeyPair(key, 0))
        return export("ECCPUBLICBLOB").hex(), export("ECCPRIVATEBLOB")
    finally:
        if key:
            api.BCryptDestroyKey(key)
        api.BCryptCloseAlgorithmProvider(algorithm, 0)


def verify(public_hex, index, signature):
    """A recomputed inventory alone must never authorize a modified capture."""
    public = bytes.fromhex(public_hex)
    require(len(public) == 72 and len(signature) == 64, "FRAME_SIGNATURE")
    api = ct.WinDLL("bcrypt")
    algorithm = ct.c_void_p()
    key = ct.c_void_p()
    check(api.BCryptOpenAlgorithmProvider(ct.byref(algorithm), "ECDSA_P256", None, 0))
    try:
        check(api.BCryptImportKeyPair(algorithm, None, "ECCPUBLICBLOB", ct.byref(key),
                                      public, len(public), 0))
        digest = sha256(index).digest()
        status = api.BCryptVerifySignature(key, None, digest, len(digest), signature, len(signature), 0)
        require(status == 0, "FRAME_SIGNATURE")
    finally:
        if key:
            api.BCryptDestroyKey(key)
        api.BCryptCloseAlgorithmProvider(algorithm, 0)
