"""AI-powered clip analysis service using CLI tools (Claude or Gemini)."""

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from uuid import UUID

from reelpipe.models import AIBackend, ClipSource
from reelpipe.models.clip import ClipSuggestion
from reelpipe.models.transcript import Transcript
from reelpipe.utils.progress import print_warning, print_info, progress_spinner


class AnalyzerError(Exception):
    """Raised when analysis fails."""

    pass


CLIP_SELECTION_PROMPT = """Analyze this transcript from a video and identify up to {num_clips} segments that would make valuable standalone clips for social media.

TRANSCRIPT:
{transcript}

PRIORITIES (in order of importance):
1. Complete, self-contained valuable information - the clip should deliver full context and meaning
2. Educational value - viewers should learn something useful
3. Clear beginning and natural ending - no mid-sentence cuts
4. Emotional resonance or insight that makes viewers think

GUIDELINES:
- Clips can be anywhere from 15 seconds to 2 minutes - use whatever length best captures the complete thought
- Longer clips are fine if they contain valuable, complete information
- Clips CAN overlap if different segments both have high value
- Focus on VALUE and COMPLETENESS over viral hooks
- Include as many valuable segments as you can find (up to {num_clips})

Return ONLY a JSON object (no markdown, no explanation), like this:
{{
  "clips": [
    {{
      "start_time": <float in seconds>,
      "end_time": <float in seconds>,
      "rationale": "<why this segment is valuable>",
      "hook_text": "<the opening line>",
      "confidence": <0.0-1.0>
    }}
  ]
}}

Rules:
- Ensure natural sentence boundaries
- Prioritize by educational/informational value
- Return as many clips as you find valuable (up to {num_clips})
- Output ONLY the JSON object, nothing else"""


class ClipAnalyzer:
    """AI-powered clip selection using Claude or Gemini CLI."""

    def __init__(
        self,
        output_dir: Path | None = None,
        backend: AIBackend = AIBackend.CLAUDE,
        model: str | None = None,
    ):
        """Initialize the analyzer.

        Args:
            output_dir: Directory to save debug logs (prompt/response)
            backend: AI backend to use (claude or gemini)
            model: Model name (e.g., 'gemini-2.5-pro'). Uses default if None.
        """
        self._cli_available = None
        self.output_dir = output_dir
        self.backend = backend
        self.model = model

    def _check_cli(self) -> bool:
        """Check if the selected CLI is available."""
        if self._cli_available is None:
            cli_name = self.backend.value
            self._cli_available = shutil.which(cli_name) is not None
        return self._cli_available

    def analyze(
        self,
        transcript: Transcript,
        num_clips: int = 5,
        min_duration: float = 15.0,
        max_duration: float = 60.0,
    ) -> list[ClipSuggestion]:
        """Analyze transcript and identify high-impact segments.

        Args:
            transcript: Transcript to analyze
            num_clips: Number of clips to identify
            min_duration: Minimum clip duration
            max_duration: Maximum clip duration

        Returns:
            List of ClipSuggestion objects
        """
        if not self._check_cli():
            print_warning(
                f"{self.backend.value} CLI not found, using fallback clip selection\n"
                "  Clips will be selected using uniform time-based splitting.\n"
                f"  Install {self.backend.value} CLI for AI-powered selection."
            )
            return self.fallback_uniform_splitting(
                transcript, num_clips, min_duration, max_duration
            )

        try:
            return self._analyze_with_ai_cli(
                transcript, num_clips, min_duration, max_duration
            )
        except Exception as e:
            print_warning(f"{self.backend.value} CLI error: {e}. Using fallback.")
            return self.fallback_uniform_splitting(
                transcript, num_clips, min_duration, max_duration
            )

    def _save_debug_log(self, prompt: str, response: str, success: bool) -> None:
        """Save prompt and response for debugging.

        Args:
            prompt: The prompt sent to AI
            response: The response from AI
            success: Whether the analysis succeeded
        """
        if not self.output_dir:
            return

        self.output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backend_name = self.backend.value

        # Save prompt
        prompt_file = self.output_dir / f"{backend_name}_prompt_{timestamp}.txt"
        with open(prompt_file, "w", encoding="utf-8") as f:
            f.write(f"Backend: {backend_name}\n")
            f.write(f"Model: {self.model or 'default'}\n")
            f.write("=" * 50 + "\n")
            f.write(prompt)

        # Save response
        response_file = self.output_dir / f"{backend_name}_response_{timestamp}.txt"
        with open(response_file, "w", encoding="utf-8") as f:
            f.write(f"Success: {success}\n")
            f.write(f"Backend: {backend_name}\n")
            f.write(f"Model: {self.model or 'default'}\n")
            f.write("=" * 50 + "\n")
            f.write(response)

        print_info(f"Debug logs saved: {prompt_file.name}, {response_file.name}")

    def _analyze_with_ai_cli(
        self,
        transcript: Transcript,
        num_clips: int,
        min_duration: float,
        max_duration: float,
    ) -> list[ClipSuggestion]:
        """Use AI CLI (Claude or Gemini) to analyze transcript."""
        transcript_text = self._format_transcript_for_analysis(transcript)

        prompt = CLIP_SELECTION_PROMPT.format(
            num_clips=num_clips,
            transcript=transcript_text,
        )

        backend_name = self.backend.value
        print_info(f"Using {backend_name} CLI for AI-powered clip selection...")

        # Build command based on backend
        if self.backend == AIBackend.CLAUDE:
            cmd = ["claude", "-p", "--output-format", "text"]
        else:  # GEMINI
            cmd = ["gemini", "--yolo"]
            if self.model:
                cmd.extend(["-m", self.model])

        with progress_spinner("Analyzing transcript for valuable segments..."):
            result = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                timeout=180,  # Longer timeout for Gemini
            )

        if result.returncode != 0:
            self._save_debug_log(prompt, result.stderr, success=False)
            raise AnalyzerError(f"{backend_name} CLI failed: {result.stderr}")

        response_text = result.stdout.strip()

        # Save debug log
        self._save_debug_log(prompt, response_text, success=True)

        # Extract JSON from response
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start == -1 or json_end == 0:
            raise AnalyzerError(f"Could not parse JSON from Claude response: {response_text[:200]}")

        data = json.loads(response_text[json_start:json_end])

        suggestions = []
        for clip_data in data.get("clips", []):
            start = float(clip_data["start_time"])
            end = float(clip_data["end_time"])

            # Skip clips outside duration bounds
            if end - start < min_duration or end - start > max_duration:
                continue

            excerpt = transcript.get_text_in_range(start, end)

            suggestions.append(ClipSuggestion(
                transcript_id=transcript.id,
                start_time=start,
                end_time=end,
                rationale=clip_data.get("rationale", ""),
                hook_text=clip_data.get("hook_text"),
                confidence=float(clip_data.get("confidence", 0.8)),
                transcript_excerpt=excerpt,
                source=ClipSource.AI,
            ))

        suggestions = self._validate_suggestions(
            suggestions, min_duration, max_duration, num_clips
        )

        return suggestions[:num_clips]

    def _format_transcript_for_analysis(self, transcript: Transcript) -> str:
        """Format transcript with timestamps for Claude analysis."""
        lines = []
        current_time = 0
        current_line = []

        for word in transcript.words:
            if word.start_time - current_time > 5 or len(current_line) > 15:
                if current_line:
                    time_str = f"[{current_time:.1f}s]"
                    lines.append(f"{time_str} {' '.join(current_line)}")
                current_line = [word.text]
                current_time = word.start_time
            else:
                current_line.append(word.text)

        if current_line:
            time_str = f"[{current_time:.1f}s]"
            lines.append(f"{time_str} {' '.join(current_line)}")

        return "\n".join(lines)

    def _validate_suggestions(
        self,
        suggestions: list[ClipSuggestion],
        min_duration: float,
        max_duration: float,
        num_clips: int,
    ) -> list[ClipSuggestion]:
        """Validate and filter suggestions."""
        valid = []
        for s in suggestions:
            # Allow flexible duration: 15s minimum, 2 minutes max
            duration = s.end_time - s.start_time
            if duration >= 15 and duration <= 120:
                valid.append(s)

        # Sort by confidence but keep all valid clips (allow overlaps)
        valid.sort(key=lambda x: x.confidence, reverse=True)
        return valid

    def fallback_uniform_splitting(
        self,
        transcript: Transcript,
        num_clips: int,
        min_duration: float,
        max_duration: float,
    ) -> list[ClipSuggestion]:
        """Fallback method: split transcript into uniform segments.

        Args:
            transcript: Transcript to split
            num_clips: Number of clips to generate
            min_duration: Minimum clip duration
            max_duration: Maximum clip duration

        Returns:
            List of uniformly-spaced ClipSuggestion objects
        """
        if not transcript.words:
            return []

        total_duration = transcript.duration
        target_duration = min(max_duration, max(min_duration, total_duration / num_clips))

        suggestions = []
        current_start = 0.0

        while current_start < total_duration and len(suggestions) < num_clips:
            current_end = current_start + target_duration

            if current_end > total_duration:
                current_end = total_duration
                if current_end - current_start < min_duration:
                    break

            # Try to end at a sentence boundary
            end_word = None
            for word in reversed(transcript.words):
                if word.end_time <= current_end + 1.0 and word.end_time >= current_start:
                    if word.text.rstrip().endswith((".", "!", "?", "،", "。")):
                        end_word = word
                        break

            if end_word:
                current_end = end_word.end_time

            excerpt = transcript.get_text_in_range(current_start, current_end)

            suggestions.append(ClipSuggestion(
                transcript_id=transcript.id,
                start_time=current_start,
                end_time=current_end,
                rationale="Uniformly-selected segment (AI unavailable)",
                hook_text=excerpt[:50] if excerpt else None,
                confidence=0.5,
                transcript_excerpt=excerpt,
                source=ClipSource.FALLBACK,
            ))

            current_start = current_end + 1.0

        return suggestions
