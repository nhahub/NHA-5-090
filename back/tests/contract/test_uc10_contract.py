"""
UC-10 — Contract tests: architectural boundaries (REQ8).
"""
from tests.concierge.test_uc10_concierge import (
    HISTORIAN,
    MAP,
    FakeSpecialist,
    ask,
    build,
    events,
    historian_ok,
    req,
)

# Re-export `build` fixture so pytest discovers it in this module.
__all__ = ["build"]


@req("REQ8")
def test_specialist_to_specialist_call_is_rejected(build):
    baseline = ask(build())
    p = build(historian=FakeSpecialist(HISTORIAN, historian_ok(), tries_to_call=MAP))
    r = ask(p)

    assert events(r, "refused_call") == [f"{HISTORIAN}->{MAP}"]  # recorded in the trace
    assert p["map"].calls == 1                                    # only the Concierge called it
    assert (r.status, r.answer, r.citations) == (
        baseline.status, baseline.answer, baseline.citations)    # answer unchanged
