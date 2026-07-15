"""
MediaVault Storage Service.
Manages file storage, cleanup, and serving.
"""

import logging
import os
import time
import asyncio
from pathlib import Path
from typing import Optional

from app.config import settings

logger = logging.getLogger("mediavault.storage")


class StorageService:
    """Manages local file storage and cleanup operations."""

    def __init__(self):
        self.base_path = settings.STORAGE_PATH
        self.videos_path = os.path.join(self.base_path, "videos")
        self.audio_path = os.path.join(self.base_path, "audio")
        self.temp_path = os.path.join(self.base_path, "temp")

    def initialize(self) -> None:
        """Create storage directories if they don't exist."""
        for path in [self.videos_path, self.audio_path, self.temp_path]:
            os.makedirs(path, exist_ok=True)
            logger.info(f"Storage directory ensured: {path}")

    def get_output_dir(self, download_type: str) -> str:
        """Get the appropriate output directory for a download type."""
        if download_type == "audio":
            return self.audio_path
        return self.videos_path

    def get_file_path(self, job_id: str, download_type: str) -> Optional[str]:
        """Find a downloaded file by job_id."""
        output_dir = self.get_output_dir(download_type)
        if not os.path.exists(output_dir):
            return None

        for filename in os.listdir(output_dir):
            if filename.startswith(job_id):
                return os.path.join(output_dir, filename)
        return None

    def get_file_size(self, filepath: str) -> Optional[int]:
        """Get file size in bytes."""
        try:
            return os.path.getsize(filepath)
        except OSError:
            return None

    def delete_file(self, filepath: str) -> bool:
        """Safely delete a file."""
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
                logger.info(f"Deleted file: {filepath}")
                return True
        except OSError as e:
            logger.error(f"Failed to delete file {filepath}: {e}")
        return False

    def cleanup_old_files(self) -> int:
        """
        Remove files older than RETENTION_HOURS.

        Returns number of files deleted.
        """
        retention_seconds = settings.RETENTION_HOURS * 3600
        current_time = time.time()
        deleted_count = 0

        for directory in [self.videos_path, self.audio_path, self.temp_path]:
            if not os.path.exists(directory):
                continue
            for filename in os.listdir(directory):
                filepath = os.path.join(directory, filename)
                if os.path.isfile(filepath):
                    file_age = current_time - os.path.getmtime(filepath)
                    if file_age > retention_seconds:
                        if self.delete_file(filepath):
                            deleted_count += 1

        if deleted_count > 0:
            logger.info(f"Cleanup: removed {deleted_count} old files")
        return deleted_count

    def get_storage_stats(self) -> dict:
        """Get storage usage statistics."""
        stats = {"total_files": 0, "total_size": 0, "by_type": {}}

        for dtype, directory in [("videos", self.videos_path), ("audio", self.audio_path)]:
            type_stats = {"files": 0, "size": 0}
            if os.path.exists(directory):
                for filename in os.listdir(directory):
                    filepath = os.path.join(directory, filename)
                    if os.path.isfile(filepath):
                        size = os.path.getsize(filepath)
                        type_stats["files"] += 1
                        type_stats["size"] += size

            stats["by_type"][dtype] = type_stats
            stats["total_files"] += type_stats["files"]
            stats["total_size"] += type_stats["size"]

        return stats

    def validate_file_path(self, filepath: str) -> bool:
        """
        Validate that a file path is within the storage directory.
        Prevents path traversal attacks.
        """
        try:
            real_path = os.path.realpath(filepath)
            real_base = os.path.realpath(self.base_path)
            return real_path.startswith(real_base)
        except (ValueError, OSError):
            return False


# Singleton instance
storage_service = StorageService()
