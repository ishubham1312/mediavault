"""
MediaVault Security Utilities.
Handles rate limiting, path validation, and request security.
"""

import logging
import os

from app.config import settings

logger = logging.getLogger("mediavault.security")


def validate_path_traversal(filepath: str, base_dir: str) -> bool:
    """
    Validate that a file path doesn't escape the base directory.

    Returns True if the path is safe.
    """
    try:
        real_path = os.path.realpath(filepath)
        real_base = os.path.realpath(base_dir)
        return real_path.startswith(real_base + os.sep) or real_path == real_base
    except (ValueError, OSError):
        return False


def check_file_size_limit(size_bytes: int) -> bool:
    """Check if file size is within the allowed limit."""
    return size_bytes <= settings.MAX_FILE_SIZE
