"""Configuration and defaults for reelpipe."""

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from reelpipe.models import AIBackend, CaptionPosition, CropPosition, WhisperModel


def _get_default_output_dir() -> Path:
    """Get default output directory from environment or default."""
    env_dir = os.environ.get("REELPIPE_OUTPUT_DIR")
    if env_dir:
        return Path(env_dir)
    return Path("./output")


def _get_default_whisper_model() -> WhisperModel:
    """Get default Whisper model from environment or default."""
    env_model = os.environ.get("REELPIPE_WHISPER_MODEL", "").lower()
    if env_model and env_model in [m.value for m in WhisperModel]:
        return WhisperModel(env_model)
    return WhisperModel.MEDIUM


@dataclass
class ProcessingConfig:
    """User-specified parameters controlling the pipeline execution."""

    # Input
    input_path: str

    # Output
    output_dir: Path = field(default_factory=lambda: Path("./output"))
    num_clips: int = 10  # More clips by default

    # Duration constraints (flexible - just for validation)
    min_duration: float = 15.0
    max_duration: float = 120.0  # Up to 2 minutes

    # Silence removal
    silence_removal: bool = True
    silence_threshold_db: float = -30.0
    silence_min_duration: float = 0.5
    silence_padding: float = 0.3

    # Transcription
    whisper_model: WhisperModel = WhisperModel.MEDIUM
    language: str | None = None  # None = auto-detect

    # AI Analysis
    ai_backend: AIBackend = AIBackend.CLAUDE
    ai_model: str | None = None  # None = use default model

    # Preview mode
    preview_mode: bool = False

    # Cropping
    crop_position: CropPosition = CropPosition.CENTER

    # Caption styling
    caption_highlight_color: str = "#FFFF00"
    caption_context_color: str = "#888888"
    caption_font_size: int = 120  # Large for vertical video readability
    caption_position: CaptionPosition = CaptionPosition.CENTER
    captions_enabled: bool = True

    # Output modes
    verbose: bool = False
    quiet: bool = False
    json_output: bool = False

    def __post_init__(self) -> None:
        """Validate configuration values."""
        self._validate()

    def _validate(self) -> None:
        """Validate all configuration parameters."""
        if not 1 <= self.num_clips <= 20:
            raise ValueError("num_clips must be between 1 and 20")

        if self.min_duration < 10:
            raise ValueError("min_duration must be at least 10 seconds")

        if self.max_duration <= self.min_duration:
            raise ValueError("max_duration must be greater than min_duration")

        if self.max_duration > 300:
            raise ValueError("max_duration cannot exceed 300 seconds (5 minutes)")

        if not -60 <= self.silence_threshold_db <= 0:
            raise ValueError("silence_threshold_db must be between -60 and 0")

        if not self._is_valid_hex_color(self.caption_highlight_color):
            raise ValueError(f"Invalid hex color: {self.caption_highlight_color}")

        if not self._is_valid_hex_color(self.caption_context_color):
            raise ValueError(f"Invalid hex color: {self.caption_context_color}")

        if self.caption_font_size < 10 or self.caption_font_size > 200:
            raise ValueError("caption_font_size must be between 10 and 200")

    @staticmethod
    def _is_valid_hex_color(color: str) -> bool:
        """Check if a string is a valid hex color."""
        if not color.startswith("#"):
            return False
        hex_part = color[1:]
        if len(hex_part) not in (3, 6):
            return False
        try:
            int(hex_part, 16)
            return True
        except ValueError:
            return False

    @property
    def is_youtube_url(self) -> bool:
        """Check if input is a YouTube URL."""
        lower = self.input_path.lower()
        return any(
            pattern in lower
            for pattern in ["youtube.com", "youtu.be", "http://", "https://"]
        )

    @classmethod
    def from_config_file(cls, config_path: Path, **overrides) -> "ProcessingConfig":
        """Load configuration from YAML file with overrides.

        Args:
            config_path: Path to YAML config file
            **overrides: Values to override from file

        Returns:
            ProcessingConfig instance
        """
        with open(config_path, "r") as f:
            file_config = yaml.safe_load(f) or {}

        if "whisper_model" in file_config:
            file_config["whisper_model"] = WhisperModel(file_config["whisper_model"])

        if "output_dir" in file_config:
            file_config["output_dir"] = Path(file_config["output_dir"])

        final_config = {**file_config, **overrides}
        return cls(**final_config)

    @classmethod
    def load_with_defaults(cls, input_path: str, **kwargs) -> "ProcessingConfig":
        """Load config with defaults from environment and config files.

        Priority: CLI args > Environment vars > Config file > Defaults

        Args:
            input_path: Input video path or URL
            **kwargs: CLI argument overrides

        Returns:
            ProcessingConfig instance
        """
        config_files = [
            Path.home() / ".reelpipe.yaml",
            Path(".reelpipe.yaml"),
        ]

        file_config = {}
        for config_path in config_files:
            if config_path.exists():
                try:
                    with open(config_path, "r") as f:
                        loaded = yaml.safe_load(f) or {}
                        file_config.update(loaded)
                except Exception:
                    pass

        if "output_dir" not in kwargs:
            env_dir = os.environ.get("REELPIPE_OUTPUT_DIR")
            if env_dir:
                kwargs["output_dir"] = Path(env_dir)
            elif "output_dir" in file_config:
                kwargs["output_dir"] = Path(file_config["output_dir"])

        if "whisper_model" not in kwargs:
            env_model = os.environ.get("REELPIPE_WHISPER_MODEL", "").lower()
            if env_model and env_model in [m.value for m in WhisperModel]:
                kwargs["whisper_model"] = WhisperModel(env_model)
            elif "whisper_model" in file_config:
                kwargs["whisper_model"] = WhisperModel(file_config["whisper_model"])

        return cls(input_path=input_path, **kwargs)
