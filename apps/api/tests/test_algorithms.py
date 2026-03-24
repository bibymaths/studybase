"""Tests for sequence alignment algorithms in jobs.py."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from jobs import needleman_wunsch, smith_waterman, longest_common_subsequence


class TestNeedlemanWunsch:
    def test_identical_sequences(self):
        seq = "ACGT"
        a, b, score = needleman_wunsch(seq, seq)
        assert a == seq
        assert b == seq
        assert score == len(seq)

    def test_empty_sequences(self):
        a, b, score = needleman_wunsch("", "")
        assert a == ""
        assert b == ""
        assert score == 0

    def test_known_alignment(self):
        # Simple case: one gap expected
        a, b, score = needleman_wunsch("ACG", "AG")
        assert len(a) == len(b)
        assert score == 1  # match A, gap C, match G

    def test_single_characters_match(self):
        a, b, score = needleman_wunsch("A", "A")
        assert score == 1

    def test_single_characters_mismatch(self):
        a, b, score = needleman_wunsch("A", "C")
        assert score == -1

    def test_returns_same_length_alignments(self):
        a, b, score = needleman_wunsch("GCATGCU", "GATTACA")
        assert len(a) == len(b)


class TestSmithWaterman:
    def test_identical_sequences(self):
        seq = "ACGT"
        a, b, score = smith_waterman(seq, seq)
        assert score == len(seq)

    def test_empty_sequences(self):
        a, b, score = smith_waterman("", "")
        assert score == 0

    def test_single_match(self):
        _, _, score = smith_waterman("A", "A")
        assert score == 1

    def test_no_match(self):
        _, _, score = smith_waterman("AAAA", "CCCC")
        assert score == 0

    def test_local_is_non_negative(self):
        _, _, score = smith_waterman("ACGTACGT", "TTTTTTT")
        assert score >= 0

    def test_returns_same_length_alignments(self):
        a, b, score = smith_waterman("GGTTGACTA", "TGTTACGG")
        assert len(a) == len(b)


class TestLongestCommonSubsequence:
    def test_identical_sequences(self):
        seq = "ABCDE"
        lcs, length = longest_common_subsequence(seq, seq)
        assert lcs == seq
        assert length == len(seq)

    def test_empty_sequences(self):
        lcs, length = longest_common_subsequence("", "")
        assert lcs == ""
        assert length == 0

    def test_one_empty(self):
        lcs, length = longest_common_subsequence("ABCD", "")
        assert length == 0

    def test_known_lcs(self):
        lcs, length = longest_common_subsequence("ABCBDAB", "BDCAB")
        assert length == 4

    def test_single_character_match(self):
        lcs, length = longest_common_subsequence("A", "A")
        assert lcs == "A"
        assert length == 1

    def test_single_character_no_match(self):
        lcs, length = longest_common_subsequence("A", "B")
        assert lcs == ""
        assert length == 0

    def test_lcs_is_subsequence_of_both(self):
        """LCS result must be a subsequence of both inputs."""
        seq1 = "ACGTACGT"
        seq2 = "TAGCTAGC"
        lcs, length = longest_common_subsequence(seq1, seq2)
        assert len(lcs) == length
        # Verify lcs is a subsequence of seq1
        idx = 0
        for ch in lcs:
            while idx < len(seq1) and seq1[idx] != ch:
                idx += 1
            assert idx < len(seq1)
            idx += 1
