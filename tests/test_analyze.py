"""Extraction: what counts as a raised message, and what must be ignored."""

import pytest

from errgrade.analyze import analyze_files, analyze_source


def rules(src):
    return [(f.rule, f.line, f.grade.letter) for f in analyze_source(src)]


def test_vague_raise_is_flagged_with_its_line():
    src = 'import os\n\n\ndef go():\n    raise ValueError("failed")\n'
    found = rules(src)
    assert found == [("vague-error", 5, "D")]


def test_a_specific_raise_with_a_value_is_only_missing_a_next_step():
    src = 'raise UnknownUser(f"no user {uid} in tenant")'
    assert rules(src) == [("no-next-step", 1, "B")]


def test_one_primary_verdict_per_message():
    """A vague message must not also report no-context and no-next-step."""
    assert len(analyze_source('raise ValueError("error")')) == 1


def test_a_format_placeholder_that_is_never_formatted_is_high():
    src = 'raise KeyError("missing {name}")'
    found = analyze_source(src)
    assert [f.rule for f in found] == ["literal-placeholder"]
    assert found[0].severity == "high"


@pytest.mark.parametrize("src", [
    'raise KeyError("missing {}".format(name))',
    'raise KeyError(f"missing {name}")',
    'raise KeyError("missing %s" % name)',
])
def test_formatted_placeholders_are_not_flagged_as_literal(src):
    assert "literal-placeholder" not in [f.rule for f in analyze_source(src)]


@pytest.mark.parametrize("src", [
    "raise RuntimeError()",
    "raise ValueError('')",
    "raise MyError",
    'raise MyError from cause',
])
def test_messages_that_cannot_be_read_are_skipped_or_reported_once(src):
    found = analyze_source(src)
    assert len(found) <= 1
    if found:
        assert found[0].rule in ("bare-exception", "vague-error")


def test_raise_written_inside_a_string_is_not_a_raise():
    src = 'SNIPPET = "raise ValueError(\'failed\')"\n'
    assert analyze_source(src) == []


def test_a_docstring_mentioning_raise_produces_nothing():
    src = 'def f():\n    """Raises ValueError when the key is missing."""\n    return 1\n'
    assert analyze_source(src) == []


def test_unparseable_source_is_skipped_not_fatal():
    assert analyze_source("def broken(:\n") == []


def test_where_from_concatenation_counts_as_context():
    src = 'raise LookupError("cannot load " + path)'
    assert [f.rule for f in analyze_source(src)] == ["no-next-step"]


def test_tests_are_excluded_by_default_and_included_on_request(tmp_path):
    (tmp_path / "app.py").write_text('raise ValueError("failed")\n')
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_app.py").write_text('raise ValueError("failed")\n')

    default = analyze_files([tmp_path])
    assert default.files == 1
    assert len(default.findings) == 1

    with_tests = analyze_files([tmp_path], include_tests=True)
    assert with_tests.files == 2
    assert len(with_tests.findings) == 2


def test_report_counts_messages_and_subpar_below_c(tmp_path):
    (tmp_path / "m.py").write_text(
        'raise ValueError("failed")\n'
        'raise ValueError("config file is missing")\n'
        'raise ValueError("expected an int for field x: pass ?x=2 instead")\n'
    )
    rep = analyze_files([tmp_path])
    assert rep.graded == 3
    assert rep.files == 1
    assert rep.below_c == 1          # only the vague one grades below C


def test_findings_are_sorted_high_first_then_by_position(tmp_path):
    (tmp_path / "b.py").write_text('raise ValueError("error")\n')
    (tmp_path / "a.py").write_text('raise ValueError("config file is missing")\n')
    rep = analyze_files([tmp_path])
    first = rep.sorted_findings()[0]
    assert first.severity == "high"
    assert first.path.endswith("b.py")


def test_a_frameworks_keyword_message_is_graded_not_called_bare():
    """HTTPException(status_code=401, detail=...) carries its text in a keyword."""
    src = 'raise HTTPException(status_code=401, detail="invalid signature for key sk_live")'
    found = analyze_source(src)
    assert [f.rule for f in found] == ["no-next-step"]
    assert found[0].message == "invalid signature for key sk_live"


def test_a_raise_with_keywords_but_no_readable_text_is_skipped():
    """status_code=500 alone is unreadable, so guessing at it would be inventing."""
    assert analyze_source("raise HTTPException(status_code=500)") == []


def test_the_inline_pragma_suppresses_only_its_own_line():
    src = ('raise ValueError("failed")  # errgrade: ignore\n'
           'raise ValueError("failed")\n')
    found = analyze_source(src)
    assert len(found) == 1
    assert found[0].line == 2


def test_build_artifacts_are_not_graded(tmp_path):
    build = tmp_path / "build" / "lib" / "pkg"
    build.mkdir(parents=True)
    (build / "mod.py").write_text('raise ValueError("failed")\n')
    (tmp_path / "real.py").write_text('raise ValueError("failed")\n')
    rep = analyze_files([tmp_path], include_tests=True)
    assert rep.files == 1
    # only the real file is graded; note tmp_path itself can contain "build" in its name
    assert {f.path.split("/")[-1] for f in rep.findings} == {"real.py"}


def test_a_constraint_statement_is_a_complete_message():
    """Naming the knob and stating the constraint answers what, where and next."""
    found = analyze_source('raise ValueError("timeout must be positive")')
    assert found == []


@pytest.mark.parametrize("message", [
    "run_id is duplicated",
    "tenant is archived",
    "timeout must be positive",
    "config file is missing",
])
def test_naming_the_subject_is_context_even_with_no_value_and_no_guidance(message):
    """They answer what and where, so at worst they get the informational low finding."""
    found = analyze_source("raise ValueError(%r)" % message)
    assert all(f.severity == "low" for f in found), [(f.rule, f.severity) for f in found]


def test_a_bare_category_with_no_subject_is_still_a_finding():
    found = analyze_source('raise ValueError("invalid input")')
    assert [f.rule for f in found] == ["vague-error"]
