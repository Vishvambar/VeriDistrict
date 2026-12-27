"""Ed25519 identities and signed, canonical envelopes (RFC 8032 via cryptography)."""
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, replace

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def canonical(value):
    """The project uses a restricted JSON schema; sorted compact UTF-8 is canonical here."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def identity_of(public_hex):
    return "agent:" + hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()


@dataclass(frozen=True)
class Envelope:
    sender: str
    recipient: str
    action: str
    task: str
    attempt: str
    grant: str
    nonce: str
    timestamp: int
    body: dict
    signature: str = ""

    def message(self):
        return canonical({
            "version": 1, "sender": self.sender, "recipient": self.recipient,
            "action": self.action, "task": self.task, "attempt": self.attempt,
            "grant": self.grant, "nonce": self.nonce, "timestamp": self.timestamp,
            "body_sha256": digest(self.body),
        })


class Identity:
    """Each simulated agent owns its own key; the gateway only retains public keys."""
    def __init__(self):
        self._key = Ed25519PrivateKey.generate()
        self.public_key = self._key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
        self.agent_id = identity_of(self.public_key)

    def sign_bytes(self, data):
        return self._key.sign(data).hex()

    def seal(self, action, body, *, recipient="veridistrict-gateway", task="", attempt="",
             grant="", timestamp=None, nonce=None, claimed_id=None):
        envelope = Envelope(claimed_id or self.agent_id, recipient, action, task, attempt, grant,
                            nonce or secrets.token_hex(16),
                            int(time.time()) if timestamp is None else timestamp, body)
        return replace(envelope, signature=self.sign_bytes(envelope.message()))


def verify(public_hex, data, signature):
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(
            bytes.fromhex(signature), data)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
