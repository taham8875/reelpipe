"""CLI entry point for reelpipe."""

import sys
from pathlib import Path

import click

from reelpipe import __version__
from reelpipe.config import ProcessingConfig
from reelpipe.models import AIBackend, CaptionPosition, CropPosition, WhisperModel
from reelpipe.utils.ffmpeg import check_installed, has_required_filters
from reelpipe.utils.progress import console, print_error, print_warning


class ExitCode:
    """Exit codes for the CLI."""

    SUCCESS = 0
    GENERAL_ERROR = 1
    INVALID_ARGS = 2
    INPUT_NOT_FOUND = 3
    FFMPEG_NOT_INSTALLED = 4
    WHISPER_LOAD_FAILED = 5
    API_ERROR = 6
    TRANSCRIPTION_FAILED = 7
    NO_CLIPS_IDENTIFIED = 8
    OUTPUT_WRITE_FAILED = 9


def validate_dependencies() -> bool:
    """Check that all required dependencies are installed.

    Returns:
        True if all dependencies are available, False otherwise
    """
    if not check_installed():
        print_error("FFmpeg not installed")
        console.print("  Install FFmpeg: https://ffmpeg.org/download.html")
        console.print("  - Ubuntu/Debian: sudo apt install ffmpeg")
        console.print("  - macOS: brew install ffmpeg")
        console.print("  - Windows: Download from website")
        return False

    all_present, missing = has_required_filters()
    if not all_present:
        print_error(f"FFmpeg missing required filters: {', '.join(missing)}")
        console.print("  Please install FFmpeg with full codec support.")
        return False

    return True


def validate_input(input_path: str) -> tuple[bool, str]:
    """Validate input path or URL.

    Returns:
        Tuple of (is_valid, error_message)
    """
    lower = input_path.lower()
    is_url = any(
        p in lower for p in ["youtube.com", "youtu.be", "http://", "https://"]
    )

    if is_url:
        if "youtube.com" not in lower and "youtu.be" not in lower:
            return False, "Only YouTube URLs are currently supported"
        return True, ""

    path = Path(input_path)
    if not path.exists():
        return False, f"Input file not found: {input_path}"

    if not path.is_file():
        return False, f"Input path is not a file: {input_path}"

    video_extensions = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv"}
    if path.suffix.lower() not in video_extensions:
        return False, f"Unsupported video format: {path.suffix}"

    return True, ""


@click.command()
@click.argument("input_path", type=str)
@click.option(
    "-o", "--output-dir",
    type=click.Path(path_type=Path),
    default=Path("./output"),
    help="Output directory for clips",
)
@click.option(
    "-n", "--num-clips",
    type=click.IntRange(1, 20),
    default=10,
    help="Maximum number of clips to generate (1-20)",
)
@click.option(
    "--min-duration",
    type=float,
    default=15.0,
    help="Minimum clip duration in seconds",
)
@click.option(
    "--max-duration",
    type=float,
    default=120.0,
    help="Maximum clip duration in seconds (default: 120)",
)
@click.option(
    "-m", "--whisper-model",
    type=click.Choice(["tiny", "base", "small", "medium", "large"]),
    default="medium",
    help="Whisper model size",
)
@click.option(
    "-l", "--language",
    type=str,
    default=None,
    help="Force language code (e.g., 'en', 'ar'). Auto-detect if not specified.",
)
@click.option(
    "--ai-backend",
    type=click.Choice(["claude", "gemini"]),
    default="claude",
    help="AI backend for clip analysis (claude or gemini)",
)
@click.option(
    "--ai-model",
    type=str,
    default=None,
    help="AI model name (e.g., 'gemini-2.5-pro'). Uses default if not specified.",
)
@click.option(
    "--no-silence-removal",
    is_flag=True,
    default=False,
    help="Disable silence removal",
)
@click.option(
    "--silence-threshold",
    type=float,
    default=-30.0,
    help="Silence detection threshold in dB",
)
@click.option(
    "--silence-duration",
    type=float,
    default=0.5,
    help="Minimum silence duration to detect (seconds)",
)
@click.option(
    "--silence-padding",
    type=float,
    default=0.3,
    help="Padding around speech boundaries (seconds)",
)
@click.option(
    "--no-captions",
    is_flag=True,
    default=False,
    help="Disable caption burning",
)
@click.option(
    "--caption-highlight",
    type=str,
    default="#FFFF00",
    help="Highlighted word color (hex)",
)
@click.option(
    "--caption-context",
    type=str,
    default="#888888",
    help="Context words color (hex)",
)
@click.option(
    "--caption-size",
    type=int,
    default=120,
    help="Caption font size in pixels (default: 120)",
)
@click.option(
    "--caption-position",
    type=click.Choice(["top", "center", "bottom"]),
    default="center",
    help="Vertical position for captions",
)
@click.option(
    "--crop-position",
    type=click.Choice(["left", "center", "right"]),
    default="center",
    help="Horizontal position for 9:16 crop (use 'right' for streamers in bottom-right)",
)
@click.option(
    "-p", "--preview",
    is_flag=True,
    default=False,
    help="Preview suggestions before processing",
)
@click.option(
    "-v", "--verbose",
    is_flag=True,
    default=False,
    help="Enable verbose output",
)
@click.option(
    "-q", "--quiet",
    is_flag=True,
    default=False,
    help="Minimal output (errors only)",
)
@click.option(
    "--json",
    "json_output",
    is_flag=True,
    default=False,
    help="Output results as JSON",
)
@click.version_option(version=__version__, prog_name="reelpipe")
def main(
    input_path: str,
    output_dir: Path,
    num_clips: int,
    min_duration: float,
    max_duration: float,
    whisper_model: str,
    language: str | None,
    ai_backend: str,
    ai_model: str | None,
    no_silence_removal: bool,
    silence_threshold: float,
    silence_duration: float,
    silence_padding: float,
    no_captions: bool,
    caption_highlight: str,
    caption_context: str,
    caption_size: int,
    caption_position: str,
    crop_position: str,
    preview: bool,
    verbose: bool,
    quiet: bool,
    json_output: bool,
) -> None:
    """Extract viral short-form clips from videos.

    INPUT can be a local video file path or a YouTube URL.

    \b
    Examples:
        reelpipe video.mp4
        reelpipe "https://www.youtube.com/watch?v=VIDEO_ID"
        reelpipe -n 3 -o ./clips video.mp4
        reelpipe -m small --no-silence-removal video.mp4
    """
    if not quiet:
        console.print(f"[bold]reelpipe[/bold] v{__version__}")

    if not validate_dependencies():
        sys.exit(ExitCode.FFMPEG_NOT_INSTALLED)

    is_valid, error_msg = validate_input(input_path)
    if not is_valid:
        print_error(error_msg)
        sys.exit(ExitCode.INPUT_NOT_FOUND if "not found" in error_msg else ExitCode.INVALID_ARGS)

    try:
        config = ProcessingConfig(
            input_path=input_path,
            output_dir=output_dir,
            num_clips=num_clips,
            min_duration=min_duration,
            max_duration=max_duration,
            whisper_model=WhisperModel(whisper_model),
            language=language,
            ai_backend=AIBackend(ai_backend),
            ai_model=ai_model,
            silence_removal=not no_silence_removal,
            silence_threshold_db=silence_threshold,
            silence_min_duration=silence_duration,
            silence_padding=silence_padding,
            crop_position=CropPosition(crop_position),
            captions_enabled=not no_captions,
            caption_highlight_color=caption_highlight,
            caption_context_color=caption_context,
            caption_font_size=caption_size,
            caption_position=CaptionPosition(caption_position),
            preview_mode=preview,
            verbose=verbose,
            quiet=quiet,
            json_output=json_output,
        )
    except ValueError as e:
        print_error(str(e))
        sys.exit(ExitCode.INVALID_ARGS)

    from reelpipe.pipeline import Pipeline

    pipeline = Pipeline(config)

    try:
        result = pipeline.run()

        if json_output:
            import json
            console.print(json.dumps(result, indent=2))
        else:
            if not quiet:
                console.print()
                console.print(f"[green]Output:[/green] {output_dir}/")
                for clip in result.get("clips", []):
                    duration = clip.get("duration", 0)
                    rationale = clip.get("rationale", "")[:50]
                    console.print(f"  {clip['file']} ({duration:.0f}s) - \"{rationale}...\"")
                console.print()
                total = result.get("total_clips", 0)
                total_dur = result.get("total_duration", 0)
                console.print(f"Total: {total} clips, {total_dur:.0f}s of content")

        sys.exit(ExitCode.SUCCESS)

    except Exception as e:
        if verbose:
            console.print_exception()
        print_error(str(e))
        sys.exit(ExitCode.GENERAL_ERROR)


if __name__ == "__main__":
    main()
