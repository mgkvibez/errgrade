"""Grade one error message on the three questions a stuck person actually asks.

The vocabulary here is deliberately small and boring. A linter that claims to judge
prose is lying; a linter that can reliably tell "failed" from "failed to open
config.yaml: no such file" is not.

Nothing in this module parses Python. It takes a message string and returns a grade,
which is why the same grading can later be pointed at other languages.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Tuple

#: Messages that communicate nothing on their own. Compared case-folded with
#: surrounding punctuation and whitespace removed.
VAGUE = frozenset({
    "error", "errors", "an error", "an error occurred", "error occurred",
    "failed", "failure", "failed.", "it failed", "something failed",
    "invalid", "invalid input", "invalid request", "bad request",
    "unknown error", "unexpected error", "unexpected", "oops", "whoops",
    "problem", "a problem occurred", "not allowed", "not permitted",
    "something went wrong", "went wrong", "cannot proceed", "aborted",
    "unknown", "exception", "unable", "unable to proceed",
})

#: Words that place a failure somewhere: a file, a field, a table, a key.
LOCATORS = (
    "file", "path", "line", "field", "column", "key", "variable", "env",
    "environment", "table", "endpoint", "route", "header", "argument",
    "parameter", "config", "value", "record", "row", "migration", "schema",
)

#: Openers that tell the reader what to do next. Imperatives and pointers only.
ACTION_HINTS = (
    "use ", "try ", "check ", "set ", "run ", "see ", "install ", "pass ", "give ",
    "provide ", "ensure ", "add ", "remove ", "configure ", "specify ",
    "retry", "call ", "import ", "regenerate", "upgrade", "downgrade",
    "verify ", "read ", "instead", "prefix", "suffix", "must ", "should ",
    "requires ", "expected ", "supported ", "allowed", "consider ",
)

#: Naming the knob that is wrong ("run_id is required") locates the failure even with
#: no interpolated value, so the "where" axis has to credit it.
#: Naming the thing and saying something about it locates the failure: "tenant is
#: archived" tells the reader far more than "invalid input", with no value in it.
PARAM_HINT_RE = re.compile(
    r"\b[A-Za-z_][A-Za-z0-9_.]*\s+(?:is|are|was|were|must|cannot|can't|should"
    r"|has been|have been|does not|did not|expected)\b")

#: Listing the acceptable values doubles as a next step: the reader now knows what to pass.
VALUES_HINTS = ("one of", "allowed", "supported", "valid values", "choose from",
                "expected one of", "instead of")

#: A brace placeholder in a string that was never formatted reaches the user verbatim.
PLACEHOLDER_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_.\[\]'\"]*\}")

WORD_RE = re.compile(r"[A-Za-z][A-Za-z'_-]*")

WEIGHTS = {"what": 40, "where": 35, "next": 25}


def _normalize(text: str) -> str:
    """Case-fold and strip punctuation so "Error!" and "error" compare equal."""
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.casefold()).split())


@dataclass(frozen=True)
class Grade:
    """The verdict on one message, with the axes kept separate.

    ``missing`` names the axes that failed, so a report can say "no next step" rather
    than repeating the whole sentence.
    """

    message: str
    score: int
    letter: str
    what: bool
    where: bool
    next: bool
    missing: Tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "letter": self.letter,
            "has_what": self.what,
            "has_where": self.where,
            "has_next": self.next,
            "missing": list(self.missing),
        }


def _letter(score: int) -> str:
    if score >= 85:
        return "A"
    if score >= 70:
        return "B"
    if score >= 50:
        return "C"
    return "D"


def grade_message(message: str, *, interpolated: bool = False) -> Grade:
    """Grade a message.

    ``interpolated`` is True when the source interpolates a value into the string
    (f-string, ``.format``, ``%``). Plain prose cannot show us a value, so that signal
    has to come from the syntax tree rather than the text.
    """
    text = (message or "").strip()
    norm = _normalize(text)
    words = WORD_RE.findall(text)

    has_what = bool(norm) and norm not in VAGUE and len(words) >= 2
    names_a_knob = bool(PARAM_HINT_RE.search(text))
    lists_values = any(v in norm for v in VALUES_HINTS)

    has_where = interpolated or names_a_knob or lists_values or any(loc in norm for loc in LOCATORS)
    has_next = lists_values or any(hint in (" " + norm + " ") for hint in ACTION_HINTS)

    score = (
        WEIGHTS["what"] * int(has_what)
        + WEIGHTS["where"] * int(has_where)
        + WEIGHTS["next"] * int(has_next)
    )
    missing = tuple(
        axis for axis, ok in (("what", has_what), ("where", has_where), ("next", has_next))
        if not ok
    )
    return Grade(text, score, _letter(score), has_what, has_where, has_next, missing)
