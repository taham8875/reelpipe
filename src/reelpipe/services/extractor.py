"""Video clip extraction service."""

from pathlib import Path

from reelpipe.models import CropPosition
from reelpipe.models.clip import ClipSuggestion
from reelpipe.utils.ffmpeg import FFmpegError, run_command
from reelpipe.utils.progress import progress_spinner


class ExtractorError(Exception):
    """Raised when extraction fails."""

    pass


class ClipExtractor:
    """Extract video segments and convert to 9:16 vertical format."""

    def __init__(
        self,
        quality_preserving: bool = True,
        crop_position: CropPosition = CropPosition.CENTER,
    ):
        """Initialize extractor.

        Args:
            quality_preserving: If True, try to avoid unnecessary re-encoding
            crop_position: Horizontal position for 9:16 crop (left/center/right)
        """
        self.quality_preserving = quality_preserving
        self.crop_position = crop_position

    def extract(
        self,
        video_path: Path,
        suggestion: ClipSuggestion,
        output_path: Path,
        apply_crop: bool = True,
    ) -> Path:
        """Extract a clip from the source video.

        Args:
            video_path: Source video path
            suggestion: ClipSuggestion with start/end times
            output_path: Output file path
            apply_crop: Whether to apply 9:16 crop

        Returns:
            Path to extracted clip
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if apply_crop:
            return self._extract_with_crop(
                video_path, suggestion.start_time, suggestion.end_time, output_path
            )
        else:
            return self._extract_segment(
                video_path, suggestion.start_time, suggestion.end_time, output_path
            )

    def _extract_with_crop(
        self,
        video_path: Path,
        start_time: float,
        end_time: float,
        output_path: Path,
    ) -> Path:
        """Extract with crop to 9:16 aspect ratio at specified position."""
        duration = end_time - start_time

        # Calculate x offset based on crop position
        # crop=w:h:x:y where w=ih*9/16, h=ih
        if self.crop_position == CropPosition.LEFT:
            x_offset = "0"
        elif self.crop_position == CropPosition.RIGHT:
            x_offset = "iw-ih*9/16"
        else:  # CENTER
            x_offset = "(iw-ih*9/16)/2"

        filter_complex = (
            f"crop=ih*9/16:ih:{x_offset}:0,"
            "scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2"
        )

        args = [
            "-ss", str(start_time),
            "-i", str(video_path),
            "-t", str(duration),
            "-vf", filter_complex,
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-y",
            str(output_path),
        ]

        try:
            with progress_spinner(f"Extracting clip to {output_path.name}..."):
                run_command(args, description="clip extraction with crop")
        except FFmpegError as e:
            raise ExtractorError(f"Failed to extract clip: {e}")

        if not output_path.exists():
            raise ExtractorError(f"Output file not created: {output_path}")

        return output_path

    def _extract_segment(
        self,
        video_path: Path,
        start_time: float,
        end_time: float,
        output_path: Path,
    ) -> Path:
        """Extract segment without cropping (quality-preserving when possible)."""
        duration = end_time - start_time

        if self.quality_preserving:
            args = [
                "-ss", str(start_time),
                "-i", str(video_path),
                "-t", str(duration),
                "-c", "copy",
                "-avoid_negative_ts", "make_zero",
                "-y",
                str(output_path),
            ]
        else:
            args = [
                "-ss", str(start_time),
                "-i", str(video_path),
                "-t", str(duration),
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "23",
                "-c:a", "aac",
                "-b:a", "128k",
                "-y",
                str(output_path),
            ]

        try:
            run_command(args, description="segment extraction")
        except FFmpegError as e:
            raise ExtractorError(f"Failed to extract segment: {e}")

        return output_path

    def get_output_resolution(self) -> tuple[int, int]:
        """Get the target output resolution (9:16 vertical)."""
        return (1080, 1920)

    @staticmethod
    def calculate_crop_params(width: int, height: int) -> tuple[int, int, int, int]:
        """Calculate center-crop parameters for 9:16 output.

        Args:
            width: Source width
            height: Source height

        Returns:
            Tuple of (crop_width, crop_height, x_offset, y_offset)
        """
        target_ratio = 9 / 16

        source_ratio = width / height

        if source_ratio > target_ratio:
            crop_height = height
            crop_width = int(height * target_ratio)
            x_offset = (width - crop_width) // 2
            y_offset = 0
        else:
            crop_width = width
            crop_height = int(width / target_ratio)
            x_offset = 0
            y_offset = (height - crop_height) // 2

        return (crop_width, crop_height, x_offset, y_offset)
