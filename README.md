<p align="center">
  <img src="assets/logo.svg" alt="reelpipe logo" width="280">
</p>

<p align="center">
  <strong>CLI tool to extract viral short-form clips from long-form videos with AI-powered selection and karaoke-style captions.</strong>
</p>

<p align="center">
  <a href="#installation">Installation</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#cli-options">CLI Options</a> •
  <a href="#troubleshooting">Troubleshooting</a>
</p>

---

## Features

- **AI-Powered Clip Selection**: Uses Claude code or gemini cli to identify the most viral-worthy moments
- **Whisper Transcription**: Word-level timestamps for precise caption synchronization
- **Karaoke-Style Captions**: Highlighted word-by-word captions burned into video
- **Silence Removal**: Automatically removes dead air for tighter clips
- **9:16 Vertical Output**: Center-cropped for Reels/Shorts format
- **YouTube Support**: Download and process YouTube videos directly
- **Arabic/RTL Support**: Full support for Arabic and other RTL languages

## Installation

### Prerequisites

- Python 3.11+
- FFmpeg (with libfribidi, libharfbuzz, libass support)

```bash
# Ubuntu/Debian
sudo apt install ffmpeg

# macOS
brew install ffmpeg

# Windows - Download from https://ffmpeg.org/download.html
```

### Install reelpipe

```bash
# Clone the repository
git clone https://github.com/taham8875/reelpipe.git
cd reelpipe

# Install with pip
pip install -e .
```

### AI Backend Setup

reelpipe uses AI to identify viral-worthy moments. You can use either Claude or Gemini:

**Option 1: Claude CLI (default)**

```bash
# Install Claude CLI: https://docs.anthropic.com/en/docs/claude-cli
claude --version
```

**Option 2: Gemini CLI**

```bash
# Install Gemini CLI: https://github.com/google-gemini/gemini-cli
gemini --version

# Use with reelpipe
reelpipe --ai-backend gemini video.mp4
```

## Quick Start

### Process a Local Video

```bash
reelpipe video.mp4
```

This will:

1. Transcribe the video using Whisper (medium model)
2. Analyze transcript for viral-worthy moments using AI
3. Extract up to 10 clips (15-120 seconds each)
4. Remove silence from clips
5. Burn karaoke-style captions
6. Output to `./output/` directory

### Process a YouTube Video

```bash
reelpipe "https://www.youtube.com/watch?v=VIDEO_ID"
```

### Customize Output

```bash
# Generate 3 clips to a specific folder
reelpipe -n 3 -o ./my_clips video.mp4

# Use faster (but less accurate) transcription
reelpipe -m small video.mp4

# Preview suggestions before processing
reelpipe -p video.mp4

# For streamers (webcam in bottom-right corner)
reelpipe --crop-position right video.mp4

# For podcasts (speaker on left side)
reelpipe --crop-position left video.mp4

# Use Gemini instead of Claude
reelpipe --ai-backend gemini video.mp4

# Captions at top of video
reelpipe --caption-position top video.mp4
```

## CLI Options

### Output Options

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--output-dir` | `-o` | `./output` | Output directory for clips |
| `--num-clips` | `-n` | `10` | Number of clips to generate (1-20) |

### Duration Options

| Option | Default | Description |
|--------|---------|-------------|
| `--min-duration` | `15.0` | Minimum clip duration (seconds) |
| `--max-duration` | `120.0` | Maximum clip duration (seconds) |

### AI Options

| Option | Default | Description |
|--------|---------|-------------|
| `--ai-backend` | `claude` | AI backend: `claude` or `gemini` |
| `--ai-model` | auto | Model name (e.g., `gemini-2.5-pro`) |

### Transcription Options

| Option | Short | Default | Description |
|--------|-------|---------|-------------|
| `--whisper-model` | `-m` | `medium` | Model: tiny/base/small/medium/large |
| `--language` | `-l` | auto | Force language code (e.g., "en", "ar") |

### Silence Removal Options

| Option | Default | Description |
|--------|---------|-------------|
| `--no-silence-removal` | False | Disable silence removal |
| `--silence-threshold` | `-30.0` | Silence threshold in dB |
| `--silence-duration` | `0.5` | Minimum silence duration (seconds) |
| `--silence-padding` | `0.3` | Padding around speech (seconds) |

### Video Options

| Option | Default | Description |
|--------|---------|-------------|
| `--crop-position` | `center` | Horizontal crop: `left`, `center`, `right` |

### Caption Options

| Option | Default | Description |
|--------|---------|-------------|
| `--no-captions` | False | Disable caption burning |
| `--caption-highlight` | `#FFFF00` | Highlighted word color |
| `--caption-context` | `#888888` | Context words color |
| `--caption-size` | `120` | Caption font size (pixels) |
| `--caption-position` | `center` | Vertical position: `top`, `center`, `bottom` |

### Mode Options

| Option | Short | Description |
|--------|-------|-------------|
| `--preview` | `-p` | Preview suggestions before processing |
| `--verbose` | `-v` | Enable verbose output |
| `--quiet` | `-q` | Minimal output (errors only) |
| `--json` | | Output results as JSON |

## Output Structure

```
output/
├── clip_001.mp4    # First viral clip (9:16 vertical)
├── clip_002.mp4    # Second clip
├── clip_003.mp4    # ...
├── manifest.json   # Metadata about all clips
└── transcript.json # Full word-level transcript
```

## Configuration File

Create `~/.reelpipe.yaml` or `.reelpipe.yaml` for default settings:

```yaml
output_dir: ./clips
num_clips: 5
whisper_model: medium
silence_removal: true
caption_highlight_color: "#FFFF00"
caption_context_color: "#888888"
```

## Environment Variables

| Variable | Description |
|----------|-------------|
| `REELPIPE_OUTPUT_DIR` | Default output directory |
| `REELPIPE_WHISPER_MODEL` | Default Whisper model |

## Troubleshooting

### FFmpeg Not Found

Ensure FFmpeg is installed and in your PATH:

```bash
ffmpeg -version
```

### Arabic Text Rendering Issues

Ensure FFmpeg was compiled with libfribidi:

```bash
ffmpeg -filters | grep drawtext
# Should show "text_shaping" option
```

### Out of Memory (Whisper)

Use a smaller model:

```bash
reelpipe -m small video.mp4
# Or for very limited resources:
reelpipe -m tiny video.mp4
```

### No Clips Identified

This happens when:

- Video has no speech (music only)
- Video is too short (< 15 seconds)
- Transcription failed

Use verbose mode to debug:

```bash
reelpipe -v video.mp4
```

## License

MIT
