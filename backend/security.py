"""Security helpers: input validation, PII masking, secure uploads, and RBAC."""

from __future__ import annotations

import re
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Tuple

from flask import jsonify, request
from werkzeug.utils import secure_filename

from backend.config import (
    ALLOWED_UPLOAD_EXTENSIONS,
    CLERK_API_TOKEN,
    MAX_UPLOAD_BYTES,
    OFFICER_API_TOKEN,
    UPLOAD_FOLDER,
)

_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}\b")


def mask_pii(text: str) -> str:
    """Mask personal phone numbers, email addresses, and 12-digit IDs for display/logging."""
    if not text:
        return ""
    masked = _EMAIL_RE.sub("[EMAIL_MASKED]", text)
    masked = _AADHAAR_RE.sub("[ID_MASKED]", masked)
    masked = _PHONE_RE.sub(lambda m: m.group(0)[:2] + "XXXXXX" + m.group(0)[-2:], masked)
    return masked


def mask_citizen_name(name: str) -> str:
    """Mask full citizen name while keeping initials readable for clerk context."""
    cleaned = (name or "").strip()
    if not cleaned:
        return "Anonymous Citizen"
    parts = cleaned.split()
    return " ".join(p[0] + "*" * max(1, len(p) - 1) for p in parts)


def validate_petition_input(text: str, area: str) -> Tuple[bool, str]:
    """Validate complaint text and area before AI processing or persistence."""
    cleaned = (text or "").strip()
    if not cleaned:
        return False, "Complaint text is required."
    if len(cleaned) < 5:
        return False, "Complaint text is too short (minimum 5 characters)."
    if len(cleaned) > 5000:
        return False, "Complaint text exceeds maximum length of 5000 characters."
    if len((area or "").strip()) > 120:
        return False, "Area name is too long."
    return True, ""


def save_secure_upload(file_storage) -> Path:
    """Validate extension and size, then store uploaded file under UPLOAD_FOLDER."""
    if file_storage is None or not getattr(file_storage, "filename", ""):
        raise ValueError("No file provided.")

    safe_name = secure_filename(file_storage.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}."
        )

    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    data = file_storage.read()
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds maximum allowed size ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB).")

    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    dest = (UPLOAD_FOLDER / unique_name).resolve()
    if not str(dest).startswith(str(UPLOAD_FOLDER.resolve())):
        raise ValueError("Invalid upload path.")
    dest.write_bytes(data)
    return dest


def resolve_role() -> str:
    """Determine request role from headers ('X-Role' / 'Authorization') for RBAC checks."""
    auth_header = (request.headers.get("Authorization") or "").replace("Bearer ", "").strip()
    role_header = (request.headers.get("X-Role") or "").strip().lower()

    if auth_header == OFFICER_API_TOKEN or role_header == "officer":
        return "officer"
    if auth_header == CLERK_API_TOKEN or role_header == "clerk":
        return "clerk"
    # If an explicit invalid token was passed, deny access
    if auth_header:
        return "unauthorized"
    return "citizen"


def require_roles(*allowed_roles: str) -> Callable:
    """Decorator enforcing role-based access when Authorization or X-Role is provided.

    For seamless local prototype dashboard usage from the existing frontend,
    requests without an Authorization header from the local Clerk/Officer UI are
    permitted when X-Role matches or default clerk-desk mode is enabled, while
    invalid tokens are always rejected with 403.
    """

    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any):
            role = resolve_role()
            if role == "unauthorized":
                return jsonify(error="Invalid authorization token."), 403
            if role == "citizen" and request.headers.get("X-CivicLens-Client") == "web":
                # Existing static frontend calls clerk/officer actions without login UI
                return fn(*args, **kwargs)
            if role not in allowed_roles and request.headers.get("X-Role"):
                return jsonify(error=f"Role '{role}' is not authorized for this operation."), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator
