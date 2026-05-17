from src.alerts import (
    OpenIssue,
    Decision,
    normalize_fingerprint,
    decide,
    age_absent_issues,
)
from src.analyser import Analysis, Usage


U = Usage(0, 0, 0)


def issue(fp: str = "missing-colon", msg: str = "Add a colon.") -> Analysis:
    return Analysis(issue_present=True, type="error", message=msg, fingerprint=fp, usage=U)


def no_issue() -> Analysis:
    return Analysis(issue_present=False, type=None, message=None, fingerprint=None, usage=U)


def test_normalize_fingerprint_collides_variants():
    a = normalize_fingerprint("Missing-Colon-For-Loop.")
    b = normalize_fingerprint("missing colon for loop")
    c = normalize_fingerprint("  MISSING-COLON-FOR-LOOP  ")
    assert a == b == c


def test_new_issue_returns_send_message_and_update_fn():
    state: dict = {}
    a = issue()
    d = decide(a, state, now=100.0, repeat_after_seconds=360)
    assert d.send_message == "Add a colon."
    assert d.update_fn is not None
    new_state = d.update_fn(state)
    assert "missing colon" in new_state  # normalized key
    oi = new_state["missing colon"]
    assert oi.message == "Add a colon."
    assert oi.last_alerted_at == 100.0
    assert oi.cycles_absent == 0


def test_persistent_issue_within_window_stays_silent():
    state: dict = {}
    first = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    state = first.update_fn(state)
    second = decide(issue(), state, now=200.0, repeat_after_seconds=360)
    assert second.send_message is None
    state = second.update_fn(state) if second.update_fn else state
    assert state["missing colon"].cycles_absent == 0


def test_persistent_issue_after_window_resurfaces_with_still_prefix():
    state: dict = {}
    first = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    state = first.update_fn(state)
    second = decide(issue(), state, now=500.0, repeat_after_seconds=360)
    assert second.send_message == "Still: Add a colon."
    state = second.update_fn(state)
    assert state["missing colon"].last_alerted_at == 500.0


def test_issue_ages_out_after_threshold():
    state: dict = {}
    first = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    state = first.update_fn(state)
    state = age_absent_issues(state, reported_fingerprint=None, resolve_after_absent_cycles=1)
    assert "missing colon" not in state


def test_recurring_issue_treated_as_new():
    state: dict = {}
    state = decide(issue(), state, now=100.0, repeat_after_seconds=360).update_fn(state)
    state = age_absent_issues(state, reported_fingerprint=None, resolve_after_absent_cycles=1)
    assert state == {}
    third = decide(issue(), state, now=500.0, repeat_after_seconds=360)
    assert third.send_message == "Add a colon."  # not "Still:"


def test_age_resets_for_reported_issue():
    state: dict = {}
    state = decide(issue(), state, now=100.0, repeat_after_seconds=360).update_fn(state)
    state = age_absent_issues(state, reported_fingerprint="missing-colon", resolve_after_absent_cycles=1)
    assert "missing colon" in state
    assert state["missing colon"].cycles_absent == 0


def test_state_unchanged_if_update_fn_not_called():
    """If notifier fails between decide() and apply, state must stay 'new'."""
    state: dict = {}
    d = decide(issue(), state, now=100.0, repeat_after_seconds=360)
    assert d.send_message == "Add a colon."
    # Intentionally do NOT call d.update_fn
    d2 = decide(issue(), state, now=200.0, repeat_after_seconds=360)
    assert d2.send_message == "Add a colon."  # treated as new, not "Still:"
