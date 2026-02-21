"""Tests for the matching engine scoring."""

from probate_engine.matching.engine import score_match


class TestScoreMatch:
    def test_exact_match(self):
        score = score_match("ROBERT SMITH", "ROBERT SMITH")
        assert score == 100.0

    def test_word_order(self):
        score = score_match("ROBERT SMITH", "SMITH ROBERT")
        assert score >= 95  # token_sort_ratio handles this

    def test_middle_name_difference(self):
        score = score_match("ROBERT SMITH", "ROBERT JAMES SMITH")
        assert score >= 85  # token_set_ratio handles extra tokens

    def test_completely_different(self):
        score = score_match("ROBERT SMITH", "MARIA GONZALEZ")
        assert score < 50

    def test_partial_last_name(self):
        score = score_match("SMITH", "ROBERT SMITH")
        assert score >= 80  # partial_ratio handles substrings

    def test_similar_but_different(self):
        score = score_match("ROBERT SMITH", "ROBERT SMYTH")
        assert 70 <= score <= 95  # Close but not exact
