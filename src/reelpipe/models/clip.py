"""Clip suggestion data model."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reelpipe.models import ClipSource, ClipStatus


@dataclass
class ClipSuggestion:
    """AI-identified segment recommended for extraction."""

    transcript_id: UUID
    start_time: float
    end_time: float
    rationale: str
    confidence: float
    transcript_excerpt: str
    id: UUID = field(default_factory=uuid4)
    hook_text: str | None = None
    status: ClipStatus = ClipStatus.SUGGESTED
    source: ClipSource = ClipSource.AI
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        """Validate clip suggestion attributes."""
        self._validate()

    def _validate(self) -> None:
        """Validate clip parameters."""
        if self.start_time < 0:
            raise ValueError("start_time must be >= 0")

        if self.end_time <= self.start_time:
            raise ValueError("end_time must be > start_time")

        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0.0 and 1.0")

    @property
    def duration(self) -> float:
        """Calculate clip duration."""
        return self.end_time - self.start_time

    def is_within_bounds(self, min_duration: float, max_duration: float) -> bool:
        """Check if clip duration is within specified bounds."""
        return min_duration <= self.duration <= max_duration

    def approve(self) -> None:
        """Mark clip as approved."""
        self.status = ClipStatus.APPROVED

    def reject(self) -> None:
        """Mark clip as rejected."""
        self.status = ClipStatus.REJECTED

    def modify(self, new_start: float, new_end: float) -> None:
        """Modify clip timestamps."""
        if new_end <= new_start:
            raise ValueError("new_end must be > new_start")
        self.start_time = new_start
        self.end_time = new_end
        self.status = ClipStatus.MODIFIED

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON output."""
        return {
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "rationale": self.rationale,
            "hook_text": self.hook_text,
            "confidence": self.confidence,
            "status": self.status.value,
            "source": self.source.value,
        }
