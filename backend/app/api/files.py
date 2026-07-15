"""
MediaVault Files API.
Serves downloaded files to clients.
"""

import logging
import os
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.redis_service import redis_service
from app.services.storage_service import storage_service
from app.utils.security import validate_path_traversal

logger = logging.getLogger("mediavault.api.files")

router = APIRouter()


@router.get(
    "/files/{job_id}",
    summary="Download completed file",
    description="Download the file associated with a completed job.",
)
async def download_file(job_id: str):
    """Serve the downloaded file for a given job."""

    # Get job status
    status = await redis_service.get_job_status(job_id)
    if status is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "Job not found", "code": "NOT_FOUND"},
        )

    if status.get("status") != "completed":
        raise HTTPException(
            status_code=400,
            detail={
                "error": "Download not ready",
                "detail": f"Job status: {status.get('status')}",
                "code": "NOT_READY",
            },
        )

    filepath = status.get("filepath")
    if not filepath or not os.path.exists(filepath):
        raise HTTPException(
            status_code=404,
            detail={"error": "File not found", "code": "FILE_NOT_FOUND"},
        )

    # Validate path traversal
    if not validate_path_traversal(filepath, storage_service.base_path):
        raise HTTPException(
            status_code=403,
            detail={"error": "Access denied", "code": "FORBIDDEN"},
        )

    filename = os.path.basename(filepath)
    # Remove job_id prefix from filename for cleaner download name
    if filename.startswith(job_id):
        filename = filename[len(job_id) + 1:]  # +1 for the underscore

    return FileResponse(
        path=filepath,
        filename=filename,
        media_type="application/octet-stream",
    )
