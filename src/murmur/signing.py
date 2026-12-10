"""Capability tokens for email links and the embed. The invitation id is not enough."""

from __future__ import annotations

import base64
import hashlib
import hmac

from murmur.errors import InvalidToken


def sign_invitation(invitation_id: str, secret: str) -> str:
    """Bind the invitation id to the secret so a guessed id cannot open a survey."""
    mac = hmac.new(
        secret.encode("utf-8"), invitation_id.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    raw = f"{invitation_id}.{mac[:32]}".encode()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def read_invitation_id(token: str, secret: str) -> str:
    if not token or len(token) > 512:
        raise InvalidToken()
    padded = token + "=" * (-len(token) % 4)
    try:
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise InvalidToken() from exc
    invitation_id, separator, presented = decoded.partition(".")
    if not separator or not invitation_id or not presented:
        raise InvalidToken()
    expected = hmac.new(
        secret.encode("utf-8"), invitation_id.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:32]
    if not hmac.compare_digest(expected, presented):
        raise InvalidToken()
    return invitation_id
