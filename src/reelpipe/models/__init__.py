"""Data models and enumerations for reelpipe."""

from enum import Enum


class SourceType(Enum):
    """Type of video source."""

    LOCAL = "local"
    YOUTUBE = "youtube"


class TranscriptSource(Enum):
    """Source of the transcript."""

    WHISPER = "whisper"
    YOUTUBE_MANUAL = "youtube_manual"
    YOUTUBE_AUTO = "youtube_auto"


class ClipStatus(Enum):
    """Status of a clip suggestion."""

    SUGGESTED = "suggested"
    APPROVED = "approved"
    REJECTED = "rejected"
    MODIFIED = "modified"


class ClipSource(Enum):
    """How the clip was identified."""

    AI = "ai"
    FALLBACK = "fallback"


class WhisperModel(Enum):
    """Available Whisper model sizes."""

    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class VideoStatus(Enum):
    """Processing status of a video."""

    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class CropPosition(Enum):
    """Horizontal position for 9:16 crop."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class CaptionPosition(Enum):
    """Vertical position for captions."""

    TOP = "top"
    CENTER = "center"
    BOTTOM = "bottom"


class AIBackend(Enum):
    """Available AI backends for analysis."""
    CLAUDE = "claude"
    GEMINI = "gemini"


from reelpipe.models.video import OutputClip, SourceVideo
from reelpipe.models.transcript import Transcript, Word
from reelpipe.models.clip import ClipSuggestion

__all__ = [
    "SourceType",
    "TranscriptSource",
    "ClipStatus",
    "ClipSource",
    "WhisperModel",
    "VideoStatus",
    "CropPosition",
    "CaptionPosition",
    "AIBackend",
    "SourceVideo",
    "OutputClip",
    "Transcript",
    "Word",
    "ClipSuggestion",
]
