"""Cryptographic utilities: password hashing, signed tokens, and X25519 + AES-256-GCM E2EE."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from intrasocial import config

PBKDF2_ITERATIONS = 200_000


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii")


def _b64_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data.encode("ascii"))


# ---------------------------------------------------------------------------
# Password hashing (PBKDF2-HMAC-SHA256)
# ---------------------------------------------------------------------------

def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    """Hash a password with a per-user random salt using PBKDF2-HMAC-SHA256."""
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt_bytes = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERATIONS,
    )
    return _b64_encode(digest), _b64_encode(salt_bytes)


def verify_password(password: str, expected_hash_b64: str, salt_b64: str) -> bool:
    """Verify a password against a stored PBKDF2 hash and salt in constant time."""
    salt_bytes = _b64_decode(salt_b64)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(_b64_encode(digest), expected_hash_b64)


# ---------------------------------------------------------------------------
# Signed Bearer Tokens (HMAC-SHA256)
# ---------------------------------------------------------------------------

def create_access_token(
    user_id: int,
    username: str,
    role: str,
    ttl_seconds: int | None = None,
) -> str:
    """Create a signed, expiring bearer token for REST API authentication."""
    now = int(time.time())
    ttl = ttl_seconds if ttl_seconds is not None else config.TOKEN_TTL_SECONDS
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "iat": now,
        "exp": now + ttl,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64_encode(payload_bytes)
    sig = hmac.new(
        config.TOKEN_SECRET.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64_encode(sig)}"


def verify_access_token(token: str) -> dict[str, Any]:
    """Validate token signature and expiration; return claims dict or raise ValueError."""
    if not token or "." not in token:
        raise ValueError("Malformed authentication token.")
    payload_b64, sig_b64 = token.split(".", 1)
    expected_sig = hmac.new(
        config.TOKEN_SECRET.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(_b64_encode(expected_sig), sig_b64):
        raise ValueError("Invalid token signature.")
    try:
        claims = json.loads(_b64_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Corrupted token payload.") from exc
    if int(claims.get("exp", 0)) < int(time.time()):
        raise ValueError("Authentication token has expired.")
    return claims


# ---------------------------------------------------------------------------
# End-to-End Encryption (X25519 ECDH + HKDF-SHA256 + AES-256-GCM)
# ---------------------------------------------------------------------------

def _derive_key_wrapping_key(password: str, salt_bytes: bytes) -> bytes:
    """Derive a 32-byte AES key from the user's password to protect their private key."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        PBKDF2_ITERATIONS,
        dklen=32,
    )


def generate_user_keypair(password: str) -> dict[str, str]:
    """Generate an X25519 key pair and encrypt the private key with the user's password."""
    private_key = x25519.X25519PrivateKey.generate()
    public_key = private_key.public_key()

    priv_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )

    key_salt = os.urandom(16)
    key_nonce = os.urandom(12)
    wrapping_key = _derive_key_wrapping_key(password, key_salt)
    encrypted_priv = AESGCM(wrapping_key).encrypt(key_nonce, priv_bytes, None)

    return {
        "public_key": _b64_encode(pub_bytes),
        "encrypted_private_key": _b64_encode(encrypted_priv),
        "key_salt": _b64_encode(key_salt),
        "key_nonce": _b64_encode(key_nonce),
    }


def unlock_private_key(
    password: str,
    encrypted_private_key_b64: str,
    key_salt_b64: str,
    key_nonce_b64: str,
) -> str:
    """Decrypt the user's X25519 private key in-memory using their login password."""
    wrapping_key = _derive_key_wrapping_key(password, _b64_decode(key_salt_b64))
    priv_bytes = AESGCM(wrapping_key).decrypt(
        _b64_decode(key_nonce_b64),
        _b64_decode(encrypted_private_key_b64),
        None,
    )
    return _b64_encode(priv_bytes)


def _derive_shared_aes_key(my_private_key_b64: str, peer_public_key_b64: str) -> bytes:
    """Perform X25519 ECDH + HKDF-SHA256 to derive a 256-bit shared conversation key."""
    priv = x25519.X25519PrivateKey.from_private_bytes(_b64_decode(my_private_key_b64))
    peer_pub = x25519.X25519PublicKey.from_public_bytes(_b64_decode(peer_public_key_b64))
    shared_secret = priv.exchange(peer_pub)
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"intrasocial-e2ee-v1",
    ).derive(shared_secret)


def encrypt_direct_message(
    sender_private_key_b64: str,
    recipient_public_key_b64: str,
    plaintext: str,
) -> tuple[str, str]:
    """Encrypt a direct message with AES-256-GCM using the ECDH shared key."""
    if not plaintext:
        raise ValueError("Message content cannot be empty.")
    aes_key = _derive_shared_aes_key(sender_private_key_b64, recipient_public_key_b64)
    nonce = os.urandom(12)
    ciphertext = AESGCM(aes_key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return _b64_encode(ciphertext), _b64_encode(nonce)


def decrypt_direct_message(
    my_private_key_b64: str,
    peer_public_key_b64: str,
    ciphertext_b64: str,
    nonce_b64: str,
) -> str:
    """Decrypt a direct message with AES-256-GCM using the ECDH shared key."""
    aes_key = _derive_shared_aes_key(my_private_key_b64, peer_public_key_b64)
    plaintext_bytes = AESGCM(aes_key).decrypt(
        _b64_decode(nonce_b64),
        _b64_decode(ciphertext_b64),
        None,
    )
    return plaintext_bytes.decode("utf-8")
