"""Tests for name normalization and matching."""

import pytest
from probate_engine.names import normalize_name, expand_nicknames


class TestNormalizeName:
    def test_basic_uppercase(self):
        assert normalize_name("John Smith") == "JOHN SMITH"

    def test_last_first_format(self):
        assert normalize_name("SMITH, JOHN ROBERT") == "JOHN ROBERT SMITH"

    def test_strip_suffix_jr(self):
        assert normalize_name("ROBERT SMITH JR") == "ROBERT SMITH"

    def test_strip_suffix_iii(self):
        assert normalize_name("JAMES WILSON III") == "JAMES WILSON"

    def test_strip_middle_initial(self):
        assert normalize_name("ROBERT J SMITH") == "ROBERT SMITH"

    def test_strip_punctuation(self):
        assert normalize_name("O'BRIEN, MARY-ANN") == "MARYANN OBRIEN"

    def test_empty_string(self):
        assert normalize_name("") == ""

    def test_complex_name(self):
        result = normalize_name("SMITH JR., ROBERT J.")
        assert result == "ROBERT SMITH"

    def test_whitespace_handling(self):
        assert normalize_name("  JOHN   SMITH  ") == "JOHN SMITH"


class TestExpandNicknames:
    def test_bob_to_robert(self):
        variants = expand_nicknames("BOB SMITH")
        assert "BOB SMITH" in variants
        assert "ROBERT SMITH" in variants

    def test_no_nickname(self):
        variants = expand_nicknames("JOHN SMITH")
        assert "JOHN SMITH" in variants

    def test_empty(self):
        variants = expand_nicknames("")
        assert variants == [""]

    def test_canonical_to_nickname(self):
        # ROBERT should also generate BOB, ROB, BOBBY variants
        variants = expand_nicknames("ROBERT SMITH")
        assert "ROBERT SMITH" in variants
        assert len(variants) >= 2  # At least ROBERT + one nickname
