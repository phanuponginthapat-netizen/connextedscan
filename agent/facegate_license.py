"""Offline FaceGate license verification (Ed25519, key format FG1.<payload>.<sig>)."""
from __future__ import annotations

import base64
import datetime as _dt
import json

# Public half of the signing key held by the FaceGate web admin.
PUBLIC_KEY_B64 = "C+kmFMUmPsYMPVbzHXemhS9QlUr37gKaKKEAHD0zjHQ="


def _b64url(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def verify(key: str, school_name: str | None = None) -> dict:
    """Returns {valid, expired, school, edition, expires, error}."""
    out = {"valid": False, "expired": False, "school": None, "edition": None, "expires": None, "error": None}
    try:
        prefix, payload, sig = (key or "").strip().split(".")
        if prefix != "FG1":
            raise ValueError("format")
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY_B64)).verify(_b64url(sig), payload.encode())
        data = json.loads(_b64url(payload))
    except Exception:  # noqa: BLE001
        out["error"] = "รหัสใบอนุญาตไม่ถูกต้อง"
        return out
    out.update(school=data.get("s"), edition=data.get("e"), expires=data.get("x"))
    if school_name is not None and (data.get("s") or "").strip() != school_name.strip():
        out["error"] = "ชื่อโรงเรียนไม่ตรงกับรหัสใบอนุญาต"
        return out
    out["valid"] = True
    try:
        out["expired"] = _dt.date.fromisoformat(data["x"]) < _dt.date.today()
    except Exception:  # noqa: BLE001
        out["expired"] = True
    return out
