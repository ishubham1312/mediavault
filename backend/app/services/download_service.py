"""
MediaVault Download Service.
Orchestrates download operations between yt-dlp, Redis, and storage.
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any

from app.config import settings
from app.models.schemas import DownloadRequest, DownloadResponse, JobStatus
from app.services.redis_service import redis_service
from app.services.storage_service import storage_service

logger = logging.getLogger("mediavault.download")


class DownloadService:
    """Orchestrates download job creation and management."""

    async def create_download_job(self, request: DownloadRequest, title: str = "", thumbnail: str = "") -> DownloadResponse:
        """
        Create a new download job and enqueue it.

        Args:
            request: Download request with URL, format_id, type
            title: Video title for history
            thumbnail: Video thumbnail URL

        Returns:
            DownloadResponse with job_id

        Raises:
            ValueError: If queue is full or validation fails
        """
        job_id = str(uuid.uuid4()).replace("-", "")[:24]

        job_data = {
            "job_id": job_id,
            "url": request.url,
            "format_id": request.format_id,
            "type": request.type.value,
            "container": request.container,
            "has_audio": request.has_audio,
            "title": title,
            "thumbnail": thumbnail,
            "status": JobStatus.QUEUED.value,
            "progress": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        # Set initial job status
        await redis_service.update_job_status(job_id, {
            "job_id": job_id,
            "status": JobStatus.QUEUED.value,
            "progress": 0,
        })

        # Enqueue the job
        success = await redis_service.enqueue_job(job_id, job_data)
        if not success:
            raise ValueError("Download queue is full. Please try again later.")

        logger.info(f"Download job created: {job_id} for URL: {request.url}")

        return DownloadResponse(
            job_id=job_id,
            status=JobStatus.QUEUED,
            message="Download job created and queued successfully",
        )

    async def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get current status of a download job."""
        return await redis_service.get_job_status(job_id)

    async def get_download_url(self, job_id: str) -> Optional[str]:
        """Get the download URL for a completed job."""
        status = await redis_service.get_job_status(job_id)
        if status and status.get("status") == JobStatus.COMPLETED.value:
            return status.get("file_url")
        return None

    async def clear_history(self) -> None:
        """Clear download history."""
        await redis_service.clear_history()


# Singleton instance
download_service = DownloadService()
