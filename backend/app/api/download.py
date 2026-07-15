"""
MediaVault Download API.
Handles download job creation and status queries.
"""

import logging
from fastapi import APIRouter, HTTPException, Request

from app.models.schemas import DownloadRequest, DownloadResponse, ErrorResponse
from app.services.download_service import download_service
from app.services.redis_service import redis_service
from app.utils.validators import validate_url

logger = logging.getLogger("mediavault.api.download")

router = APIRouter()


@router.post(
    "/download",
    response_model=DownloadResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid request"},
        429: {"model": ErrorResponse, "description": "Rate limited"},
        503: {"model": ErrorResponse, "description": "Queue full"},
    },
    summary="Start a download",
    description="Create a download job for the specified video URL and format.",
)
async def start_download(request: DownloadRequest, req: Request):
    """Create a new download job."""

    # Rate limiting
    client_ip = req.client.host if req.client else "unknown"
    allowed = await redis_service.check_rate_limit(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "Rate limit exceeded",
                "detail": "Too many requests. Please wait a minute and try again.",
                "code": "RATE_LIMITED",
            },
        )

    # Validate URL
    is_valid, error_msg = validate_url(request.url)
    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "Invalid URL",
                "detail": error_msg,
                "code": "INVALID_URL",
            },
        )

    # Create download job
    try:
        response = await download_service.create_download_job(request)
        return response
    except ValueError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "Service unavailable",
                "detail": str(e),
                "code": "QUEUE_FULL",
            },
        )
    except Exception as e:
        logger.error(f"Error creating download job: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "Internal server error",
                "detail": "Failed to create download job.",
                "code": "INTERNAL_ERROR",
            },
        )


@router.get(
    "/download/{job_id}/status",
    summary="Get download status",
    description="Get the current status and progress of a download job.",
)
async def get_download_status(job_id: str):
    """Get status of a download job."""
    status = await download_service.get_job_status(job_id)
    if status is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "Job not found",
                "detail": f"No download job found with ID: {job_id}",
                "code": "NOT_FOUND",
            },
        )
    return status
