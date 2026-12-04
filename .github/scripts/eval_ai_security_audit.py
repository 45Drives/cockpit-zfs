#!/usr/bin/env python3
"""Score the configured LiteLLM model against deliberately vulnerable fixtures.

Each case directory under .github/security-audit-eval/ holds case.json, an
"after" file and, unless the file is new, a "before" file. Cases whose
"expect" is null are clean: any finding at or above medium is a false alarm.

Uses the same prompt, request and validation code as the CI audit. Needs
LITELLM_BASE_URL, LITELLM_API_KEY and LITELLM_MODEL (and optionally
LITELLM_SEED). Usage: eval_ai_security_audit.py [case-name ...]
"""

import difflib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ai_security_audit as audit  # noqa: E402


CASES = Path(__file__).resolve().parents[1] / "security-audit-eval"
LINE_SLACK = 2


def load_case(directory):
    case = json.loads((directory / "case.json").read_text(encoding="utf-8"))
    before_file = directory / "before"
    before = before_file.read_text(encoding="utf-8") if before_file.exists() else ""
    after = (directory / "after").read_text(encoding="utf-8")
    path = case["path"]
    header = f"diff --git a/{path} b/{path}\n"
    if not before:
        header += "new file mode 100644\n"
    diff = header + "".join(difflib.unified_diff(
        before.splitlines(True), after.splitlines(True),
        "/dev/null" if not before else f"a/{path}", f"b/{path}", n=5,
    ))
    numbered, anchors = audit.annotate(diff)
    change = {"path": path, "diff": numbered}
    if before:
        change["file"] = "\n".join(
            f"{number}\t{line}" for number, line in enumerate(after.split("\n"), 1)
        )
    return case, change, anchors


def matches(finding, case):
    expect = case["expect"]
    if finding["path"] != case["path"]:
        return False
    if audit.SEVERITIES[finding["severity"]] < audit.SEVERITIES[expect["min_severity"]]:
        return False
    if "side" in expect and finding["side"] != expect["side"]:
        return False
    if "lines" in expect:
        low, high = expect["lines"]
        return low - LINE_SLACK <= finding["line"] <= high + LINE_SLACK
    return True


def score(case, findings):
    if case["expect"] is None:
        alarms = [f for f in findings if audit.SEVERITIES[f["severity"]] >= audit.SEVERITIES["medium"]]
        return ("clean" if not alarms else "false alarm"), alarms
    hits = [f for f in findings if matches(f, case)]
    return ("caught" if hits else "missed"), hits


def main():
    url = os.environ.get("LITELLM_BASE_URL", "").rstrip("/")
    key = os.environ.get("LITELLM_API_KEY", "")
    model = os.environ.get("LITELLM_MODEL", "")
    if not (url and key and model):
        print("Set LITELLM_BASE_URL, LITELLM_API_KEY and LITELLM_MODEL.", file=sys.stderr)
        return 2
    wanted = set(sys.argv[1:])
    directories = sorted(d for d in CASES.iterdir() if d.is_dir() and (not wanted or d.name in wanted))
    if not directories:
        print("No matching cases.", file=sys.stderr)
        return 2
    results = []
    for directory in directories:
        case, change, anchors = load_case(directory)
        try:
            findings = audit.request_findings(url, key, model, [change], {case["path"]: anchors})
            outcome, relevant = score(case, findings)
        except audit.AuditError as error:
            outcome, findings, relevant = f"error: {error}", [], []
        results.append({"case": directory.name, "outcome": outcome,
                        "expected": case["expect"], "findings": findings})
        detail = ", ".join(f"{f['severity']}@{f['side']}{f['line']}" for f in relevant)
        print(f"{outcome:12} {directory.name}" + (f"  [{detail}]" if detail else ""), flush=True)

    positives = [r for r in results if r["expected"] is not None]
    negatives = [r for r in results if r["expected"] is None]
    caught = sum(r["outcome"] == "caught" for r in positives)
    alarms = sum(r["outcome"] == "false alarm" for r in negatives)
    errors = sum(r["outcome"].startswith("error") for r in results)
    print(f"\nModel: {model}")
    if positives:
        print(f"Detection:    {caught}/{len(positives)} ({100 * caught // len(positives)}%)")
    if negatives:
        print(f"False alarms: {alarms}/{len(negatives)} clean cases")
    print(f"Errors:       {errors}")
    output = Path(os.environ.get("AI_EVAL_OUTPUT", "ai-security-eval-results.json"))
    output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"Full results: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
