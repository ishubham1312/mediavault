"""
MediaVault yt-dlp Service.
Handles all yt-dlp operations using the official Python API.
"""

import logging
import os
import re
from typing import Dict, List, Optional, Callable

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError

from app.config import settings
from app.models.schemas import FormatInfo, VideoInfo

logger = logging.getLogger("mediavault.ytdlp")


class YTDLPService:
    """
    Service class wrapping yt-dlp Python API.
    All yt-dlp operations go through this service.
    """

    @staticmethod
    def _get_base_opts() -> Dict:
        """Return base yt-dlp options shared across operations."""
        return {
            "quiet": True,
            "no_warnings": True,
            "no_color": True,
            "geo_bypass": True,
            "socket_timeout": 30,
            "retries": 3,
            "fragment_retries": 3,
            "nocheckcertificate": True,
        }

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        """Sanitize filename to prevent path traversal and invalid characters."""
        # Remove path separators and null bytes
        filename = filename.replace("/", "_").replace("\\", "_").replace("\x00", "")
        # Remove other problematic characters
        filename = re.sub(r'[<>:"|?*]', "_", filename)
        # Limit length
        name, ext = os.path.splitext(filename)
        if len(name) > 200:
            name = name[:200]
        return f"{name}{ext}"

    @staticmethod
    def _format_duration(seconds: Optional[int]) -> Optional[str]:
        """Convert seconds to human-readable duration string."""
        if seconds is None:
            return None
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes}:{secs:02d}"

    @staticmethod
    def _parse_quality(format_info: Dict) -> str:
        """Parse quality label from format info."""
        height = format_info.get("height")
        if height:
            return f"{height}p"
        abr = format_info.get("abr")
        if abr:
            return f"{int(abr)}kbps"
        tbr = format_info.get("tbr")
        if tbr:
            return f"{int(tbr)}kbps"
        format_note = format_info.get("format_note", "")
        if format_note:
            return format_note
        return "unknown"

    def extract_info(self, url: str) -> VideoInfo:
        """
        Extract video metadata without downloading.

        Args:
            url: Video URL to extract info from

        Returns:
            VideoInfo with metadata and available formats

        Raises:
            ValueError: If extraction fails
        """
        opts = self._get_base_opts()
        opts.update({
            "extract_flat": False,
            "skip_download": True,
            "check_formats": False,
            "youtube_include_dash_manifest": False,
            "youtube_include_hls_manifest": False,
        })

        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if info is None:
                raise ValueError("Failed to extract video information")

            # Process formats
            formats = self._process_formats(info.get("formats", []))

            return VideoInfo(
                title=info.get("title", "Unknown Title"),
                thumbnail=info.get("thumbnail"),
                uploader=info.get("uploader") or info.get("channel"),
                duration=info.get("duration"),
                duration_string=self._format_duration(info.get("duration")),
                view_count=info.get("view_count"),
                like_count=info.get("like_count"),
                description=(info.get("description", "") or "")[:500],
                upload_date=info.get("upload_date"),
                webpage_url=info.get("webpage_url", url),
                extractor=info.get("extractor"),
                formats=formats,
            )

        except DownloadError as e:
            error_msg = str(e)
            if "Private video" in error_msg:
                raise ValueError("This video is private and cannot be accessed")
            elif "age" in error_msg.lower():
                raise ValueError("This video is age-restricted and cannot be downloaded")
            elif "geo" in error_msg.lower() or "not available" in error_msg.lower():
                raise ValueError("This video is not available in your region")
            elif "unavailable" in error_msg.lower():
                raise ValueError("This video is unavailable")
            else:
                raise ValueError(f"Failed to extract video info: {error_msg}")
        except ExtractorError as e:
            raise ValueError(f"Unsupported URL or extraction failed: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error extracting info: {e}", exc_info=True)
            raise ValueError(f"An unexpected error occurred: {str(e)}")

    def _process_formats(self, raw_formats: List[Dict]) -> List[FormatInfo]:
        """
        Process and deduplicate formats from yt-dlp.

        Returns simplified, sorted format list with duplicates removed.
        """
        seen_qualities = set()
        video_formats: List[FormatInfo] = []
        audio_formats: List[FormatInfo] = []

        for fmt in raw_formats:
            format_id = fmt.get("format_id", "")
            ext = fmt.get("ext", "")
            vcodec = fmt.get("vcodec", "none")
            acodec = fmt.get("acodec", "none")
            height = fmt.get("height")
            filesize = fmt.get("filesize") or fmt.get("filesize_approx")

            # Skip manifest formats
            if ext in ("mhtml", "json"):
                continue
            # Skip storyboard/image formats
            if vcodec and "storyboard" in str(vcodec).lower():
                continue

            has_video = vcodec not in ("none", None)
            has_audio = acodec not in ("none", None)

            quality = self._parse_quality(fmt)

            # For video formats, deduplicate by height
            if has_video:
                dedup_key = f"video_{height}_{ext}"
                if dedup_key in seen_qualities:
                    continue
                seen_qualities.add(dedup_key)

                video_formats.append(FormatInfo(
                    format_id=format_id,
                    quality=quality,
                    ext=ext,
                    filesize=filesize,
                    has_video=True,
                    has_audio=has_audio,
                    vcodec=vcodec,
                    acodec=acodec if has_audio else None,
                    fps=fmt.get("fps"),
                    tbr=fmt.get("tbr"),
                ))
            elif has_audio:
                dedup_key = f"audio_{quality}_{ext}"
                if dedup_key in seen_qualities:
                    continue
                seen_qualities.add(dedup_key)

                audio_formats.append(FormatInfo(
                    format_id=format_id,
                    quality=quality,
                    ext=ext,
                    filesize=filesize,
                    has_video=False,
                    has_audio=True,
                    vcodec=None,
                    acodec=acodec,
                    tbr=fmt.get("tbr"),
                ))

        # Sort video formats by quality (height) descending
        video_formats.sort(
            key=lambda f: int(f.quality.replace("p", "")) if f.quality.endswith("p") else 0,
            reverse=True,
        )

        # Sort audio formats by bitrate descending
        audio_formats.sort(
            key=lambda f: f.tbr or 0,
            reverse=True,
        )

        return video_formats + audio_formats

    def download(
        self,
        url: str,
        format_id: str,
        download_type: str,
        output_dir: str,
        job_id: str,
        container: Optional[str] = None,
        has_audio: Optional[bool] = None,
        progress_callback: Optional[Callable] = None,
    ) -> str:
        """
        Download media using yt-dlp Python API.

        Args:
            url: Video URL
            format_id: yt-dlp format ID
            download_type: 'video' or 'audio'
            output_dir: Directory to save file
            job_id: Unique job identifier
            progress_callback: Optional callback for progress updates

        Returns:
            Path to downloaded file

        Raises:
            ValueError: If download fails
        """
        os.makedirs(output_dir, exist_ok=True)

        output_template = os.path.join(output_dir, f"{job_id}_%(title)s.%(ext)s")

        opts = self._get_base_opts()
        opts.update({
            "outtmpl": output_template,
            "overwrites": True,
            "max_filesize": settings.MAX_FILE_SIZE,
        })

        # Configure format selection
        if download_type == "audio":
            opts.update({
                "format": f"{format_id}/bestaudio/best",
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }],
            })
        else:
            if has_audio:
                # Combined format already contains audio — download directly, no ffmpeg merge.
                opts.update({"format": format_id})
            else:
                # Video-only format — merge with the best compatible audio track.
                if container == "webm":
                    # WebM containers require Opus/Vorbis audio, not AAC.
                    audio_sel = "bestaudio[acodec=opus]/bestaudio"
                    merge_container = "webm"
                else:
                    audio_sel = "bestaudio[ext=m4a]/bestaudio"
                    merge_container = "mp4"
                opts.update({
                    "format": f"{format_id}+{audio_sel}/{format_id}/best",
                    "merge_output_format": merge_container,
                })

        # Progress hook
        if progress_callback:
            def _progress_hook(d: Dict):
                status = d.get("status", "")
                if status == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
                    downloaded = d.get("downloaded_bytes", 0)
                    progress = (downloaded / total * 100) if total > 0 else 0
                    progress_callback({
                        "status": "downloading",
                        "progress": round(progress, 1),
                        "speed": d.get("_speed_str", ""),
                        "eta": d.get("_eta_str", ""),
                        "total_bytes": total,
                        "downloaded_bytes": downloaded,
                    })
                elif status == "finished":
                    progress_callback({
                        "status": "processing",
                        "progress": 100,
                        "filename": d.get("filename", ""),
                    })

            opts["progress_hooks"] = [_progress_hook]

        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)

            if info is None:
                raise ValueError("Download failed: no info returned")

            # Find the actual downloaded file
            filename = info.get("requested_downloads", [{}])[0].get("filepath") if info.get("requested_downloads") else None
            if not filename:
                filename = ydl.prepare_filename(info)
                # For audio, the extension changes after post-processing
                if download_type == "audio":
                    base, _ = os.path.splitext(filename)
                    filename = f"{base}.mp3"

            if not os.path.exists(filename):
                # Try to find the file in the output directory
                for f in os.listdir(output_dir):
                    if f.startswith(job_id):
                        filename = os.path.join(output_dir, f)
                        break

            if not os.path.exists(filename):
                raise ValueError("Download completed but file not found")

            # Sanitize the final filename
            final_name = self._sanitize_filename(os.path.basename(filename))
            final_path = os.path.join(output_dir, final_name)

            if filename != final_path:
                os.rename(filename, final_path)
                filename = final_path

            return filename

        except DownloadError as e:
            raise ValueError(f"Download failed: {str(e)}")
        except Exception as e:
            logger.error(f"Download error: {e}", exc_info=True)
            raise ValueError(f"Download failed: {str(e)}")


# Singleton instance
ytdlp_service = YTDLPService()
