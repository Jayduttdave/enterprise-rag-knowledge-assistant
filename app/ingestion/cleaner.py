"""Deterministic text cleaning and normalization for extracted document content."""

import re
import unicodedata


class TextCleaner:
    """Cleans document text while strictly preserving technical semantics, code, and markdown."""

    # Map curly smart quotes and typographic dashes to ASCII standard equivalents
    UNICODE_REPLACEMENTS = {
        "\u2018": "'",   # Left single quote
        "\u2019": "'",   # Right single quote
        "\u201c": '"',   # Left double quote
        "\u201d": '"',   # Right double quote
        "\u2013": "-",   # En dash
        "\u2014": "--",  # Em dash
        "\u2026": "...", # Ellipsis
        "\u00a0": " ",   # Non-breaking space
        "\u200b": "",    # Zero-width space
        "\x0c": "\n",    # Form feed (PDF page breaks)
    }

    @classmethod
    def clean(cls, text: str) -> str:
        """Apply deterministic cleaning pipeline to text string."""
        if not text:
            return ""

        # 1. Normalize unicode characters (NFKC handles composite glyphs)
        cleaned = unicodedata.normalize("NFKC", text)

        # 2. Apply explicit typographic symbol replacements
        for original, replacement in cls.UNICODE_REPLACEMENTS.items():
            cleaned = cleaned.replace(original, replacement)

        # 3. Standardize all line breaks to \n (handle CRLF and classic Mac CR)
        cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")

        # 4. Remove unprintable ASCII control characters except \n and \t
        cleaned = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "", cleaned)

        # 5. Normalize whitespace within lines:
        # Replace multiple spaces or tabs with a single space, but preserve line structure
        lines = cleaned.split("\n")
        normalized_lines = []
        for line in lines:
            # Strip trailing space on each line
            trimmed = line.rstrip()
            # Collapse multiple inline spaces, unless line appears to be an indented code block
            if trimmed.startswith("    ") or trimmed.startswith("\t"):
                # Preserve indentation for code blocks
                normalized_lines.append(trimmed)
            else:
                collapsed = re.sub(r"[ \t]+", " ", trimmed)
                normalized_lines.append(collapsed)

        cleaned = "\n".join(normalized_lines)

        # 6. Collapse excessive consecutive blank lines (3+ newlines to 2 newlines)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)

        # 7. Strip leading and trailing whitespace from the full text block
        return cleaned.strip()

