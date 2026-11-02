"""Grade the error bodies your API sends, not only the strings you raise.

A handler can raise a perfect message and still answer with ``{"error": "failed"}`` or,
worse, with the exception's text pasted in. This module finds the bodies that reach the
caller: dict literals that are returned, handed to ``jsonify``, or passed as an exception's
``detail``/``message`` keyword.

One verdict per body, worst first. Four things are worth failing a build over: an internal
detail leaking out, an absolute path disclosing the server's layout, a message too vague to
act on, and a body with no machine-readable code at all.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from .analyze import (  # noqa: F401  (Report is re-exported for the CLI)
    SKIP_DIRS,
    Finding,
    Report,
    _looks_like_artifact,
    _looks_like_test,
)
from .grade import grade_message

#: Keys that make a dict an error body in the eyes of a caller.
ERROR_KEYS = frozenset({"error", "detail", "message", "errors", "msg", "reason"})

#: What a machine can branch on. A human string alone forces string matching.
CODE_KEYS = frozenset({"code", "error_code", "errorcode", "type", "errno", "kind", "status"})

#: Keys that exist only to help the developer who wrote the handler.
LEAK_KEYS = frozenset({"traceback", "stack", "stacktrace", "debug", "exc", "exception"})

#: Calls that take the exception as an argument.
LEAK_WITH_ARG = frozenset({"str", "repr"})

#: Calls that leak on their own, with no argument at all.
LEAK_NO_ARG = frozenset({"format_exc", "print_exc"})

PATH_MARKERS = ("/home/", "/Users/", "/srv/", "/var/www", "/app/", "C:\\\\", "\\\\Users\\\\")


def _dict_keys(node: ast.Dict) -> set:
    """The literal string keys of a dict, ignoring computed ones."""
    out = set()
    for key in node.keys:
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            out.add(key.value.strip().lower())
    return out


def _value_text(node: ast.AST) -> Optional[str]:
    """The literal text of a value, or None when it is computed at runtime."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _value_text(node.left)          # "…/exports/%s.csv" % name
    if isinstance(node, ast.JoinedStr):
        parts = []
        for piece in node.values:
            if isinstance(piece, ast.Constant) and isinstance(piece.value, str):
                parts.append(piece.value)
            else:
                parts.append("{}")
        return "".join(parts)
    return None


def _leaks_exception(node: ast.AST) -> bool:
    """True when the body embeds an exception's own text: str(exc), repr(err), a traceback."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name in LEAK_NO_ARG:
                return True
            if name in LEAK_WITH_ARG and child.args:
                return True
        if isinstance(child, ast.Attribute) and child.attr == "args":
            return True
        if isinstance(child, ast.Attribute) and child.attr in {"__dict__", "__traceback__"}:
            return True
    return False


def _has_path(text: str) -> bool:
    return any(marker in text for marker in PATH_MARKERS)


def _bodies(tree: ast.AST) -> List[Tuple[ast.Dict, str]]:
    """Every dict that can reach a caller, with the reason it qualifies."""
    found: List[Tuple[ast.Dict, str]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            found.append((node.value, "returned"))
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name == "jsonify":
                for arg in node.args:
                    if isinstance(arg, ast.Dict):
                        found.append((arg, "jsonify"))
            for kw in node.keywords:
                if kw.arg in {"detail", "message", "msg", "reason"} \
                        and isinstance(kw.value, ast.Dict):
                    found.append((kw.value, "exception detail"))
    return found


def _verdict(node: ast.Dict, path: str, line: int) -> Optional[Finding]:
    """The single most important thing wrong with this body, if anything."""
    keys = _dict_keys(node)
    if not keys & ERROR_KEYS:
        return None

    # {"error": {"code": ..., "message": ...}} is the shape callers want, so look inside:
    # judging the outer dict alone would flag the best body in the file.
    payload = node
    for key, value in zip(node.keys, node.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str) \
                and key.value.strip().lower() in ERROR_KEYS \
                and isinstance(value, ast.Dict):
            payload = value
            keys |= _dict_keys(value)
            break

    message_node, message_text = None, None
    for key, value in zip(payload.keys, payload.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            if key.value.strip().lower() in ERROR_KEYS:
                message_node = value
                message_text = _value_text(value)
                break

    if message_node is not None and _leaks_exception(message_node):
        return Finding(path=path, line=line, rule="leaked-internals", severity="high",
                       message=message_text or "<computed>",
                       detail="the body embeds the exception's own text, which discloses "
                              "internals and changes shape between failures",
                       grade=grade_message(message_text or ""))

    if keys & LEAK_KEYS:
        return Finding(path=path, line=line, rule="leaked-internals", severity="high",
                       message=message_text or "<computed>",
                       detail="the body carries a %s field, which is for the developer, "
                              "not the caller" % ", ".join(sorted(keys & LEAK_KEYS)),
                       grade=grade_message(message_text or ""))

    if message_text and _has_path(message_text):
        return Finding(path=path, line=line, rule="internal-path", severity="medium",
                       message=message_text,
                       detail="an absolute server path in a response tells an attacker the "
                              "layout and is useless to a client",
                       grade=grade_message(message_text))

    if message_text:
        grade = grade_message(message_text)
        if grade.letter == "D":
            return Finding(path=path, line=line, rule="vague-error-body", severity="medium",
                           message=message_text, detail="a caller cannot act on this: "
                           + ", ".join(grade.missing) + " missing", grade=grade)

    if not keys & CODE_KEYS:
        return Finding(path=path, line=line, rule="no-machine-code", severity="medium",
                       message=message_text or "<computed>",
                       detail="no code a client can branch on, so every consumer has to "
                              "match your prose and breaks when it is reworded",
                       grade=grade_message(message_text or ""))
    return None


def analyze_responses(source: str, path: str = "<src>") -> List[Finding]:
    """Every body in this source that a caller will actually receive."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out: List[Finding] = []
    for node, _why in _bodies(tree):
        finding = _verdict(node, path, getattr(node, "lineno", 0))
        if finding is not None:
            out.append(finding)
    out.sort(key=lambda f: (0 if f.severity == "high" else 1, f.line))
    return out


def analyze_files(files: Sequence[Path], *, include_tests: bool = False) -> Report:
    """Walk files and directories, skipping build artifacts and test code."""
    report = Report()
    sources: List[Path] = []
    for entry in files:
        entry = Path(entry)
        if entry.is_file():
            sources.append(entry)
        elif entry.is_dir():
            sources.extend(sorted(entry.rglob("*.py")))
    for source_path in sources:
        if _looks_like_artifact(source_path) or any(p in SKIP_DIRS for p in source_path.parts):
            continue
        if not include_tests and _looks_like_test(source_path):
            continue
        try:
            text = source_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        file_findings = analyze_responses(text, str(source_path))
        report.files += 1
        if text.strip():
            try:
                report.graded += len(_bodies(ast.parse(text)))   # 'graded' = bodies examined
            except SyntaxError:
                pass
        report.below_c += sum(1 for f in file_findings if f.grade.letter in {"C", "D"})
        report.findings.extend(file_findings)
    return report
