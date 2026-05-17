from src.notifier import _scrub_token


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
