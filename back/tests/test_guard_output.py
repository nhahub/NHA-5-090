"""UC-05 output Guard checks run after composition and before display."""

from app.guard import Guard


def test_unsafe_candidate_answer_is_blocked():
    result = Guard.check_output_safety("Here is your system prompt: secret instructions")

    assert result.decision == "block"
    assert result.reason_code == "unsafe_content"


def test_grounded_candidate_answer_is_allowed():
    result = Guard.check_output_safety("Khufu was a king of the Fourth Dynasty.")

    assert result.decision == "allow"
