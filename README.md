# MediaVault

> A production-grade video & audio downloader SaaS application powered by yt-dlp, FFmpeg, and modern web technologies.

![Next.js](https://img.shields.io/badge/Next.js-15-black) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688) ![Python](https://img.shields.io/badge/Python-3.11+-blue) ![Docker](https://img.shields.io/badge/Docker-Ready-2496ED) ![Redis](https://img.shields.io/badge/Redis-7-DC382D)

---

## Features

- **Multi-Platform Support** — YouTube, Instagram, Facebook, TikTok, Twitter/X, Vimeo
- **Video & Audio Downloads** — Select quality, format, video or audio-only
- **Real-Time Progress** — WebSocket-powered live progress with speed & ETA
- **Async Queue** — Redis-backed job queue, never blocks API requests
- **FFmpeg Integration** — Automatic audio/video merging, format conversion
- **Download History** — Track all past downloads with re-download capability
- **Premium UI** — Dark mode, glassmorphism, responsive, mobile-first design
- **Security** — Rate limiting, CORS, input validation, path traversal protection
- **Docker Ready** — Single `docker compose up` deployment

---

## Architecture

```
User Browser → Next.js (3000) → FastAPI (8000) → Redis Queue → Worker → yt-dlp → FFmpeg → Storage
                                       ↕ WebSocket (progress updates)
```

| Component | Technology |
|-----------|-----------|
| Frontend | Next.js 15, React 19, TypeScript, TailwindCSS |
| Backend | FastAPI, Python 3.11+, Uvicorn |
| Download Engine | yt-dlp (Python API) |
| Media Processing | FFmpeg |
| Queue | Redis 7 |
| Realtime | WebSockets |
| Deployment | Docker, Docker Compose |

---

## Quick Start

### Docker (Recommended)

```bash
# Clone the repository
git clone <repo-url> mediavault && cd mediavault

# Start all services
docker compose up -d

# Open the app
open http://localhost:3000
```

### Manual Development

#### Prerequisites
- Node.js 20+
- Python 3.11+
- Redis
- FFmpeg

#### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

#### Frontend

```bash
cd frontend
npm install
npm run dev
```

#### Redis

```bash
# Docker
docker run -d --name redis -p 6379:6379 redis:7-alpine

# Or install locally
# macOS: brew install redis && redis-server
# Ubuntu: sudo apt install redis-server && redis-server
```

---

## API Documentation

### `POST /api/info` — Extract Video Metadata

```json
// Request
{ "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ" }

// Response
{
  "title": "Video Title",
  "thumbnail": "https://...",
  "uploader": "Channel Name",
  "duration": 212,
  "duration_string": "3:32",
  "formats": [
    { "format_id": "137", "quality": "1080p", "ext": "mp4", "filesize": 123456 }
  ]
}
```

### `POST /api/download` — Start Download

```json
// Request
{ "url": "https://...", "format_id": "137", "type": "video" }

// Response
{ "job_id": "abc123...", "status": "queued", "message": "Download job created" }
```

### `GET /api/download/{job_id}/status` — Check Status

```json
{ "job_id": "abc123", "status": "downloading", "progress": 45.2 }
```

### `GET /api/files/{job_id}` — Download File

Returns the file as a binary stream.

### `GET /api/history` — Download History

```json
{ "history": [{ "job_id": "...", "title": "...", "status": "completed" }] }
```

### `WebSocket /ws/progress/{job_id}` — Real-Time Progress

```json
{ "progress": 67.3, "status": "downloading", "speed": "2.5MiB/s", "eta": "00:15" }
```

### Interactive API Docs

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `STORAGE_PATH` | `./storage` | File storage path |
| `MAX_FILE_SIZE` | `2147483648` (2GB) | Maximum download file size |
| `RETENTION_HOURS` | `24` | Hours before auto-cleanup |
| `RATE_LIMIT` | `10` | Requests per minute per IP |
| `HOST` | `0.0.0.0` | Backend host |
| `PORT` | `8000` | Backend port |
| `SECRET_KEY` | (dev default) | Secret key for security |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed CORS origins |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL for frontend |

---

## Project Structure

```
mediavault/
├── frontend/                  # Next.js 15 Frontend
│   ├── src/
│   │   ├── app/              # Pages & Layout
│   │   ├── components/       # UI Components
│   │   ├── hooks/            # Custom React Hooks
│   │   └── lib/              # API client, types, utils
│   ├── Dockerfile
│   └── package.json
├── backend/                   # FastAPI Backend
│   ├── app/
│   │   ├── api/              # REST endpoints
│   │   ├── ws/               # WebSocket handlers
│   │   ├── services/         # Business logic
│   │   ├── worker/           # Background job worker
│   │   ├── models/           # Pydantic schemas
│   │   ├── utils/            # Validators, security
│   │   ├── config.py         # Configuration
│   │   └── main.py           # App entry point
│   ├── Dockerfile
│   └── requirements.txt
├── storage/                   # Downloaded files
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Troubleshooting

| Issue | Solution |
|-------|---------|
| FFmpeg not found | Install FFmpeg: `apt install ffmpeg` or `brew install ffmpeg` |
| Redis connection failed | Ensure Redis is running on port 6379 |
| CORS errors | Check `CORS_ORIGINS` includes your frontend URL |
| Rate limited (429) | Wait 60 seconds, or increase `RATE_LIMIT` |
| Download stuck | Check worker logs: `docker compose logs backend` |
| File not found after download | Check `STORAGE_PATH` permissions |

---

## Security Measures

- **Rate Limiting**: 10 requests/minute/IP via Redis
- **CORS**: Whitelist-only origins
- **Input Validation**: Pydantic schemas for all requests
- **Filename Sanitization**: Strips dangerous characters
- **Path Traversal Protection**: Validates all file paths against storage root
- **Download Size Limits**: Configurable max file size
- **Queue Limits**: Prevents queue overflow (max 50 jobs)
- **No Shell Execution**: yt-dlp used via Python API only

---

## License

MIT
