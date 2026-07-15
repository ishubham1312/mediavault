"""
MediaVault URL Validators.
Validates and sanitizes user-provided URLs.
"""

import re
from urllib.parse import urlparse
from typing import Tuple

from app.config import settings


def validate_url(url: str) -> Tuple[bool, str]:
    """
    Validate that a URL is from a supported domain.

    Returns:
        Tuple of (is_valid, error_message)
    """
    if not url or not isinstance(url, str):
        return False, "URL is required"

    url = url.strip()

    if len(url) > 2048:
        return False, "URL is too long (max 2048 characters)"

    # Basic URL format check
    if not re.match(r'^https?://', url):
        return False, "URL must start with http:// or https://"

    try:
        parsed = urlparse(url)
    except Exception:
        return False, "Invalid URL format"

    if not parsed.hostname:
        return False, "Invalid URL: no hostname found"

    hostname = parsed.hostname.lower()

    # Check against supported domains
    is_supported = any(
        hostname == domain or hostname.endswith(f".{domain}")
        for domain in settings.SUPPORTED_DOMAINS
    )

    if not is_supported:
        supported_list = ", ".join(sorted(set(
            d.replace("www.", "").replace("m.", "")
            for d in settings.SUPPORTED_DOMAINS
        )))
        return False, f"Unsupported website. Supported platforms: {supported_list}"

    return True, ""


def sanitize_filename(filename: str) -> str:
    """Sanitize a filename to remove dangerous characters."""
    # Remove path separators
    filename = filename.replace("/", "_").replace("\\", "_")
    # Remove null bytes
    filename = filename.replace("\x00", "")
    # Remove other problematic characters
    filename = re.sub(r'[<>:"|?*]', "_", filename)
    # Remove leading/trailing dots and spaces
    filename = filename.strip(". ")
    # Limit length
    if len(filename) > 255:
        name, ext = filename.rsplit(".", 1) if "." in filename else (filename, "")
        filename = name[:250] + ("." + ext if ext else "")

    return filename or "download"
