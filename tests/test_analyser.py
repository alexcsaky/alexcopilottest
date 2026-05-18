from src.analyser import _parse_response, Analysis, Usage


DUMMY_USAGE = Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0)


def test_clean_json_parses():
    raw = '{"issue_present": true, "type": "error", "message": "Add a colon.", "fingerprint": "missing-colon"}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is True
    assert a.type == "error"
    assert a.message == "Add a colon."
    assert a.fingerprint == "missing-colon"


def test_fenced_json_is_stripped_and_parsed():
    raw = '```json\n{"issue_present": false, "type": null, "message": null, "fingerprint": null}\n```'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is False
    assert a.type is None


def test_missing_fields_returns_no_issue():
    raw = '{"issue_present": true}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is False


def test_wrong_type_returns_no_issue():
    raw = '{"issue_present": "yes", "type": "error", "message": "x", "fingerprint": "y"}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.issue_present is False


def test_empty_string_returns_no_issue():
    a = _parse_response("", DUMMY_USAGE)
    assert a.issue_present is False


def test_context_observations_parse_when_present():
    raw = '{"issue_present": false, "type": null, "message": null, "fingerprint": null, "context_observations": ["Level 1 needs Add and Delete.", "Files: a.cpp, b.cpp"]}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.context_observations == (
        "Level 1 needs Add and Delete.",
        "Files: a.cpp, b.cpp",
    )


def test_context_observations_default_to_empty_when_missing():
    raw = '{"issue_present": false, "type": null, "message": null, "fingerprint": null}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.context_observations == ()


def test_context_observations_filter_non_string_and_whitespace():
    raw = '{"issue_present": true, "type": "error", "message": "Add colon.", "fingerprint": "missing-colon", "context_observations": ["fact 1", "", 42, "   ", "fact 2"]}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.context_observations == ("fact 1", "fact 2")
    assert a.issue_present is True
    assert a.message == "Add colon."


def test_context_observations_wrong_type_degrades_to_empty():
    raw = '{"issue_present": false, "type": null, "message": null, "fingerprint": null, "context_observations": "not a list"}'
    a = _parse_response(raw, DUMMY_USAGE)
    assert a.context_observations == ()
