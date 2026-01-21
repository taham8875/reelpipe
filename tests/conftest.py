"""Shared pytest fixtures for reelpipe tests."""

import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test outputs."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_transcript_words():
    """Sample word-level transcript data for testing."""
    return [
        {"text": "Hello", "start": 0.0, "end": 0.5, "confidence": 0.95},
        {"text": "world", "start": 0.5, "end": 1.0, "confidence": 0.92},
        {"text": "this", "start": 1.2, "end": 1.4, "confidence": 0.88},
        {"text": "is", "start": 1.4, "end": 1.5, "confidence": 0.90},
        {"text": "a", "start": 1.5, "end": 1.6, "confidence": 0.85},
        {"text": "test", "start": 1.6, "end": 2.0, "confidence": 0.93},
    ]


@pytest.fixture
def sample_clip_suggestions():
    """Sample clip suggestions for testing."""
    return [
        {
            "start_time": 10.0,
            "end_time": 55.0,
            "rationale": "Strong opening hook about productivity",
            "hook_text": "The secret to productivity is...",
            "confidence": 0.92,
        },
        {
            "start_time": 120.0,
            "end_time": 175.0,
            "rationale": "Emotional story with high engagement potential",
            "hook_text": "When I first started...",
            "confidence": 0.88,
        },
    ]


@pytest.fixture
def mock_ffmpeg_info():
    """Mock FFmpeg video info response."""
    return {
        "duration": 1800.5,
        "width": 1920,
        "height": 1080,
        "fps": 30.0,
    }
