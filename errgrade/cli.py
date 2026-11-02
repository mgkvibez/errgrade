"""CLI. Reads paths, prints a report, exits with a documented code.

Exit codes: 0 nothing at or above the threshold, 1 findings at or above it,
2 usage or configuration problem. A linter that exits 1 for its own errors makes CI
lie, which is why 2 is distinct.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__
from .analyze import SEVERITY_ORDER, Report, analyze_files
from .responses import analyze_files as analyze_response_files

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2


def _report(rep: Report, args: argparse.Namespace, verb: str = "check") -> str:
    noun = "body(ies)" if verb == "responses" else "message(s)"
    findings = rep.sorted_findings()
    if args.top:
        findings = findings[: args.top]

    if not findings:
        return (
            "No issues found by errgrade v%s across %d %s in %d file(s).\n"
            "That means no known weak pattern matched; it is not a guarantee."
            % (__version__, rep.graded, noun, rep.files)
        )

    worst = SEVERITY_ORDER[findings[0].severity]
    worst_name = {0: "high", 1: "medium", 2: "low"}[worst]
    lines = [
        "errgrade: %d finding(s) across %d %s in %d file(s), worst %s"
        % (len(findings), rep.graded, noun, rep.files, worst_name),
        "%d of %d graded %s fall below C" % (rep.below_c, rep.graded, noun),
        "",
    ]
    for f in findings:
        lines.append("[%s] %s:%d (%s)" % (f.severity.upper(), f.path, f.line, f.rule))
        label = "body" if verb == "responses" else "message"
        lines.append("  %s: %r" % (label, f.message))
        lines.append("  why:     %s" % f.detail)
        if f.grade.missing:
            lines.append("  missing: %s" % ", ".join(f.grade.missing))
        lines.append("  grade:   %s (%d/100)" % (f.grade.letter, f.grade.score))
        lines.append("")
    return "\n".join(lines).rstrip()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="errgrade",
        description="Grade the messages your code raises, or the error bodies it returns.",
    )
    parser.add_argument("--version", action="version", version="errgrade %s" % __version__)
    parser.add_argument("paths", nargs="*",
                        help="files or directories (default: current directory)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--fail-on", choices=["high", "medium", "low", "none"], default="medium",
                        help="lowest severity that fails the run (default: medium)")
    parser.add_argument("--include-tests", action="store_true",
                        help="also grade messages under tests/ (they are not user-facing)")
    parser.add_argument("--top", type=int, default=0, help="show only the N worst findings")
    args = parser.parse_args(argv)

    raw: List[str] = list(args.paths)
    verb = "check"
    if raw and raw[0] in {"check", "responses", "bodies"}:
        verb = "responses" if raw[0] in {"responses", "bodies"} else "check"
        raw = raw[1:]
    if not raw:
        raw = ["."]

    targets = [Path(p) for p in raw]
    missing = [str(p) for p in targets if not p.exists()]
    if missing:
        print("errgrade: no such path: %s" % ", ".join(missing), file=sys.stderr)
        return EXIT_USAGE

    if verb == "responses":
        rep = analyze_response_files(targets, include_tests=args.include_tests)
    else:
        rep = analyze_files(targets, include_tests=args.include_tests)

    if args.json:
        payload = {
            "version": __version__,
            "summary": {
                "graded": rep.graded,
                "files": rep.files,
                "findings": len(rep.findings),
                "below_c": rep.below_c,
            },
            "findings": [f.to_dict() for f in rep.sorted_findings()],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(_report(rep, args, verb=verb))

    if args.fail_on == "none":
        return EXIT_OK
    limit = SEVERITY_ORDER[args.fail_on]
    if any(SEVERITY_ORDER[f.severity] <= limit for f in rep.findings):
        return EXIT_FINDINGS
    return EXIT_OK


if __name__ == "__main__":        # so `python -m errgrade.cli` works too
    raise SystemExit(main())
