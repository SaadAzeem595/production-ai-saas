"""Clerk session verification for the same-origin application."""

import json
import os
import re
import time
from dataclasses import dataclass
from threading import Lock
from urllib.parse import urlsplit

import jwt
import requests
from fastapi import HTTPException, Request


def is_origin(value, *, https_only=False):
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        return False
    local_http = url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    if url.scheme != "https" and (https_only or not local_http):
        return False
    if not url.hostname:
        return False
    host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
    authority = f"{host}:{port}" if port is not None else host
    return value == f"{url.scheme}://{authority}"


@dataclass(frozen=True)
class Principal:
    issuer: str
    subject: str
    session: str
    expires_at: int


class ClerkVerifier:
    def __init__(self, issuer, origins, audience=None):
        self.issuer = issuer
        self.origins = frozenset(origins)
        self.audience = audience
        self.configured = (
            is_origin(issuer, https_only=True)
            and bool(self.origins)
            and all(is_origin(origin) for origin in self.origins)
        )
        self._keys = {}
        self._expires = 0
        self._last_attempt = float("-inf")
        self._refresh_failed = False
        self._lock = Lock()

    @classmethod
    def from_environment(cls):
        origins = os.getenv("CLERK_AUTHORIZED_ORIGINS", "").split(",")
        return cls(
            os.getenv("CLERK_ISSUER", "").strip(),
            [origin.strip() for origin in origins if origin.strip()],
            os.getenv("CLERK_AUDIENCE", "").strip() or None,
        )

    def _download_keys(self):
        url = f"{self.issuer}/.well-known/jwks.json"
        deadline = time.monotonic() + 5
        with requests.get(url, timeout=(2, 3), allow_redirects=False, stream=True) as response:
            if response.status_code != 200:
                raise ValueError("Key endpoint unavailable")
            body = bytearray()
            for chunk in response.iter_content(4096):
                body.extend(chunk)
                if len(body) > 65536 or time.monotonic() > deadline:
                    raise ValueError("Key refresh exceeds limits")
            document = json.loads(body)
            if not isinstance(document, dict) or not isinstance(document.get("keys"), list):
                raise ValueError("Invalid key set")
            keys = jwt.PyJWKSet.from_dict(document).keys
        return {
            key.key_id: key.key
            for key in keys
            if key.key_id and key.key_type == "RSA"
            and key.algorithm_name == "RS256" and key.public_key_use in (None, "sig")
        }

    def _key(self, kid):
        now = time.monotonic()
        with self._lock:
            if now < self._expires and kid in self._keys:
                return self._keys[kid]
            if now - self._last_attempt >= 10:
                self._last_attempt = now
                try:
                    keys = self._download_keys()
                    if not keys:
                        raise ValueError("No suitable signing keys")
                except (requests.RequestException, jwt.PyJWTError, ValueError, TypeError, AttributeError):
                    self._refresh_failed = True
                else:
                    self._keys = keys
                    self._expires = time.monotonic() + 300
                    self._refresh_failed = False
            if time.monotonic() < self._expires and kid in self._keys:
                return self._keys[kid]
            if self._refresh_failed or time.monotonic() >= self._expires:
                raise HTTPException(503, "Sign-in verification is temporarily unavailable.")
            raise jwt.InvalidTokenError("Unknown signing key")

    def verify(self, token):
        if not token or len(token) > 8192:
            raise HTTPException(401, "Sign in to continue.")
        if not self.configured:
            raise HTTPException(503, "Sign-in verification is temporarily unavailable.")
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str) or not 1 <= len(kid) <= 128:
                raise jwt.InvalidTokenError("Invalid token header")
            claims = jwt.decode(
                token,
                self._key(kid),
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                leeway=5,
                options={
                    "require": ["iss", "sub", "sid", "exp", "nbf", "iat", "azp"]
                    + (["aud"] if self.audience else []),
                    "verify_aud": self.audience is not None,
                },
            )
            if (
                not isinstance(claims["azp"], str)
                or claims["azp"] not in self.origins
                or claims.get("sts", "active") != "active"
                or not all(type(claims[name]) is int for name in ("exp", "nbf", "iat"))
                or not all(
                    isinstance(claims[name], str)
                    and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", claims[name])
                    for name in ("sub", "sid")
                )
            ):
                raise jwt.InvalidTokenError("Invalid session claims")
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
            raise HTTPException(401, "Your session is invalid or expired. Sign in again.") from None
        return Principal(claims["iss"], claims["sub"], claims["sid"], claims["exp"])

    def check_origin(self, request):
        origin = request.headers.get("origin")
        mutation = request.method not in {"GET", "HEAD", "OPTIONS"}
        if (
            (origin is not None and origin not in self.origins)
            or (mutation and origin is None)
            or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
        ):
            raise HTTPException(403, "This request must come from the application.")


def authenticated_user(request: Request) -> Principal:
    verifier = request.app.state.clerk
    principal = verifier.verify(request.cookies.get("__session"))
    verifier.check_origin(request)
    return principal
