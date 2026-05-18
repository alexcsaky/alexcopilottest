from src.notifier import _scrub_token, _truncate, _MAX_MESSAGE_LENGTH


def test_scrub_token_replaces_bot_url_token():
    leaked = "ConnectionError: HTTPSConnectionPool(host='api.telegram.org'): Max retries exceeded with url: /bot123456789:ABCdef-XYZ_qwerty/sendMessage (...)"
    scrubbed = _scrub_token(leaked)
    assert "123456789" not in scrubbed
    assert "ABCdef-XYZ_qwerty" not in scrubbed
    assert "bot<REDACTED>" in scrubbed


def test_scrub_token_no_op_when_token_absent():
    s = "telegram 502: Bad Gateway"
    assert _scrub_token(s) == s


def test_scrub_token_handles_multiple_occurrences():
    s = "url: /bot123:abc/sendMessage retry url: /bot456:def/sendMessage"
    out = _scrub_token(s)
    assert "123" not in out
    assert "456" not in out
    assert out.count("bot<REDACTED>") == 2


def test_truncate_passes_through_short_messages():
    short = "Add `import statistics` at the top."
    assert _truncate(short) == short


def test_truncate_caps_overlong_messages_with_marker():
    long = "x" * 6000
    result = _truncate(long)
    assert len(result) <= _MAX_MESSAGE_LENGTH
    assert result.endswith("[truncated]")


def test_truncate_boundary_at_exact_limit():
    at_limit = "y" * _MAX_MESSAGE_LENGTH
    assert _truncate(at_limit) == at_limit
    one_over = "y" * (_MAX_MESSAGE_LENGTH + 1)
    assert _truncate(one_over) != one_over
    assert len(_truncate(one_over)) <= _MAX_MESSAGE_LENGTH
