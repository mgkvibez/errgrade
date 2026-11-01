"""The CLI contract: documented exit codes, JSON shape, and the optional verb."""

import json

import pytest

from errgrade import __version__
from errgrade.cli import EXIT_FINDINGS, EXIT_OK, EXIT_USAGE, main

VAGUE = 'raise ValueError("failed")\n'
GOOD = 'raise ValueError("expected an int for field page: pass ?page=2 instead")\n'
LOW_ONLY = 'raise ValueError("config file is missing")\n'


def test_clean_code_exits_zero_and_says_it_is_not_a_guarantee(tmp_path, capsys):
    (tmp_path / "ok.py").write_text(GOOD)
    assert main([str(tmp_path)]) == EXIT_OK
    out = capsys.readouterr().out
    assert "No issues found by errgrade v%s" % __version__ in out
    assert "not a guarantee" in out
    assert "v0.1" not in out.split("errgrade v")[1][:6]


def test_a_vague_message_fails_the_default_threshold(tmp_path, capsys):
    (tmp_path / "bad.py").write_text(VAGUE)
    assert main([str(tmp_path)]) == EXIT_FINDINGS
    out = capsys.readouterr().out
    assert "vague-error" in out
    assert "worst high" in out


def test_fail_on_high_ignores_low_findings(tmp_path):
    (tmp_path / "m.py").write_text(LOW_ONLY)
    assert main([str(tmp_path)]) == EXIT_OK            # medium default: no medium here
    assert main([str(tmp_path), "--fail-on", "high"]) == EXIT_OK


def test_fail_on_none_never_fails(tmp_path):
    (tmp_path / "bad.py").write_text(VAGUE)
    assert main([str(tmp_path), "--fail-on", "none"]) == EXIT_OK


def test_json_output_is_machine_readable(tmp_path, capsys):
    (tmp_path / "bad.py").write_text(VAGUE)
    assert main([str(tmp_path), "--json"]) == EXIT_FINDINGS
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == __version__
    assert payload["summary"]["findings"] == 1
    finding = payload["findings"][0]
    assert finding["rule"] == "vague-error"
    assert finding["letter"] == "D"
    assert finding["missing"] == ["what", "where", "next"]


def test_missing_path_is_a_usage_error_not_a_finding(tmp_path, capsys):
    assert main([str(tmp_path / "nope.py")]) == EXIT_USAGE
    assert "no such path" in capsys.readouterr().err


def test_the_optional_check_verb_is_accepted(tmp_path):
    (tmp_path / "bad.py").write_text(VAGUE)
    assert main(["check", str(tmp_path)]) == EXIT_FINDINGS


def test_default_target_is_the_current_directory(tmp_path, monkeypatch, capsys):
    (tmp_path / "bad.py").write_text(VAGUE)
    monkeypatch.chdir(tmp_path)
    assert main([]) == EXIT_FINDINGS


def test_top_limits_how_many_findings_print(tmp_path, capsys):
    (tmp_path / "many.py").write_text(VAGUE * 5)
    main([str(tmp_path), "--top", "2"])
    out = capsys.readouterr().out
    assert out.count("[HIGH]") == 2


def test_version_flag_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "errgrade %s" % __version__


def test_include_tests_flag_reaches_the_analyzer(tmp_path, capsys):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_x.py").write_text(VAGUE)
    assert main([str(tmp_path)]) == EXIT_OK
    assert main([str(tmp_path), "--include-tests"]) == EXIT_FINDINGS
