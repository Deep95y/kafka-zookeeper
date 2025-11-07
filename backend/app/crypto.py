import base64
import os
from typing import Generator, Tuple

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, hmac


# Persistent key file path
KEY_FILE = os.path.join(os.getenv("DATA_DIR", "/data"), ".encryption_key")


def get_or_generate_key() -> bytes:
    # First, try environment variable
    key_b64 = os.getenv("ENCRYPTION_KEY_BASE64")
    if key_b64:
        return base64.b64decode(key_b64)
    
    # Second, try to load from persistent file
    if os.path.exists(KEY_FILE):
        try:
            with open(KEY_FILE, "rb") as f:
                return f.read()
        except Exception:
            pass
    
    # Generate new key and save it
    key = os.urandom(32)
    try:
        os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
        with open(KEY_FILE, "wb") as f:
            f.write(key)
    except Exception:
        # If we can't save, still return the key for this session
        pass
    
    return key


def encrypt_stream_ctr_hmac(key: bytes, iv: bytes, infile, chunk_size: int = 64 * 1024) -> Tuple[Generator[bytes, None, None], bytes]:
    cipher = Cipher(algorithms.AES(key), modes.CTR(iv), backend=default_backend())
    encryptor = cipher.encryptor()
    h = hmac.HMAC(key, hashes.SHA256())

    def generator():
        while True:
            chunk = infile.read(chunk_size)
            if not chunk:
                break
            encrypted = encryptor.update(chunk)
            h.update(encrypted)
            yield encrypted
        finalize = encryptor.finalize()
        if finalize:
            h.update(finalize)
            yield finalize

    return generator(), h.finalize()


def decrypt_stream_ctr_verify(key: bytes, iv: bytes, expected_hmac: bytes, in_chunks: Generator[bytes, None, None]) -> Generator[bytes, None, None]:
    cipher = Cipher(algorithms.AES(key), modes.CTR(iv), backend=default_backend())
    decryptor = cipher.decryptor()
    h = hmac.HMAC(key, hashes.SHA256())

    for chunk in in_chunks:
        h.update(chunk)
        yield decryptor.update(chunk)

    tail = decryptor.finalize()
    if tail:
        # In CTR mode finalize yields nothing, but keep for completeness
        pass

    # Verify integrity at end
    try:
        h.verify(expected_hmac)
    except Exception as exc:
        # Surface integrity failure
        raise exc


