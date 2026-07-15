"""
MediaVault Configuration Module.
Centralizes all environment variables and application settings.
"""

from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    SECRET_KEY: str = "mediavault-secret-key-change-in-production"
    DEBUG: bool = False

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Storage
    STORAGE_PATH: str = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "storage")
    MAX_FILE_SIZE: int = 2 * 1024 * 1024 * 1024  # 2GB
    RETENTION_HOURS: int = 24

    # Rate Limiting
    RATE_LIMIT: int = 10  # requests per minute per IP

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://frontend:3000",
    ]

    # Download
    MAX_CONCURRENT_DOWNLOADS: int = 3
    DOWNLOAD_TIMEOUT: int = 3600  # 1 hour
    MAX_QUEUE_SIZE: int = 50

    # Supported domains
    SUPPORTED_DOMAINS: List[str] = [
        "youtube.com",
        "youtu.be",
        "www.youtube.com",
        "m.youtube.com",
        "instagram.com",
        "www.instagram.com",
        "facebook.com",
        "www.facebook.com",
        "m.facebook.com",
        "tiktok.com",
        "www.tiktok.com",
        "twitter.com",
        "www.twitter.com",
        "x.com",
        "www.x.com",
        "vimeo.com",
        "www.vimeo.com",
    ]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
