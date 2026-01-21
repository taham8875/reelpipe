"""Caption generation and burning service."""

from pathlib import Path

from reelpipe.models import CaptionPosition
from reelpipe.models.transcript import Transcript, Word
from reelpipe.utils.ffmpeg import FFmpegError, run_command
from reelpipe.utils.fonts import find_arabic_font, find_default_font, get_font_for_language
from reelpipe.utils.progress import progress_spinner


class CaptionError(Exception):
    """Raised when caption operations fail."""

    pass


class CaptionGenerator:
    """Generate and burn karaoke-style captions onto video clips."""

    def __init__(
        self,
        highlight_color: str = "#FFFF00",
        context_color: str = "#888888",
        font_size: int = 120,
        position: CaptionPosition = CaptionPosition.CENTER,
    ):
        """Initialize caption generator.

        Args:
            highlight_color: Color for currently spoken word (hex)
            context_color: Color for context words (hex)
            font_size: Font size in pixels
            position: Vertical position (top/center/bottom)
        """
        self.highlight_color = highlight_color
        self.context_color = context_color
        self.font_size = font_size
        self.position = position

    def generate_ass(
        self,
        words: list[Word],
        output_path: Path,
        language: str = "en",
        start_offset: float = 0.0,
    ) -> Path:
        """Generate ASS subtitle file with karaoke-style highlighting.

        Args:
            words: List of Word objects with timing
            output_path: Path for output ASS file
            language: Language code for font selection
            start_offset: Offset to subtract from word timestamps

        Returns:
            Path to created ASS file
        """
        font_name = get_font_for_language(language)
        is_rtl = self.is_rtl_language(language)

        highlight_bgr = self._hex_to_ass_color(self.highlight_color)
        context_bgr = self._hex_to_ass_color(self.context_color)

        ass_content = self._build_ass_file(
            words=words,
            font_name=font_name,
            highlight_color=highlight_bgr,
            context_color=context_bgr,
            start_offset=start_offset,
            is_rtl=is_rtl,
        )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(ass_content)

        return output_path

    def _build_ass_file(
        self,
        words: list[Word],
        font_name: str,
        highlight_color: str,
        context_color: str,
        start_offset: float,
        is_rtl: bool = False,
    ) -> str:
        """Build complete ASS file content."""
        # ASS Alignment: 1-3 bottom, 4-6 middle, 7-9 top (left/center/right)
        # We use center alignment (2, 5, 8)
        if self.position == CaptionPosition.TOP:
            alignment = 8  # top-center
            margin_v = 100
        elif self.position == CaptionPosition.CENTER:
            alignment = 5  # middle-center
            margin_v = 0
        else:  # BOTTOM
            alignment = 2  # bottom-center
            margin_v = 100

        header = f"""[Script Info]
Title: Karaoke Captions
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,{font_name},{self.font_size},&H00{highlight_color},&H00{context_color},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,{alignment},60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        events = self._generate_karaoke_events(
            words, highlight_color, context_color, start_offset, is_rtl
        )

        return header + events

    def _generate_karaoke_events(
        self,
        words: list[Word],
        highlight_color: str,
        context_color: str,
        start_offset: float,
        is_rtl: bool = False,
    ) -> str:
        """Generate dialogue events with karaoke highlighting."""
        events = []

        # Use fewer words per line for better readability on vertical video
        words_per_line = 4
        lines = [words[i:i + words_per_line] for i in range(0, len(words), words_per_line)]

        # Unicode RTL markers
        RLO = "\u202E"  # Right-to-Left Override - forces RTL
        PDF = "\u202C"  # Pop Directional Formatting
        RLM = "\u200F"  # Right-to-Left Mark

        for line_words in lines:
            if not line_words:
                continue

            for word_idx, current_word in enumerate(line_words):
                word_start = current_word.start_time - start_offset
                word_end = current_word.end_time - start_offset

                # For RTL: build text in reverse order so it displays correctly
                if is_rtl:
                    text_parts = []
                    for w in reversed(line_words):
                        is_highlighted = w.text == current_word.text and w.start_time == current_word.start_time
                        if is_highlighted:
                            text_parts.append(f"{{\\c&H{highlight_color}&}}{w.text}")
                        else:
                            text_parts.append(f"{{\\c&H{context_color}&}}{w.text}")
                    text = " ".join(text_parts)
                    # Wrap with RTL override for proper rendering
                    text = f"{RLO}{text}{PDF}"
                else:
                    text_parts = []
                    for w in line_words:
                        is_highlighted = w.text == current_word.text and w.start_time == current_word.start_time
                        if is_highlighted:
                            text_parts.append(f"{{\\c&H{highlight_color}&}}{w.text}")
                        else:
                            text_parts.append(f"{{\\c&H{context_color}&}}{w.text}")
                    text = " ".join(text_parts)

                start_ts = self._format_ass_time(word_start)
                end_ts = self._format_ass_time(word_end)

                events.append(f"Dialogue: 0,{start_ts},{end_ts},Karaoke,,0,0,0,,{text}")

        return "\n".join(events)

    def _hex_to_ass_color(self, hex_color: str) -> str:
        """Convert hex color to ASS BGR format.

        Args:
            hex_color: Hex color like '#FFFF00' or '#FF0'

        Returns:
            ASS BGR color string like 'FFFFFF'
        """
        hex_color = hex_color.lstrip("#")

        if len(hex_color) == 3:
            hex_color = "".join(c * 2 for c in hex_color)

        r = hex_color[0:2]
        g = hex_color[2:4]
        b = hex_color[4:6]

        return f"{b}{g}{r}"

    def _format_ass_time(self, seconds: float) -> str:
        """Format seconds to ASS timestamp.

        Args:
            seconds: Time in seconds

        Returns:
            ASS timestamp like '0:01:23.45'
        """
        if seconds < 0:
            seconds = 0

        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60

        return f"{hours}:{minutes:02d}:{secs:05.2f}"

    def burn_captions(
        self,
        video_path: Path,
        ass_path: Path,
        output_path: Path,
    ) -> Path:
        """Burn ASS captions into video.

        Args:
            video_path: Input video path
            ass_path: ASS subtitle file path
            output_path: Output video path

        Returns:
            Path to output video
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)

        ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")

        args = [
            "-i", str(video_path),
            "-vf", f"ass='{ass_escaped}'",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-c:a", "copy",
            "-y",
            str(output_path),
        ]

        try:
            with progress_spinner(f"Burning captions onto {output_path.name}..."):
                run_command(args, description="burn captions")
        except FFmpegError as e:
            raise CaptionError(f"Failed to burn captions: {e}")

        return output_path

    def generate_and_burn(
        self,
        video_path: Path,
        words: list[Word],
        output_path: Path,
        language: str = "en",
        start_offset: float = 0.0,
    ) -> Path:
        """Generate ASS and burn captions in one step.

        Args:
            video_path: Input video path
            words: Word objects with timing
            output_path: Output video path
            language: Language code
            start_offset: Offset for word timestamps

        Returns:
            Path to output video with captions
        """
        ass_path = output_path.with_suffix(".ass")

        try:
            self.generate_ass(words, ass_path, language, start_offset)
            return self.burn_captions(video_path, ass_path, output_path)
        finally:
            if ass_path.exists():
                ass_path.unlink()

    def is_rtl_language(self, language: str) -> bool:
        """Check if language uses RTL script.

        Args:
            language: ISO 639-1 language code

        Returns:
            True if language is RTL
        """
        return language in {"ar", "he", "fa", "ur"}
