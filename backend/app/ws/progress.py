"""
MediaVault WebSocket Progress Handler.
Streams real-time download progress updates to connected clients.
"""

import json
import logging
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.redis_service import redis_service

logger = logging.getLogger("mediavault.ws.progress")

router = APIRouter()


@router.websocket("/ws/progress/{job_id}")
async def websocket_progress(websocket: WebSocket, job_id: str):
    """
    WebSocket endpoint for streaming download progress.

    Clients connect with a job_id and receive real-time progress updates
    from the Redis pub/sub channel.
    """
    await websocket.accept()
    logger.info(f"WebSocket connected for job: {job_id}")

    pubsub = None
    try:
        # First, send current status if available
        current_status = await redis_service.get_job_status(job_id)
        if current_status:
            await websocket.send_json(current_status)

            # If already completed or failed, close the connection
            if current_status.get("status") in ("completed", "failed"):
                await websocket.close()
                return

        # Subscribe to progress updates
        pubsub = await redis_service.subscribe_progress(job_id)

        # Listen for updates
        while True:
            try:
                message = await asyncio.wait_for(
                    pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0),
                    timeout=30.0,  # Send heartbeat every 30s if no updates
                )

                if message and message.get("type") == "message":
                    data = json.loads(message["data"])
                    await websocket.send_json(data)

                    # Close connection if download is done
                    if data.get("status") in ("completed", "failed"):
                        logger.info(f"Job {job_id} {data.get('status')}, closing WebSocket")
                        break
                else:
                    # Send heartbeat to keep connection alive
                    try:
                        await websocket.send_json({"type": "heartbeat"})
                    except Exception:
                        break

            except asyncio.TimeoutError:
                # Send heartbeat
                try:
                    await websocket.send_json({"type": "heartbeat"})
                except Exception:
                    break

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for job: {job_id}")
    except Exception as e:
        logger.error(f"WebSocket error for job {job_id}: {e}", exc_info=True)
    finally:
        if pubsub:
            await redis_service.unsubscribe_progress(job_id)
        logger.info(f"WebSocket cleanup complete for job: {job_id}")
