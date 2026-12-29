"""Transit IP inventory and multi-provider control plane.

Provider credentials are encrypted at rest. Provider sync is deliberately adapter-gated:
no undocumented provider endpoints are guessed or called.
"""
import base64, hashlib, ipaddress, os, secrets, time
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from app.server import db, auth, audit

router = APIRouter()
PROVIDER_TYPES = {"manual", "serververse", "generic_rest"}

def _fernet():
    secret = os.getenv("ZENXCLOUD_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(503, "Set ZENXCLOUD_SECRET to at least 32 characters before storing provider credentials")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)

def _seal(value):
    return _fernet().encrypt(value.encode()).decode() if value else None

def _open(value):
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as e:
        raise HTTPException(500, "Provider credential decryption failed; verify ZENXCLOUD_SECRET") from e

