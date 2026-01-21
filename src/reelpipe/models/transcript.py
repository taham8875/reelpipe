"""Transcript-related data models."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from reelpipe.models import TranscriptSource


@dataclass
class Word:
    """Individual word with precise timing for caption synchronization."""

    text: str
    start_time: float
    end_time: float
    confidence: float | None = None

    def __post_init__(self) -> None:
        """Validate word attributes."""
        self._validate()

    def _validate(self) -> None:
        """Validate word parameters."""
        if self.start_time < 0:
            raise ValueError("start_time must be >= 0")

        if self.end_time < self.start_time:
            raise ValueError("end_time must be >= start_time")

        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0.0 and 1.0")

    @property
    def duration(self) -> float:
        """Calculate word duration."""
        return self.end_time - self.start_time


@dataclass
class Transcript:
    """Contains the full transcription with word-level timing information."""

    video_id: UUID
    source: TranscriptSource
    language: str
    full_text: str
    words: list[Word]
    id: UUID = field(default_factory=uuid4)
    confidence: float | None = None
    model_used: str | None = None
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        """Validate transcript attributes."""
        self._validate()

    def _validate(self) -> None:
        """Validate transcript parameters."""
        if not self.words:
            raise ValueError("Transcript must have at least one word")

        if self.confidence is not None and not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0.0 and 1.0")

    @property
    def duration(self) -> float:
        """Get total transcript duration."""
        if not self.words:
            return 0.0
        return self.words[-1].end_time - self.words[0].start_time

    @property
    def word_count(self) -> int:
        """Get number of words."""
        return len(self.words)

    def get_words_in_range(self, start: float, end: float) -> list[Word]:
        """Get all words within a time range."""
        return [w for w in self.words if w.start_time >= start and w.end_time <= end]

    def get_text_in_range(self, start: float, end: float) -> str:
        """Get text content within a time range."""
        words = self.get_words_in_range(start, end)
        return " ".join(w.text for w in words)

    def to_dict(self) -> dict:
        """Convert transcript to dictionary for JSON export."""
        return {
            "language": self.language,
            "source": self.source.value,
            "model": self.model_used,
            "words": [
                {
                    "text": w.text,
                    "start": w.start_time,
                    "end": w.end_time,
                    "confidence": w.confidence,
                }
                for w in self.words
            ],
        }
