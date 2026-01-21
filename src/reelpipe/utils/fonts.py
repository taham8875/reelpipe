"""Font handling utilities for caption rendering."""

import subprocess
from pathlib import Path


def get_system_fonts() -> list[str]:
    """Get list of available system fonts using fc-list.

    Returns:
        List of font family names
    """
    try:
        result = subprocess.run(
            ["fc-list", "--format", "%{family}\n"],
            capture_output=True,
            text=True,
            check=True,
        )
        fonts = set()
        for line in result.stdout.strip().split("\n"):
            if line:
                for font in line.split(","):
                    fonts.add(font.strip())
        return sorted(fonts)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []


def find_arabic_font() -> str | None:
    """Find a suitable font for Arabic text rendering.

    Returns:
        Font name or None if no suitable font found
    """
    arabic_fonts = [
        "Noto Sans Arabic",
        "Noto Naskh Arabic",
        "Amiri",
        "Scheherazade",
        "DejaVu Sans",
        "Arial",
        "Tahoma",
    ]

    system_fonts = get_system_fonts()

    for font in arabic_fonts:
        if font in system_fonts:
            return font

    for font in system_fonts:
        if "arabic" in font.lower() or "naskh" in font.lower():
            return font

    return None


def find_default_font() -> str:
    """Find a default font for caption rendering.

    Returns:
        Font name (defaults to 'sans-serif' if none found)
    """
    preferred_fonts = [
        "Noto Sans",
        "DejaVu Sans",
        "Arial",
        "Helvetica",
        "Liberation Sans",
    ]

    system_fonts = get_system_fonts()

    for font in preferred_fonts:
        if font in system_fonts:
            return font

    if system_fonts:
        return system_fonts[0]

    return "sans-serif"


def get_font_for_language(language: str) -> str:
    """Get appropriate font for a given language.

    Args:
        language: ISO 639-1 language code

    Returns:
        Font name suitable for the language
    """
    rtl_languages = {"ar", "he", "fa", "ur"}

    if language in rtl_languages:
        font = find_arabic_font()
        if font:
            return font

    return find_default_font()


def font_exists(font_name: str) -> bool:
    """Check if a specific font is available on the system.

    Args:
        font_name: Font family name to check

    Returns:
        True if font is available
    """
    return font_name in get_system_fonts()


def get_font_path(font_name: str) -> Path | None:
    """Get the file path for a font.

    Args:
        font_name: Font family name

    Returns:
        Path to font file or None if not found
    """
    try:
        result = subprocess.run(
            ["fc-match", "-f", "%{file}", font_name],
            capture_output=True,
            text=True,
            check=True,
        )
        path = result.stdout.strip()
        if path:
            return Path(path)
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass

    return None
