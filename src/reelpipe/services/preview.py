"""Interactive preview and selection service."""

import click
from rich.console import Console
from rich.table import Table

from reelpipe.models.clip import ClipSuggestion
from reelpipe.utils.progress import format_duration


console = Console()


class PreviewManager:
    """Manage interactive preview and selection of clip suggestions."""

    def __init__(self):
        """Initialize preview manager."""
        pass

    def display_suggestions(self, suggestions: list[ClipSuggestion]) -> None:
        """Display suggestions in a formatted table.

        Args:
            suggestions: List of clip suggestions to display
        """
        table = Table(title="Clip Suggestions", show_header=True, header_style="bold cyan")

        table.add_column("#", style="dim", width=3)
        table.add_column("Start", width=8)
        table.add_column("End", width=8)
        table.add_column("Duration", width=8)
        table.add_column("Hook", width=40)
        table.add_column("Confidence", width=10)
        table.add_column("Status", width=10)

        for i, suggestion in enumerate(suggestions, 1):
            start_str = self._format_timestamp(suggestion.start_time)
            end_str = self._format_timestamp(suggestion.end_time)
            duration_str = format_duration(suggestion.duration)

            hook = suggestion.hook_text or suggestion.transcript_excerpt[:40]
            if len(hook) > 40:
                hook = hook[:37] + "..."

            confidence_pct = f"{suggestion.confidence * 100:.0f}%"

            status_style = {
                "suggested": "yellow",
                "approved": "green",
                "rejected": "red",
                "modified": "blue",
            }.get(suggestion.status.value, "white")

            table.add_row(
                str(i),
                start_str,
                end_str,
                duration_str,
                f'"{hook}"',
                confidence_pct,
                f"[{status_style}]{suggestion.status.value}[/{status_style}]",
            )

        console.print()
        console.print(table)
        console.print()

    def _format_timestamp(self, seconds: float) -> str:
        """Format seconds to MM:SS timestamp."""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def show_and_select(self, suggestions: list[ClipSuggestion]) -> bool:
        """Show suggestions and let user select/modify.

        Args:
            suggestions: List of suggestions to review

        Returns:
            True if user approved, False if cancelled
        """
        self.display_suggestions(suggestions)

        while True:
            console.print("[bold]Options:[/bold]")
            console.print("  [A]pprove all - Process all suggested clips")
            console.print("  [S]elect - Choose specific clips to process")
            console.print("  [M]odify - Change clip timestamps")
            console.print("  [Q]uit - Cancel processing")
            console.print()

            choice = click.prompt(
                "Your choice",
                type=click.Choice(["a", "s", "m", "q", "A", "S", "M", "Q"]),
                show_choices=False,
            ).lower()

            if choice == "a":
                for s in suggestions:
                    s.approve()
                return True

            elif choice == "s":
                self._interactive_select(suggestions)
                if any(s.status.value == "approved" for s in suggestions):
                    return True
                console.print("[yellow]No clips selected. Try again or quit.[/yellow]")

            elif choice == "m":
                self._interactive_modify(suggestions)
                self.display_suggestions(suggestions)

            elif choice == "q":
                return False

    def _interactive_select(self, suggestions: list[ClipSuggestion]) -> None:
        """Allow user to select specific clips.

        Args:
            suggestions: List of suggestions
        """
        console.print()
        console.print(
            "Enter clip numbers to include (comma-separated, e.g., '1,3,5'):"
        )

        selection = click.prompt("Clips to include", type=str)

        try:
            indices = [int(x.strip()) for x in selection.split(",")]
        except ValueError:
            console.print("[red]Invalid input. Please enter numbers separated by commas.[/red]")
            return

        for i, suggestion in enumerate(suggestions, 1):
            if i in indices:
                suggestion.approve()
            else:
                suggestion.reject()

        approved_count = sum(1 for s in suggestions if s.status.value == "approved")
        console.print(f"[green]{approved_count} clips selected for processing.[/green]")

    def _interactive_modify(self, suggestions: list[ClipSuggestion]) -> None:
        """Allow user to modify clip timestamps.

        Args:
            suggestions: List of suggestions
        """
        console.print()
        console.print("Enter clip number to modify:")

        try:
            clip_num = click.prompt("Clip number", type=int)
        except click.Abort:
            return

        if clip_num < 1 or clip_num > len(suggestions):
            console.print("[red]Invalid clip number.[/red]")
            return

        suggestion = suggestions[clip_num - 1]

        console.print(f"Current: {self._format_timestamp(suggestion.start_time)} - "
                     f"{self._format_timestamp(suggestion.end_time)}")

        console.print("Enter new timestamps (format: MM:SS or seconds)")

        try:
            new_start = click.prompt("New start time", type=str)
            new_end = click.prompt("New end time", type=str)

            start_secs = self._parse_timestamp(new_start)
            end_secs = self._parse_timestamp(new_end)

            suggestion.modify(start_secs, end_secs)
            console.print(f"[green]Clip {clip_num} modified.[/green]")

        except (ValueError, click.Abort) as e:
            console.print(f"[red]Invalid input: {e}[/red]")

    def _parse_timestamp(self, timestamp: str) -> float:
        """Parse timestamp string to seconds.

        Args:
            timestamp: Time string (MM:SS or seconds)

        Returns:
            Time in seconds
        """
        if ":" in timestamp:
            parts = timestamp.split(":")
            if len(parts) == 2:
                minutes, seconds = parts
                return int(minutes) * 60 + float(seconds)
            elif len(parts) == 3:
                hours, minutes, seconds = parts
                return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            else:
                raise ValueError(f"Invalid timestamp format: {timestamp}")
        else:
            return float(timestamp)
