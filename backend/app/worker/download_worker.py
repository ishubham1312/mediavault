"""
MediaVault Download Worker.
Background worker that processes download jobs from the Redis queue.
"""

import logging
import asyncio
import os
from datetime import datetime, timezone
from typing import Dict, Any

from app.config import settings
from app.models.schemas import JobStatus
from app.services.ytdlp_service import ytdlp_service
from app.services.redis_service import redis_service
from app.services.storage_service import storage_service

logger = logging.getLogger("mediavault.worker")


class DownloadWorker:
    """Background worker processing download jobs from Redis queue."""

    def __init__(self):
        self._running = False
        self._current_job: str | None = None

    async def start(self):
        """Start the worker loop."""
        self._running = True
        logger.info("Download worker started")

        while self._running:
            try:
                await self._process_next_job()
            except Exception as e:
                logger.error(f"Worker error: {e}", exc_info=True)
                await asyncio.sleep(2)

    async def stop(self):
        """Stop the worker loop gracefully."""
        self._running = False
        logger.info("Download worker stopping...")

    async def _process_next_job(self):
        """Dequeue and process the next download job."""
        job_id = await redis_service.dequeue_job(timeout=5)
        if job_id is None:
            return  # No jobs in queue

        self._current_job = job_id
        logger.info(f"Processing job: {job_id}")

        try:
            # Get job data
            job_data = await redis_service.get_job_data(job_id)
            if job_data is None:
                logger.warning(f"Job {job_id} data not found, skipping")
                return

            # Update status to downloading
            await redis_service.update_job_status(job_id, {
                "job_id": job_id,
                "status": JobStatus.DOWNLOADING.value,
                "progress": 0,
            })

            # Determine output directory
            download_type = job_data.get("type", "video")
            output_dir = storage_service.get_output_dir(download_type)

            # Create progress callback
            async def async_progress_callback(progress_data: Dict[str, Any]):
                await redis_service.update_job_status(job_id, {
                    "job_id": job_id,
                    **progress_data,
                })

            # We need a sync wrapper since yt-dlp is synchronous
            loop = asyncio.get_event_loop()
            progress_updates = []

            def sync_progress_callback(progress_data: Dict[str, Any]):
                """Sync callback that queues updates for async processing."""
                progress_updates.append({
                    "job_id": job_id,
                    **progress_data,
                })

            # Run download in thread pool (yt-dlp is synchronous)
            filepath = await loop.run_in_executor(
                None,
                lambda: ytdlp_service.download(
                    url=job_data["url"],
                    format_id=job_data["format_id"],
                    download_type=download_type,
                    output_dir=output_dir,
                    job_id=job_id,
                    container=job_data.get("container"),
                    has_audio=job_data.get("has_audio"),
                    progress_callback=sync_progress_callback,
                ),
            )

            # Process any queued progress updates
            for update in progress_updates:
                await redis_service.update_job_status(job_id, update)

            # Get file info
            filesize = os.path.getsize(filepath) if os.path.exists(filepath) else None
            filename = os.path.basename(filepath)

            # Update status to completed
            completed_status = {
                "job_id": job_id,
                "status": JobStatus.COMPLETED.value,
                "progress": 100,
                "filepath": filepath,
                "filename": filename,
                "filesize": filesize,
                "file_url": f"/api/files/{job_id}",
            }
            await redis_service.update_job_status(job_id, completed_status)

            logger.info(f"Job {job_id} completed: {filename}")

        except ValueError as e:
            logger.error(f"Job {job_id} failed: {e}")
            await redis_service.update_job_status(job_id, {
                "job_id": job_id,
                "status": JobStatus.FAILED.value,
                "progress": 0,
                "error": str(e),
            })

        except Exception as e:
            logger.error(f"Job {job_id} unexpected error: {e}", exc_info=True)
            await redis_service.update_job_status(job_id, {
                "job_id": job_id,
                "status": JobStatus.FAILED.value,
                "progress": 0,
                "error": f"Unexpected error: {str(e)}",
            })

        finally:
            self._current_job = None


# Singleton instance
download_worker = DownloadWorker()
