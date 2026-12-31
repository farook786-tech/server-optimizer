import hashlib
import hmac
import ipaddress
import re
import secrets
import socket
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, Optional
from urllib.parse import urlparse
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response
from backend.app.core.config import settings

bearer_scheme = HTTPBearer(auto_error=False)


def validate_outbound_url(url: str, allow_private_in_dev: bool = True) -> str:
    """
    SSRF protection for outbound HTTP probes and webhook notifications.
    Blocks non-HTTP(S) schemes and private/loopback/link-local/metadata IP ranges in production.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid URL scheme or hostname")

    host = parsed.hostname.lower()
    if allow_private_in_dev and settings.APP_ENV in ("development", "test"):
        return url

    if host in ("localhost", "127.0.0.1", "::1", "metadata.google.internal"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Blocked private/loopback target (SSRF protection)")

    try:
        ip_str = socket.gethostbyname(host)
        ip_obj = ipaddress.ip_address(ip_str)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Blocked private/internal IP range (SSRF protection)")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unable to resolve outbound hostname")

    return url

SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|secret|token|api_key|apikey|authorization|private_key|credential)",
    re.IGNORECASE,
)


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def hash_api_key(raw_key: str) -> str:
    """Compute a deterministic SHA-256 digest for agent/API key lookup."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key(prefix: str = "imk") -> tuple[str, str, str]:
    """Generate a new API key, returning (raw_key, key_prefix, key_hash)."""
    token = secrets.token_urlsafe(32)
    raw_key = f"{prefix}_{token}"
    return raw_key, raw_key[:12], hash_api_key(raw_key)


def create_access_token(
    subject: str,
    organization_id: str,
    role: str,
    email: str,
    expires_minutes: Optional[int] = None,
) -> str:
    """Create a signed HS256 JWT access token."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": subject,
        "org_id": organization_id,
        "role": role,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_sse_ticket(subject: str, organization_id: str, ttl_seconds: int = 60) -> str:
    """Create a short-lived (60s) ticket scoped exclusively for SSE stream authentication."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "org_id": organization_id,
        "purpose": "sse",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_sse_ticket(ticket: str) -> Dict[str, Any]:
    """Validate a short-lived SSE ticket."""
    payload = decode_access_token(ticket)
    if payload.get("purpose") != "sse":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid SSE stream ticket")
    return payload


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")


async def get_optional_auth_context(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[Dict[str, Any]]:
    """
    Return decoded JWT context if Authorization header is provided.
    In production mode, unauthenticated access is rejected with 401.
    """
    if not credentials or not credentials.credentials:
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required in production mode",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return None
    return decode_access_token(credentials.credentials)


async def require_auth_context(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """Require a valid JWT bearer token."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_access_token(credentials.credentials)


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing RBAC roles on authenticated endpoints."""
    async def _role_guard(ctx: Dict[str, Any] = Depends(require_auth_context)) -> Dict[str, Any]:
        if ctx.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}",
            )
        return ctx

    return _role_guard


def redact_sensitive_data(data: Any) -> Any:
    """Recursively redact sensitive keys from dictionaries/lists before logging or auditing."""
    if isinstance(data, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in data.items():
            if SENSITIVE_KEY_PATTERN.search(str(k)):
                sanitized[k] = "***REDACTED***"
            else:
                sanitized[k] = redact_sensitive_data(v)
        return sanitized
    if isinstance(data, list):
        return [redact_sensitive_data(item) for item in data]
    return data


class SecurityHeadersAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Adds enterprise HTTP security headers and per-IP sliding-window rate limiting."""
    def __init__(self, app, max_requests_per_minute: int = 240) -> None:
        super().__init__(app)
        self.max_requests = max_requests_per_minute
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next) -> Response:
        # Skip rate limiting for SSE stream and test client
        client_ip = request.client.host if request.client else "unknown"
        if request.url.path != "/api/metrics/stream" and settings.APP_ENV != "test":
            now = time.time()
            window = self._hits[client_ip]
            while window and now - window[0] > 60.0:
                window.popleft()
            if len(window) >= self.max_requests:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"error": {"code": "RATE_LIMIT_EXCEEDED", "message": "Too many requests"}},
                )
            window.append(now)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response
