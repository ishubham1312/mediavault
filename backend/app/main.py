"""
MediaVault FastAPI Application.
Main entry point for the backend server.
"""

import logging
import asyncio
import shutil
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api import info, download, files
from app.ws import progress
from app.services.redis_service import redis_service
from app.services.storage_service import storage_service
from app.worker.download_worker import download_worker

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("mediavault")


def check_ffmpeg() -> bool:
    """Check if FFmpeg is available on the system."""
    return shutil.which("ffmpeg") is not None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle manager."""
    # --- Startup ---
    logger.info("=" * 60)
    logger.info("  MediaVault Backend Starting...")
    logger.info("=" * 60)

    # Check FFmpeg
    if check_ffmpeg():
        logger.info("✓ FFmpeg found")
    else:
        logger.warning("✗ FFmpeg NOT found — media merging/conversion will fail")

    # Initialize storage
    storage_service.initialize()
    logger.info("✓ Storage directories initialized")

    # Connect Redis
    try:
        await redis_service.connect()
        logger.info("✓ Redis connected")
    except Exception as e:
        logger.error(f"✗ Redis connection failed: {e}")
        logger.error("  Make sure Redis is running and REDIS_URL is correct")

    # Start background worker
    worker_task = asyncio.create_task(download_worker.start())
    logger.info("✓ Download worker started")

    # Start cleanup scheduler
    cleanup_task = asyncio.create_task(cleanup_scheduler())
    logger.info("✓ Cleanup scheduler started")

    logger.info("=" * 60)
    logger.info(f"  MediaVault Backend Ready on {settings.HOST}:{settings.PORT}")
    logger.info("=" * 60)

    yield

    # --- Shutdown ---
    logger.info("MediaVault Backend shutting down...")
    await download_worker.stop()
    worker_task.cancel()
    cleanup_task.cancel()
    await redis_service.disconnect()
    logger.info("MediaVault Backend stopped")


async def cleanup_scheduler():
    """Periodically clean up old files."""
    while True:
        try:
            await asyncio.sleep(3600)  # Run every hour
            deleted = storage_service.cleanup_old_files()
            if deleted > 0:
                logger.info(f"Cleanup: removed {deleted} expired files")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"Cleanup error: {e}")


# Create FastAPI app
app = FastAPI(
    title="MediaVault API",
    description="Production-grade video/audio downloader API powered by yt-dlp and FFmpeg",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Include routers
app.include_router(info.router, prefix="/api", tags=["Info"])
app.include_router(download.router, prefix="/api", tags=["Download"])
app.include_router(files.router, prefix="/api", tags=["Files"])
app.include_router(progress.router, tags=["WebSocket"])


@app.get("/", tags=["Health"])
async def root():
    """Health check endpoint."""
    return {
        "service": "MediaVault API",
        "version": "1.0.0",
        "status": "running",
        "ffmpeg": check_ffmpeg(),
    }


@app.get("/api/health", tags=["Health"])
async def health_check():
    """Detailed health check."""
    redis_ok = False
    try:
        await redis_service.redis.ping()
        redis_ok = True
    except Exception:
        pass

    queue_size = 0
    try:
        queue_size = await redis_service.get_queue_size()
    except Exception:
        pass

    return {
        "status": "healthy" if redis_ok else "degraded",
        "redis": redis_ok,
        "ffmpeg": check_ffmpeg(),
        "queue_size": queue_size,
        "storage": storage_service.get_storage_stats(),
    }
