"""
MediaVault Pydantic Schemas.
Defines all request/response models for the API.
"""

from pydantic import BaseModel, Field, HttpUrl
from typing import Optional, List
from enum import Enum
from datetime import datetime


# --- Enums ---

class DownloadType(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"


class JobStatus(str, Enum):
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


# --- Request Models ---

class InfoRequest(BaseModel):
    """Request body for metadata extraction."""
    url: str = Field(..., min_length=10, max_length=2048, description="Video URL to extract info from")


class DownloadRequest(BaseModel):
    """Request body for starting a download."""
    url: str = Field(..., min_length=10, max_length=2048, description="Video URL to download")
    format_id: str = Field(..., min_length=1, max_length=50, description="Format ID to download")
    type: DownloadType = Field(default=DownloadType.VIDEO, description="Download type: video or audio")
    container: Optional[str] = Field(default=None, description="Output container: mp4, webm, or mp3")
    has_audio: Optional[bool] = Field(default=None, description="Whether the chosen format already contains audio")


# --- Response Models ---

class FormatInfo(BaseModel):
    """Simplified format information."""
    format_id: str
    quality: str
    ext: str
    filesize: Optional[int] = None
    filesize_approx: Optional[int] = None
    has_video: bool = True
    has_audio: bool = True
    vcodec: Optional[str] = None
    acodec: Optional[str] = None
    fps: Optional[float] = None
    tbr: Optional[float] = None  # total bitrate


class VideoInfo(BaseModel):
    """Video metadata response."""
    title: str
    thumbnail: Optional[str] = None
    uploader: Optional[str] = None
    duration: Optional[int] = None
    duration_string: Optional[str] = None
    view_count: Optional[int] = None
    like_count: Optional[int] = None
    description: Optional[str] = None
    upload_date: Optional[str] = None
    webpage_url: str
    extractor: Optional[str] = None
    formats: List[FormatInfo] = []


class DownloadResponse(BaseModel):
    """Response after initiating a download."""
    job_id: str
    status: JobStatus = JobStatus.QUEUED
    message: str = "Download job created successfully"


class ProgressUpdate(BaseModel):
    """WebSocket progress update message."""
    job_id: str
    status: JobStatus
    progress: float = 0.0
    speed: Optional[str] = None
    eta: Optional[str] = None
    filename: Optional[str] = None
    file_url: Optional[str] = None
    error: Optional[str] = None
    total_bytes: Optional[int] = None
    downloaded_bytes: Optional[int] = None


class ErrorResponse(BaseModel):
    """Standard error response."""
    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
