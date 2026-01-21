"""Whisper transcription service."""

import json
import tempfile
from pathlib import Path
from uuid import UUID

from reelpipe.models import TranscriptSource, WhisperModel
from reelpipe.models.transcript import Transcript, Word
from reelpipe.utils.ffmpeg import extract_audio
from reelpipe.utils.progress import print_info, progress_spinner


class TranscriptionError(Exception):
    """Raised when transcription fails."""

    pass


class WhisperTranscriber:
    """Whisper-based transcription service with word-level timestamps."""

    def __init__(self, model_size: WhisperModel = WhisperModel.MEDIUM):
        """Initialize the transcriber.

        Args:
            model_size: Whisper model to use
        """
        self.model_size = model_size
        self._model = None

    def _load_model(self):
        """Lazy load the Whisper model."""
        if self._model is None:
            try:
                import stable_whisper
                with progress_spinner(f"Loading Whisper {self.model_size.value} model..."):
                    self._model = stable_whisper.load_model(self.model_size.value)
            except ImportError:
                raise TranscriptionError(
                    "stable-ts not installed. Run: pip install stable-ts"
                )
            except Exception as e:
                raise TranscriptionError(f"Failed to load Whisper model: {e}")

    def transcribe(
        self,
        video_path: Path,
        video_id: UUID,
        language: str | None = None,
    ) -> Transcript:
        """Transcribe a video file with word-level timestamps.

        Args:
            video_path: Path to video file
            video_id: UUID of the source video
            language: Optional language code (auto-detect if None)

        Returns:
            Transcript object with word timings
        """
        self._load_model()

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            audio_path = Path(tmp.name)

        try:
            with progress_spinner("Extracting audio..."):
                extract_audio(video_path, audio_path)

            with progress_spinner("Transcribing audio..."):
                result = self._model.transcribe(
                    str(audio_path),
                    language=language,
                    word_timestamps=True,
                )

            detected_lang = result.language if hasattr(result, 'language') else language or "en"

            words = []
            full_text_parts = []

            for segment in result.segments:
                full_text_parts.append(segment.text.strip())

                if hasattr(segment, 'words') and segment.words:
                    for word in segment.words:
                        words.append(Word(
                            text=word.word.strip(),
                            start_time=word.start,
                            end_time=word.end,
                            confidence=getattr(word, 'probability', None),
                        ))

            if not words:
                raise TranscriptionError("No words detected in transcription")

            return Transcript(
                video_id=video_id,
                source=TranscriptSource.WHISPER,
                language=detected_lang,
                full_text=" ".join(full_text_parts),
                words=words,
                model_used=self.model_size.value,
            )

        finally:
            if audio_path.exists():
                audio_path.unlink()

    def export_json(self, transcript: Transcript, output_path: Path) -> Path:
        """Export transcript to JSON file.

        Args:
            transcript: Transcript to export
            output_path: Path for output file

        Returns:
            Path to created file
        """
        data = transcript.to_dict()
        # Add video_id for cache validation
        data["video_id"] = str(transcript.video_id)

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        return output_path

    def load_cached_transcript(
        self,
        cache_path: Path,
        video_id: UUID,
    ) -> Transcript | None:
        """Load transcript from cache if it exists and matches video.

        Args:
            cache_path: Path to cached transcript JSON
            video_id: UUID of current video

        Returns:
            Transcript if cache is valid, None otherwise
        """
        if not cache_path.exists():
            return None

        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Validate cache matches current video
            cached_video_id = data.get("video_id")
            if cached_video_id and cached_video_id != str(video_id):
                return None

            # Reconstruct transcript
            words = [
                Word(
                    text=w["text"],
                    start_time=w["start"],
                    end_time=w["end"],
                    confidence=w.get("confidence"),
                )
                for w in data.get("words", [])
            ]

            if not words:
                return None

            return Transcript(
                video_id=video_id,
                source=TranscriptSource(data.get("source", "whisper")),
                language=data.get("language", "en"),
                full_text=" ".join(w.text for w in words),
                words=words,
                model_used=data.get("model"),
            )

        except Exception:
            return None

    @staticmethod
    def detect_language(video_path: Path) -> str:
        """Auto-detect the primary language of a video.

        Args:
            video_path: Path to video file

        Returns:
            ISO 639-1 language code
        """
        try:
            import stable_whisper
            model = stable_whisper.load_model("tiny")

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                audio_path = Path(tmp.name)

            try:
                extract_audio(video_path, audio_path)

                result = model.transcribe(str(audio_path), task="detect_language")
                return result.language if hasattr(result, 'language') else "en"
            finally:
                if audio_path.exists():
                    audio_path.unlink()

        except Exception:
            return "en"
