from src.context import SessionContext


def test_empty_context_renders_empty_string():
    ctx = SessionContext()
    assert ctx.to_prompt_text() == ""
    assert len(ctx) == 0


def test_add_single_observation_appears_in_prompt():
    ctx = SessionContext()
    ctx.add(["Level 1 requires Add and Delete methods."])
    text = ctx.to_prompt_text()
    assert "Level 1 requires Add and Delete methods." in text
    assert text.startswith("Context from earlier in this lesson")
    assert len(ctx) == 1


def test_observations_are_deduplicated():
    ctx = SessionContext()
    ctx.add(["Files: a.cpp, b.cpp"])
    ctx.add(["Files: a.cpp, b.cpp"])
    ctx.add(["Files: a.cpp, b.cpp"])
    assert len(ctx) == 1


def test_empty_and_whitespace_observations_are_skipped():
    ctx = SessionContext()
    ctx.add(["", "   ", "real fact", "\t\n", "another real fact"])
    assert len(ctx) == 2
    assert ctx.observations == ["real fact", "another real fact"]


def test_non_string_observations_are_skipped():
    ctx = SessionContext()
    ctx.add(["good", 42, None, ["bad"], "also good"])  # type: ignore[list-item]
    assert ctx.observations == ["good", "also good"]


def test_fifo_eviction_when_cap_exceeded():
    ctx = SessionContext(max_observations=3)
    ctx.add(["a", "b", "c"])
    assert ctx.observations == ["a", "b", "c"]
    ctx.add(["d"])
    assert ctx.observations == ["b", "c", "d"]
    ctx.add(["e", "f"])
    assert ctx.observations == ["d", "e", "f"]


def test_observations_strip_leading_trailing_whitespace():
    ctx = SessionContext()
    ctx.add(["  with leading/trailing  "])
    assert ctx.observations == ["with leading/trailing"]


def test_to_prompt_text_lists_observations_as_bullets():
    ctx = SessionContext()
    ctx.add(["First fact", "Second fact"])
    text = ctx.to_prompt_text()
    assert "- First fact" in text
    assert "- Second fact" in text
    lines = text.split("\n")
    assert lines[1] == "- First fact"
    assert lines[2] == "- Second fact"
