"""
MediaVault Info API.
Handles video metadata extraction.
"""

import logging
from fastapi import APIRouter, HTTPException, Request

from app.models.schemas import InfoRequest, VideoInfo, ErrorResponse
from app.services.ytdlp_service import ytdlp_service
from app.services.redis_service import redis_service
from app.utils.validators import validate_url

logger = logging.getLogger("mediavault.api.info")

router = APIRouter()


@router.post(
    "/info",
    response_model=VideoInfo,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid URL"},
        429: {"model": ErrorResponse, "description": "Rate limited"},
        500: {"model": ErrorResponse, "description": "Extraction failed"},
    },
    summary="Extract video metadata",
    description="Extract metadata from a video URL including title, thumbnail, uploader, duration, and available formats.",
)
async def get_video_info(request: InfoRequest, req: Request):
    """Extract video metadata without downloading."""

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

    # Extract info
    try:
        info = ytdlp_service.extract_info(request.url)
        return info
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "Extraction failed",
                "detail": str(e),
                "code": "EXTRACTION_FAILED",
            },
        )
    except Exception as e:
        logger.error(f"Unexpected error in info endpoint: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "Internal server error",
                "detail": "An unexpected error occurred while extracting video info.",
                "code": "INTERNAL_ERROR",
            },
        )
