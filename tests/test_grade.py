"""Grading the messages themselves: the axes, the weights, the letters."""

import pytest

from errgrade.grade import grade_message


def test_a_vague_message_scores_zero_and_grades_d():
    g = grade_message("failed")
    assert g.score == 0
    assert g.letter == "D"
    assert g.missing == ("what", "where", "next")


@pytest.mark.parametrize("text", ["Error", "an error occurred", "Something went wrong!",
                                  "invalid input", "  OOPS  ", "unexpected error"])
def test_known_filler_is_never_credited_with_saying_what(text):
    assert grade_message(text).what is False


def test_a_specific_message_says_what_even_without_a_value():
    g = grade_message("config file is missing")
    assert g.what is True
    assert g.where is True          # "file" is a locator
    assert g.next is False


def test_interpolation_counts_as_saying_where():
    plain = grade_message("unknown user")
    interpolated = grade_message("unknown user", interpolated=True)
    assert plain.where is False
    assert interpolated.where is True
    assert interpolated.score > plain.score


def test_a_next_step_is_detected_from_an_imperative():
    g = grade_message("Set the API_KEY environment variable")
    assert g.next is True
    assert g.where is True


def test_a_good_message_grades_a():
    g = grade_message(
        "expected an int for field 'page', got a string: pass ?page=2 instead",
        interpolated=True,
    )
    assert g.letter == "A"
    assert g.missing == ()


def test_letters_follow_the_documented_thresholds():
    assert grade_message("x y", interpolated=False).letter in ("B", "C", "D")
    # what only = 40, what+where = 75, all three = 100
    assert grade_message("config file is missing").score == 75
    assert grade_message("config file is missing, use --config").score == 100


def test_empty_message_is_graded_rather_than_crashing():
    g = grade_message("")
    assert g.letter == "D"
    assert g.missing == ("what", "where", "next")
