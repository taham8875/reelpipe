"""Silence detection and removal service."""

import re
import subprocess
import tempfile
from pathlib import Path

from reelpipe.utils.ffmpeg import FFmpegError, check_installed, get_video_info, run_command
from reelpipe.utils.progress import progress_spinner


class SilenceError(Exception):
    """Raised when silence operations fail."""

    pass


class SilenceDetector:
    """Detect and remove silence from video clips."""

    def __init__(
        self,
        threshold_db: float = -30.0,
        min_duration: float = 0.5,
        padding: float = 0.3,
    ):
        """Initialize detector.

        Args:
            threshold_db: Silence threshold in dB (e.g., -30)
            min_duration: Minimum silence duration to detect (seconds)
            padding: Padding to preserve around speech (seconds)
        """
        self.threshold_db = threshold_db
        self.min_duration = min_duration
        self.padding = padding

    def detect_silence(self, video_path: Path) -> list[tuple[float, float]]:
        """Detect silent segments in video.

        Args:
            video_path: Path to video file

        Returns:
            List of (start_time, end_time) tuples for silent segments
        """
        if not check_installed():
            raise SilenceError("FFmpeg not installed")

        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-vn",
            "-i", str(video_path),
            "-af", f"silencedetect=n={self.threshold_db}dB:d={self.min_duration}",
            "-f", "null",
            "-",
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            output = result.stderr
        except subprocess.CalledProcessError as e:
            raise SilenceError(f"Silence detection failed: {e}")

        return self._parse_silence_output(output)

    def _parse_silence_output(self, output: str) -> list[tuple[float, float]]:
        """Parse FFmpeg silencedetect output.

        Args:
            output: FFmpeg stderr output

        Returns:
            List of (start, end) tuples for silent segments
        """
        silences = []

        start_pattern = re.compile(r"silence_start: ([\d.]+)")
        end_pattern = re.compile(r"silence_end: ([\d.]+)")

        starts = [float(m.group(1)) for m in start_pattern.finditer(output)]
        ends = [float(m.group(1)) for m in end_pattern.finditer(output)]

        for i, start in enumerate(starts):
            if i < len(ends):
                silences.append((start, ends[i]))

        return silences

    def get_speech_segments(
        self, video_path: Path, video_duration: float | None = None
    ) -> list[tuple[float, float]]:
        """Get segments containing speech (non-silent).

        Args:
            video_path: Path to video file
            video_duration: Total video duration (will be fetched if not provided)

        Returns:
            List of (start, end) tuples for speech segments
        """
        if video_duration is None:
            info = get_video_info(video_path)
            video_duration = info["duration"]

        silences = self.detect_silence(video_path)

        if not silences:
            return [(0.0, video_duration)]

        speech_segments = []
        prev_end = 0.0

        for silence_start, silence_end in silences:
            speech_start = max(0.0, prev_end - self.padding)
            speech_end = silence_start + self.padding

            if speech_end > speech_start:
                speech_segments.append((speech_start, speech_end))

            prev_end = silence_end

        if prev_end < video_duration:
            speech_start = max(0.0, prev_end - self.padding)
            speech_segments.append((speech_start, video_duration))

        return self._merge_adjacent_segments(speech_segments)

    def _merge_adjacent_segments(
        self, segments: list[tuple[float, float]]
    ) -> list[tuple[float, float]]:
        """Merge overlapping or adjacent segments."""
        if not segments:
            return []

        sorted_segments = sorted(segments)
        merged = [sorted_segments[0]]

        for start, end in sorted_segments[1:]:
            last_start, last_end = merged[-1]

            if start <= last_end:
                merged[-1] = (last_start, max(last_end, end))
            else:
                merged.append((start, end))

        return merged

    def remove_silence(self, input_path: Path, output_path: Path) -> Path:
        """Remove silent segments from video.

        Args:
            input_path: Source video path
            output_path: Output video path

        Returns:
            Path to output file
        """
        info = get_video_info(input_path)
        video_duration = info["duration"]

        speech_segments = self.get_speech_segments(input_path, video_duration)

        if not speech_segments:
            raise SilenceError("No speech detected in video")

        if len(speech_segments) == 1:
            start, end = speech_segments[0]
            if abs(start - 0.0) < 0.1 and abs(end - video_duration) < 0.1:
                import shutil
                shutil.copy(input_path, output_path)
                return output_path

        return self._concatenate_segments(input_path, speech_segments, output_path)

    def _concatenate_segments(
        self,
        input_path: Path,
        segments: list[tuple[float, float]],
        output_path: Path,
    ) -> Path:
        """Concatenate multiple video segments.

        Args:
            input_path: Source video path
            segments: List of (start, end) tuples
            output_path: Output path

        Returns:
            Path to output file
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            segment_files = []

            for i, (start, end) in enumerate(segments):
                segment_path = tmp_path / f"segment_{i:03d}.mp4"
                duration = end - start

                args = [
                    "-ss", str(start),
                    "-i", str(input_path),
                    "-t", str(duration),
                    "-c:v", "libx264",
                    "-preset", "ultrafast",
                    "-crf", "18",
                    "-c:a", "aac",
                    "-y",
                    str(segment_path),
                ]

                try:
                    run_command(args, description=f"extract segment {i+1}")
                    segment_files.append(segment_path)
                except FFmpegError as e:
                    raise SilenceError(f"Failed to extract segment: {e}")

            concat_file = tmp_path / "concat.txt"
            with open(concat_file, "w") as f:
                for seg_path in segment_files:
                    f.write(f"file '{seg_path}'\n")

            args = [
                "-f", "concat",
                "-safe", "0",
                "-i", str(concat_file),
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "128k",
                "-y",
                str(output_path),
            ]

            try:
                with progress_spinner("Removing silence..."):
                    run_command(args, description="concatenate segments")
            except FFmpegError as e:
                raise SilenceError(f"Failed to concatenate segments: {e}")

        return output_path

    def calculate_removed_duration(
        self, original_duration: float, final_duration: float
    ) -> float:
        """Calculate total silence removed.

        Args:
            original_duration: Original video duration
            final_duration: Final video duration after silence removal

        Returns:
            Duration of silence removed in seconds
        """
        return max(0.0, original_duration - final_duration)
