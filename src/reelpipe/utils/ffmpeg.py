"""FFmpeg wrapper utilities."""

import json
import re
import shutil
import subprocess
from pathlib import Path


class FFmpegError(Exception):
    """Raised when FFmpeg operations fail."""

    pass


def check_installed() -> bool:
    """Check if FFmpeg is installed and accessible."""
    return shutil.which("ffmpeg") is not None


def check_ffprobe_installed() -> bool:
    """Check if FFprobe is installed and accessible."""
    return shutil.which("ffprobe") is not None


def get_ffmpeg_version() -> str | None:
    """Get FFmpeg version string."""
    if not check_installed():
        return None
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True,
            text=True,
            check=True,
        )
        first_line = result.stdout.split("\n")[0]
        match = re.search(r"ffmpeg version (\S+)", first_line)
        return match.group(1) if match else "unknown"
    except subprocess.CalledProcessError:
        return None


def check_filter_support(filter_name: str) -> bool:
    """Check if a specific FFmpeg filter is available."""
    if not check_installed():
        return False
    try:
        result = subprocess.run(
            ["ffmpeg", "-filters"],
            capture_output=True,
            text=True,
            check=True,
        )
        return filter_name in result.stdout
    except subprocess.CalledProcessError:
        return False


def has_required_filters() -> tuple[bool, list[str]]:
    """Check for required filters and return missing ones."""
    required = ["silencedetect", "crop", "scale", "ass"]
    missing = [f for f in required if not check_filter_support(f)]
    return len(missing) == 0, missing


def get_video_info(video_path: Path) -> dict:
    """Get video metadata using FFprobe.

    Returns:
        dict with keys: duration, width, height, fps
    """
    if not check_ffprobe_installed():
        raise FFmpegError("FFprobe not installed")

    if not video_path.exists():
        raise FFmpegError(f"Video file not found: {video_path}")

    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        raise FFmpegError(f"FFprobe failed: {e.stderr}") from e
    except json.JSONDecodeError as e:
        raise FFmpegError(f"Failed to parse FFprobe output: {e}") from e

    video_stream = None
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            video_stream = stream
            break

    if not video_stream:
        raise FFmpegError("No video stream found")

    duration = float(data.get("format", {}).get("duration", 0))

    fps_str = video_stream.get("r_frame_rate", "30/1")
    try:
        if "/" in fps_str:
            num, denom = map(int, fps_str.split("/"))
            fps = num / denom if denom else 30.0
        else:
            fps = float(fps_str)
    except (ValueError, ZeroDivisionError):
        fps = 30.0

    return {
        "duration": duration,
        "width": int(video_stream.get("width", 0)),
        "height": int(video_stream.get("height", 0)),
        "fps": fps,
    }


def run_command(
    args: list[str],
    description: str = "",
    capture_output: bool = True,
) -> subprocess.CompletedProcess:
    """Run an FFmpeg command with error handling.

    Args:
        args: Command arguments (without 'ffmpeg' prefix)
        description: Human-readable description for error messages
        capture_output: Whether to capture stdout/stderr

    Returns:
        CompletedProcess instance

    Raises:
        FFmpegError: If command fails
    """
    if not check_installed():
        raise FFmpegError("FFmpeg not installed")

    cmd = ["ffmpeg"] + args

    try:
        result = subprocess.run(
            cmd,
            capture_output=capture_output,
            text=True,
            check=True,
        )
        return result
    except subprocess.CalledProcessError as e:
        error_msg = f"FFmpeg failed"
        if description:
            error_msg += f" ({description})"
        if e.stderr:
            error_msg += f": {e.stderr[:500]}"
        raise FFmpegError(error_msg) from e


def extract_audio(video_path: Path, output_path: Path) -> Path:
    """Extract audio from video as WAV for Whisper processing.

    Args:
        video_path: Input video file
        output_path: Output audio file path

    Returns:
        Path to extracted audio file
    """
    args = [
        "-i", str(video_path),
        "-vn",  # No video
        "-acodec", "pcm_s16le",  # PCM 16-bit
        "-ar", "16000",  # 16kHz sample rate (Whisper expects this)
        "-ac", "1",  # Mono
        "-y",  # Overwrite
        str(output_path),
    ]

    run_command(args, description="audio extraction")
    return output_path
