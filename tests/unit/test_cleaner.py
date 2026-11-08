"""Unit tests for text cleaner and normalizer."""

from app.ingestion.cleaner import TextCleaner


def test_cleaner_curly_quotes_and_dashes():
    """Verify typographic quotes and dashes are normalized to standard ASCII."""
    raw = "The “Remote Work” policy’s terms—effective immediately–apply."
    cleaned = TextCleaner.clean(raw)
    assert cleaned == 'The "Remote Work" policy\'s terms--effective immediately-apply.'


def test_cleaner_collapses_excessive_whitespace():
    """Verify redundant spaces and blank lines are collapsed."""
    raw = "Line 1 with    multiple    spaces.\n\n\n\n\nLine 2 after big gap."
    cleaned = TextCleaner.clean(raw)
    assert "Line 1 with multiple spaces." in cleaned
    assert "\n\nLine 2 after big gap." in cleaned
    assert "\n\n\n" not in cleaned  # 3+ newlines collapsed to 2


def test_cleaner_preserves_code_and_urls():
    """Verify URLs, code indentation, and technical syntax are strictly preserved."""
    raw = (
        "Check endpoint: https://api.enterprise.internal/v1/auth?param=1&retry=true\n\n"
        "Config snippet:\n"
        "    DATABASE_URL=postgresql://user:pass@localhost:5432/db\n"
        "    TIMEOUT=30"
    )
    cleaned = TextCleaner.clean(raw)
    assert "https://api.enterprise.internal/v1/auth?param=1&retry=true" in cleaned
    assert "    DATABASE_URL=postgresql://user:pass@localhost:5432/db" in cleaned


def test_cleaner_preserves_markdown_tables():
    """Verify markdown table pipes and headers remain intact."""
    raw = (
        "| Service | Status | Latency |\n"
        "| --- | --- | --- |\n"
        "| API Gateway | Active | 12ms |"
    )
    cleaned = TextCleaner.clean(raw)
    assert "| Service | Status | Latency |" in cleaned
    assert "| API Gateway | Active | 12ms |" in cleaned

