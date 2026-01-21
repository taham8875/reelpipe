"""Video-related data models."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

from reelpipe.models import SourceType, VideoStatus


@dataclass
class SourceVideo:
    """Represents the input video file."""

    file_path: Path
    source_type: SourceType
    duration_seconds: float
    resolution: tuple[int, int]
    fps: float
    id: UUID = field(default_factory=uuid4)
    youtube_url: str | None = None
    detected_language: str | None = None
    has_subtitles: bool = False
    status: VideoStatus = VideoStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        """Validate video attributes."""
        self._validate()

    def _validate(self) -> None:
        """Validate all video parameters."""
        if self.duration_seconds <= 15:
            raise ValueError("Video duration must be greater than 15 seconds")

        width, height = self.resolution
        if width <= 0 or height <= 0:
            raise ValueError("Resolution width and height must be positive")

        if self.fps <= 0:
            raise ValueError("FPS must be positive")

        if self.source_type == SourceType.YOUTUBE and not self.youtube_url:
            raise ValueError("YouTube videos must have youtube_url set")

    @property
    def width(self) -> int:
        """Get video width."""
        return self.resolution[0]

    @property
    def height(self) -> int:
        """Get video height."""
        return self.resolution[1]

    @property
    def aspect_ratio(self) -> float:
        """Get aspect ratio (width/height)."""
        return self.width / self.height


@dataclass
class OutputClip:
    """Final processed video clip ready for posting."""

    suggestion_id: UUID
    video_id: UUID
    file_path: Path
    file_name: str
    duration_seconds: float
    original_duration: float
    resolution: tuple[int, int]
    source_start: float
    source_end: float
    silence_removed: bool
    captions_burned: bool
    file_size_bytes: int
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        """Validate output clip attributes."""
        self._validate()

    def _validate(self) -> None:
        """Validate all clip parameters."""
        if self.resolution != (1080, 1920):
            raise ValueError("Output resolution must be 1080x1920 (9:16 vertical)")

        if self.duration_seconds > self.original_duration:
            raise ValueError("Final duration cannot exceed original duration")

        if self.file_size_bytes <= 0:
            raise ValueError("File size must be positive")

    @property
    def silence_removed_seconds(self) -> float:
        """Calculate how much silence was removed."""
        return self.original_duration - self.duration_seconds
