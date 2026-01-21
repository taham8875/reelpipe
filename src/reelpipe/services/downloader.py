"""YouTube video download service."""

import json
import re
from pathlib import Path

from reelpipe.models.transcript import Word
from reelpipe.utils.progress import print_info, progress_spinner


class DownloaderError(Exception):
    """Raised when download fails."""

    pass


class YouTubeDownloader:
    """Download YouTube videos and subtitles using yt-dlp."""

    def __init__(self):
        """Initialize downloader."""
        self._ydl = None

    def _get_ydl(self, opts: dict | None = None):
        """Get or create yt-dlp instance."""
        try:
            import yt_dlp
        except ImportError:
            raise DownloaderError("yt-dlp not installed. Run: pip install yt-dlp")

        default_opts = {
            "quiet": True,
            "no_warnings": True,
        }
        if opts:
            default_opts.update(opts)

        return yt_dlp.YoutubeDL(default_opts)

    def check_subtitles(self, url: str) -> dict[str, list[str]]:
        """Check available subtitles for a YouTube video.

        Args:
            url: YouTube video URL

        Returns:
            Dict with 'manual' and 'auto' keys containing language codes
        """
        opts = {
            "skip_download": True,
        }

        try:
            with self._get_ydl(opts) as ydl:
                info = ydl.extract_info(url, download=False)

                return {
                    "manual": list(info.get("subtitles", {}).keys()),
                    "auto": list(info.get("automatic_captions", {}).keys()),
                }
        except Exception as e:
            raise DownloaderError(f"Failed to check subtitles: {e}")

    def extract_video_id(self, url: str) -> str | None:
        """Extract YouTube video ID from URL.

        Args:
            url: YouTube video URL

        Returns:
            Video ID or None if not found
        """
        patterns = [
            r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)([a-zA-Z0-9_-]{11})",
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    def _find_cached_video(self, output_dir: Path, video_id: str) -> Path | None:
        """Find cached video file by video ID.

        Args:
            output_dir: Directory to search
            video_id: YouTube video ID

        Returns:
            Path to cached video or None
        """
        # Check for metadata file that stores video ID mapping
        cache_file = output_dir / ".video_cache.json"
        if cache_file.exists():
            try:
                with open(cache_file, "r") as f:
                    cache = json.load(f)
                if video_id in cache:
                    cached_path = Path(cache[video_id])
                    if cached_path.exists():
                        return cached_path
            except Exception:
                pass

        # Fallback: search for any mp4 file (less reliable)
        return None

    def _save_cache_entry(self, output_dir: Path, video_id: str, video_path: Path) -> None:
        """Save video ID to file mapping.

        Args:
            output_dir: Output directory
            video_id: YouTube video ID
            video_path: Path to video file
        """
        cache_file = output_dir / ".video_cache.json"
        cache = {}
        if cache_file.exists():
            try:
                with open(cache_file, "r") as f:
                    cache = json.load(f)
            except Exception:
                pass

        cache[video_id] = str(video_path)

        with open(cache_file, "w") as f:
            json.dump(cache, f, indent=2)

    def download(
        self,
        url: str,
        output_dir: Path,
        preferred_languages: list[str] | None = None,
    ) -> Path:
        """Download video (and subtitles if available).

        Args:
            url: YouTube video URL
            output_dir: Directory to save video
            preferred_languages: Preferred subtitle languages

        Returns:
            Path to downloaded video file
        """
        if preferred_languages is None:
            preferred_languages = ["en", "ar"]

        output_dir.mkdir(parents=True, exist_ok=True)

        # Check for cached video
        video_id = self.extract_video_id(url)
        if video_id:
            cached = self._find_cached_video(output_dir, video_id)
            if cached:
                print_info(f"Using cached video: {cached.name}")
                return cached

        opts = {
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
            "writesubtitles": True,
            "writeautosub": True,
            "subtitleslangs": preferred_languages,
            "subtitlesformat": "json3/vtt/srt",
            "merge_output_format": "mp4",
        }

        try:
            with self._get_ydl(opts) as ydl:
                info = ydl.extract_info(url, download=True)

                filename = ydl.prepare_filename(info)
                video_path = Path(filename)

                if not video_path.exists():
                    mp4_path = video_path.with_suffix(".mp4")
                    if mp4_path.exists():
                        video_path = mp4_path
                    else:
                        for f in output_dir.glob("*.mp4"):
                            video_path = f
                            break

                if not video_path.exists():
                    raise DownloaderError("Downloaded video file not found")

                # Save to cache
                if video_id:
                    self._save_cache_entry(output_dir, video_id, video_path)

                return video_path

        except Exception as e:
            if "DownloaderError" in str(type(e)):
                raise
            raise DownloaderError(f"Failed to download video: {e}")

    def download_video_with_subs(
        self,
        url: str,
        output_dir: Path,
        languages: list[str] | None = None,
    ) -> tuple[Path, Path | None]:
        """Download video with subtitles.

        Args:
            url: YouTube video URL
            output_dir: Output directory
            languages: Preferred languages

        Returns:
            Tuple of (video_path, subtitle_path or None)
        """
        if languages is None:
            languages = ["en", "ar"]

        video_path = self.download(url, output_dir, languages)

        sub_path = None
        for lang in languages:
            for ext in [".json3", f".{lang}.json3", f".{lang}.vtt", f".{lang}.srt"]:
                candidate = video_path.with_suffix(ext)
                if candidate.exists():
                    sub_path = candidate
                    break
            if sub_path:
                break

        if not sub_path:
            for f in output_dir.glob("*.json3"):
                sub_path = f
                break

        return video_path, sub_path

    def parse_json3_subs(self, filepath: Path) -> list[Word]:
        """Parse JSON3 subtitle file to Word objects.

        Args:
            filepath: Path to JSON3 subtitle file

        Returns:
            List of Word objects with timing
        """
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        words = []

        for event in data.get("events", []):
            start_ms = int(event.get("tStartMs", 0))
            duration_ms = int(event.get("dDurationMs", 0))

            segs = event.get("segs", [])
            if not segs:
                continue

            current_offset = 0
            for seg in segs:
                text = seg.get("utf8", "").strip()
                if not text:
                    continue

                seg_offset = seg.get("tOffsetMs", 0)

                word_start = (start_ms + seg_offset) / 1000.0
                word_end = word_start + 0.3

                for word_text in text.split():
                    if word_text:
                        words.append(Word(
                            text=word_text,
                            start_time=word_start,
                            end_time=word_end,
                        ))
                        word_start = word_end
                        word_end += 0.3

        return words

    def parse_vtt_subs(self, filepath: Path) -> list[Word]:
        """Parse VTT subtitle file to Word objects.

        Args:
            filepath: Path to VTT file

        Returns:
            List of Word objects
        """
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        timestamp_pattern = re.compile(
            r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})\.(\d{3})"
        )

        words = []
        lines = content.split("\n")
        i = 0

        while i < len(lines):
            match = timestamp_pattern.match(lines[i])
            if match:
                start_h, start_m, start_s, start_ms = match.groups()[:4]
                end_h, end_m, end_s, end_ms = match.groups()[4:]

                start_time = (
                    int(start_h) * 3600 + int(start_m) * 60 +
                    int(start_s) + int(start_ms) / 1000
                )
                end_time = (
                    int(end_h) * 3600 + int(end_m) * 60 +
                    int(end_s) + int(end_ms) / 1000
                )

                i += 1
                text_lines = []
                while i < len(lines) and lines[i].strip() and not timestamp_pattern.match(lines[i]):
                    text = re.sub(r"<[^>]+>", "", lines[i])
                    text_lines.append(text.strip())
                    i += 1

                full_text = " ".join(text_lines)
                word_list = full_text.split()

                if word_list:
                    duration = (end_time - start_time) / len(word_list)
                    for j, word_text in enumerate(word_list):
                        word_start = start_time + j * duration
                        word_end = word_start + duration
                        words.append(Word(
                            text=word_text,
                            start_time=word_start,
                            end_time=word_end,
                        ))
            else:
                i += 1

        return words

    @staticmethod
    def is_youtube_url(url: str) -> bool:
        """Check if URL is a valid YouTube URL.

        Args:
            url: URL to check

        Returns:
            True if valid YouTube URL
        """
        youtube_patterns = [
            r"(https?://)?(www\.)?youtube\.com/watch\?v=",
            r"(https?://)?(www\.)?youtu\.be/",
            r"(https?://)?(www\.)?youtube\.com/shorts/",
        ]

        return any(re.match(pattern, url) for pattern in youtube_patterns)
