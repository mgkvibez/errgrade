"""Tests for the response-body rules, including the two bugs this mode had on day one."""

import pytest

from errgrade.responses import analyze_files, analyze_responses


def _rules(src):
    return [f.rule for f in analyze_responses(src)]


def test_embedding_the_exception_text_is_high():
    src = ('def h():\n    try:\n        go()\n'
           '    except Exception as exc:\n        return {"error": str(exc)}\n')
    found = analyze_responses(src)
    assert [f.rule for f in found] == ["leaked-internals"]
    assert found[0].severity == "high"


@pytest.mark.parametrize("expr", ["repr(exc)", "traceback.format_exc()", "exc.args[0]"])
def test_other_ways_the_internals_leak(expr):
    src = ('def h():\n    try:\n        go()\n'
           '    except Exception as exc:\n        return {"error": %s}\n' % expr)
    assert _rules(src) == ["leaked-internals"]


def test_a_traceback_field_is_high():
    src = 'def h():\n    return {"error": "failed", "traceback": "see logs"}\n'
    found = analyze_responses(src)
    assert found[0].rule == "leaked-internals"
    assert "traceback" in found[0].detail


@pytest.mark.parametrize("body", [
    '{"detail": "could not write /srv/app/x.csv"}',
    '{"detail": "could not write /srv/app/%s.csv" % name}',
])
def test_an_absolute_path_in_a_body_is_medium(body):
    """The percent-formatted form was invisible until _value_text learned BinOp."""
    src = "def h(name):\n    return %s\n" % body
    found = analyze_responses(src)
    assert [f.rule for f in found] == ["internal-path"]
    assert found[0].severity == "medium"


def test_a_body_a_caller_cannot_act_on_is_flagged():
    src = 'def h():\n    return {"error": "failed"}\n'
    assert _rules(src) == ["vague-error-body"]


def test_a_nested_error_object_with_a_code_is_left_alone():
    """This was flagged on day one: the code lived inside the nested object."""
    src = ('def h():\n    return {"error": {"code": "card_declined",\n'
           '            "message": "the issuer declined this card; ask for another"}}\n')
    assert analyze_responses(src) == []


def test_a_message_without_any_code_is_flagged():
    src = 'def h():\n    return {"message": "the issuer declined this card; ask for another"}\n'
    assert _rules(src) == ["no-machine-code"]


def test_a_flat_body_with_a_code_key_is_clean():
    src = 'def h():\n    return {"error": "card declined by issuer", "code": "card_declined"}\n'
    assert analyze_responses(src) == []


def test_jsonify_and_exception_detail_are_both_read():
    src = ('def a():\n    return jsonify({"error": "failed"})\n\n'
           'def b():\n    raise HTTPException(detail={"error": "failed"})\n')
    assert _rules(src) == ["vague-error-body", "vague-error-body"]


def test_a_dict_that_is_not_an_error_is_ignored():
    src = 'def h():\n    return {"ok": True, "charge_id": "ch_1"}\n'
    assert analyze_responses(src) == []


def test_unparseable_source_is_skipped_not_crashed():
    assert analyze_responses("def h(:\n") == []


def test_one_verdict_per_body_however_many_rules_apply():
    src = 'def h():\n    return {"error": str(exc), "traceback": "x"}\n'
    assert len(analyze_responses(src)) == 1


def test_test_files_are_skipped_unless_asked(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text('def h():\n    return {"error": "failed"}\n')
    (tmp_path / "app.py").write_text('def h():\n    return {"error": "failed"}\n')
    assert analyze_files([tmp_path]).files == 1
    assert analyze_files([tmp_path], include_tests=True).files == 2
