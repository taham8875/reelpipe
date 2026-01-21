"""Main pipeline orchestration for reelpipe."""

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from reelpipe.config import ProcessingConfig
from reelpipe.models import SourceType, VideoStatus
from reelpipe.models.clip import ClipSuggestion
from reelpipe.models.transcript import Transcript
from reelpipe.models.video import OutputClip, SourceVideo
from reelpipe.services.analyzer import ClipAnalyzer
from reelpipe.services.captioner import CaptionGenerator
from reelpipe.services.extractor import ClipExtractor
from reelpipe.services.silence import SilenceDetector
from reelpipe.services.transcriber import WhisperTranscriber, TranscriptionError
from reelpipe.utils.ffmpeg import get_video_info
from reelpipe.utils.progress import (
    console,
    create_progress,
    format_duration,
    print_error,
    print_step,
    print_success,
    print_warning,
)


# Minimum available disk space in bytes (500MB)
MIN_DISK_SPACE_BYTES = 500 * 1024 * 1024


class PipelineError(Exception):
    """Raised when pipeline execution fails."""

    pass


class Pipeline:
    """Main pipeline orchestrator for video clip extraction."""

    def __init__(self, config: ProcessingConfig):
        """Initialize pipeline with configuration.

        Args:
            config: Processing configuration
        """
        self.config = config
        self.source_video: SourceVideo | None = None
        self.transcript: Transcript | None = None
        self.suggestions: list[ClipSuggestion] = []
        self.output_clips: list[OutputClip] = []

    def run(self) -> dict[str, Any]:
        """Execute the full processing pipeline.

        Returns:
            Result dictionary with clip information
        """
        self._check_disk_space()

        total_steps = 5 if self.config.captions_enabled else 4
        if self.config.silence_removal:
            total_steps += 1

        step = 1

        print_step(step, total_steps, "Loading video...")
        self._load_video()
        self._validate_video_length()
        step += 1

        print_step(step, total_steps, "Transcribing audio...")
        self._transcribe()
        self._validate_transcript_content()
        step += 1

        print_step(step, total_steps, "Analyzing for viral moments...")
        self._analyze()
        step += 1

        if self.config.preview_mode:
            approved = self._preview_suggestions()
            if not approved:
                return {"status": "cancelled", "clips": []}

        print_step(step, total_steps, "Extracting clips...")
        self._extract_clips()
        step += 1

        if self.config.silence_removal:
            print_step(step, total_steps, "Removing silence...")
            self._remove_silence()
            step += 1

        if self.config.captions_enabled:
            print_step(step, total_steps, "Burning captions...")
            self._burn_captions()

        self._generate_manifest()

        return self._build_result()

    def _check_disk_space(self) -> None:
        """Check if there's sufficient disk space for processing."""
        output_dir = self.config.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            disk_usage = shutil.disk_usage(output_dir)
            if disk_usage.free < MIN_DISK_SPACE_BYTES:
                free_mb = disk_usage.free / (1024 * 1024)
                print_warning(
                    f"Low disk space warning: Only {free_mb:.0f}MB available.\n"
                    "  Video processing may fail if disk space runs out."
                )
        except Exception:
            pass

    def _validate_video_length(self) -> None:
        """Check if video is long enough for clip extraction."""
        if self.source_video is None:
            return

        if self.source_video.duration_seconds < self.config.min_duration:
            raise PipelineError(
                f"Video is too short ({self.source_video.duration_seconds:.0f}s) "
                f"for clip extraction. Minimum clip length is {self.config.min_duration}s."
            )

    def _validate_transcript_content(self) -> None:
        """Check if transcript has sufficient content."""
        if self.transcript is None:
            return

        if not self.transcript.words:
            raise PipelineError(
                "No speech detected in video.\n"
                "  This may be a music-only video or the audio quality is too poor.\n"
                "  Please check that the video contains clear speech."
            )

        total_word_duration = sum(w.duration for w in self.transcript.words)
        if total_word_duration < self.config.min_duration:
            raise PipelineError(
                f"Insufficient speech content detected ({total_word_duration:.0f}s of speech).\n"
                f"  Minimum clip duration is {self.config.min_duration}s.\n"
                "  The video may not have enough spoken content for clip extraction."
            )

    def _load_video(self) -> None:
        """Load and validate source video."""
        input_path = Path(self.config.input_path)

        if self.config.is_youtube_url:
            from reelpipe.services.downloader import YouTubeDownloader
            downloader = YouTubeDownloader()
            input_path = downloader.download(
                self.config.input_path,
                self.config.output_dir,
            )

        if not input_path.exists():
            raise PipelineError(f"Video file not found: {input_path}")

        try:
            info = get_video_info(input_path)
        except Exception as e:
            raise PipelineError(f"Could not read video info: {e}")

        self.source_video = SourceVideo(
            file_path=input_path,
            source_type=SourceType.YOUTUBE if self.config.is_youtube_url else SourceType.LOCAL,
            duration_seconds=info["duration"],
            resolution=(info["width"], info["height"]),
            fps=info["fps"],
            youtube_url=self.config.input_path if self.config.is_youtube_url else None,
        )

        if not self.config.quiet:
            duration_str = format_duration(self.source_video.duration_seconds)
            print_success(f"Loaded video: {input_path.name} ({duration_str})")

    def _transcribe(self) -> None:
        """Transcribe video audio."""
        if self.source_video is None:
            raise PipelineError("Video not loaded")

        if self.source_video.source_type == SourceType.YOUTUBE and self.source_video.has_subtitles:
            self._use_youtube_subtitles()
            return

        transcriber = WhisperTranscriber(model_size=self.config.whisper_model)

        # Check for cached transcript
        transcript_path = self.config.output_dir / "transcript.json"
        cached = transcriber.load_cached_transcript(transcript_path, self.source_video.id)

        if cached:
            self.transcript = cached
            if not self.config.quiet:
                print_success(f"Using cached transcript ({cached.language})")
            return

        self.transcript = transcriber.transcribe(
            video_path=self.source_video.file_path,
            video_id=self.source_video.id,
            language=self.config.language,
        )

        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        transcriber.export_json(self.transcript, transcript_path)

        if not self.config.quiet:
            print_success(
                f"Transcribed ({self.config.whisper_model.value} model, "
                f"{self.transcript.language} detected)"
            )

    def _use_youtube_subtitles(self) -> None:
        """Use downloaded YouTube subtitles instead of Whisper."""
        pass

    def _analyze(self) -> None:
        """Analyze transcript for viral-worthy segments."""
        if self.transcript is None:
            raise PipelineError("Transcript not available")

        analyzer = ClipAnalyzer(
            output_dir=self.config.output_dir,
            backend=self.config.ai_backend,
            model=self.config.ai_model,
        )

        self.suggestions = analyzer.analyze(
            transcript=self.transcript,
            num_clips=self.config.num_clips,
            min_duration=self.config.min_duration,
            max_duration=self.config.max_duration,
        )

        if not self.suggestions:
            raise PipelineError("No clips could be identified from the video")

        if not self.config.quiet:
            print_success(f"{len(self.suggestions)} clips identified")

    def _preview_suggestions(self) -> bool:
        """Show interactive preview of suggestions.

        Returns:
            True if user approved, False if cancelled
        """
        from reelpipe.services.preview import PreviewManager
        preview_mgr = PreviewManager()
        return preview_mgr.show_and_select(self.suggestions)

    def _extract_clips(self) -> None:
        """Extract video clips based on suggestions."""
        if self.source_video is None:
            raise PipelineError("Video not loaded")

        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        extractor = ClipExtractor(crop_position=self.config.crop_position)
        temp_clips_dir = self.config.output_dir / ".temp_clips"
        temp_clips_dir.mkdir(exist_ok=True)

        approved_suggestions = [
            s for s in self.suggestions if s.status != s.status.REJECTED
        ]

        for i, suggestion in enumerate(approved_suggestions, 1):
            clip_name = f"clip_{i:03d}.mp4"
            clip_path = temp_clips_dir / clip_name

            extractor.extract(
                video_path=self.source_video.file_path,
                suggestion=suggestion,
                output_path=clip_path,
                apply_crop=True,
            )

            clip_info = get_video_info(clip_path)

            self.output_clips.append({
                "suggestion": suggestion,
                "temp_path": clip_path,
                "final_name": clip_name,
                "duration": clip_info["duration"],
                "original_duration": suggestion.duration,
            })

        if not self.config.quiet:
            print_success(f"Extracted {len(self.output_clips)} clips")

    def _remove_silence(self) -> None:
        """Remove silence from extracted clips."""
        detector = SilenceDetector(
            threshold_db=self.config.silence_threshold_db,
            min_duration=self.config.silence_min_duration,
            padding=self.config.silence_padding,
        )

        for clip_data in self.output_clips:
            temp_path = clip_data["temp_path"]
            processed_path = temp_path.with_stem(temp_path.stem + "_nosilence")

            try:
                detector.remove_silence(temp_path, processed_path)
                new_info = get_video_info(processed_path)

                temp_path.unlink()
                processed_path.rename(temp_path)

                clip_data["duration"] = new_info["duration"]
            except Exception:
                pass

        if not self.config.quiet:
            total_removed = sum(
                c["original_duration"] - c["duration"] for c in self.output_clips
            )
            print_success(f"Silence removed: {total_removed:.1f}s total")

    def _burn_captions(self) -> None:
        """Burn captions onto clips."""
        if self.transcript is None:
            raise PipelineError("Transcript not available")

        captioner = CaptionGenerator(
            highlight_color=self.config.caption_highlight_color,
            context_color=self.config.caption_context_color,
            font_size=self.config.caption_font_size,
            position=self.config.caption_position,
        )

        for clip_data in self.output_clips:
            suggestion = clip_data["suggestion"]
            temp_path = clip_data["temp_path"]
            final_path = self.config.output_dir / clip_data["final_name"]

            words = self.transcript.get_words_in_range(
                suggestion.start_time, suggestion.end_time
            )

            if words:
                captioner.generate_and_burn(
                    video_path=temp_path,
                    words=words,
                    output_path=final_path,
                    language=self.transcript.language,
                    start_offset=suggestion.start_time,
                )
                temp_path.unlink()
            else:
                shutil.move(temp_path, final_path)

            clip_data["final_path"] = final_path

        temp_clips_dir = self.config.output_dir / ".temp_clips"
        if temp_clips_dir.exists():
            shutil.rmtree(temp_clips_dir)

        if not self.config.quiet:
            print_success("Captions burned")

    def _generate_manifest(self) -> None:
        """Generate manifest.json with clip metadata."""
        manifest = {
            "version": "1.0",
            "created_at": datetime.now().isoformat(),
            "source": {
                "file": str(self.source_video.file_path) if self.source_video else "",
                "type": self.source_video.source_type.value if self.source_video else "",
                "duration": self.source_video.duration_seconds if self.source_video else 0,
                "language": self.transcript.language if self.transcript else "",
            },
            "config": {
                "whisper_model": self.config.whisper_model.value,
                "silence_removal": self.config.silence_removal,
                "silence_threshold_db": self.config.silence_threshold_db,
            },
            "clips": [],
            "stats": {
                "total_clips": len(self.output_clips),
                "total_duration": sum(c["duration"] for c in self.output_clips),
                "silence_removed_seconds": sum(
                    c["original_duration"] - c["duration"] for c in self.output_clips
                ),
            },
        }

        for clip_data in self.output_clips:
            suggestion = clip_data["suggestion"]
            final_path = clip_data.get("final_path", self.config.output_dir / clip_data["final_name"])

            manifest["clips"].append({
                "file": clip_data["final_name"],
                "source_start": suggestion.start_time,
                "source_end": suggestion.end_time,
                "duration": clip_data["duration"],
                "rationale": suggestion.rationale,
                "confidence": suggestion.confidence,
            })

        manifest_path = self.config.output_dir / "manifest.json"
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)

    def _build_result(self) -> dict[str, Any]:
        """Build result dictionary."""
        return {
            "status": "success",
            "input": {
                "path": str(self.source_video.file_path) if self.source_video else "",
                "type": self.source_video.source_type.value if self.source_video else "",
                "duration": self.source_video.duration_seconds if self.source_video else 0,
                "language": self.transcript.language if self.transcript else "",
            },
            "output": {
                "directory": str(self.config.output_dir),
            },
            "clips": [
                {
                    "file": c["final_name"],
                    "duration": c["duration"],
                    "source_start": c["suggestion"].start_time,
                    "source_end": c["suggestion"].end_time,
                    "rationale": c["suggestion"].rationale,
                    "silence_removed": c["original_duration"] - c["duration"],
                }
                for c in self.output_clips
            ],
            "total_clips": len(self.output_clips),
            "total_duration": sum(c["duration"] for c in self.output_clips),
            "warnings": [],
            "errors": [],
        }
