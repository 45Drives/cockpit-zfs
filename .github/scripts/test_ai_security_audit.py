import contextlib
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "ai_security_audit", Path(__file__).with_name("ai_security_audit.py")
)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

EVAL_SPEC = importlib.util.spec_from_file_location(
    "eval_ai_security_audit", Path(__file__).with_name("eval_ai_security_audit.py")
)
evaluation = importlib.util.module_from_spec(EVAL_SPEC)
EVAL_SPEC.loader.exec_module(evaluation)

HEAD = "b" * 40
BASE = "a" * 40
DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -3,3 +3,3 @@
 context
-old
+new
 end
"""


def finding(**overrides):
    value = {
        "path": "app.py", "line": 4, "side": "RIGHT",
        "severity": "high", "confidence": 9, "title": "Potential injection",
        "description": "Untrusted input reaches a shell.",
        "recommendation": "Use an argument vector without a shell.",
    }
    value.update(overrides)
    return value


def completion(findings=None, finish="stop", usage=None):
    value = {"choices": [{
        "finish_reason": finish,
        "message": {"content": json.dumps({"findings": findings or []})},
    }]}
    if usage:
        value["usage"] = {"prompt_tokens": usage[0], "completion_tokens": usage[1]}
    return value


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {
            "RUNNER_TEMP": self.temp.name,
            "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1",
            "BASE_SHA": BASE, "HEAD_SHA": HEAD,
            "LITELLM_BASE_URL": "https://local.example/v1/",
            "LITELLM_API_KEY": "test-key-not-a-real-secret",
            "LITELLM_MODEL": "security-auditor", "AI_SECURITY_FAIL_ON": "high",
            # File context and verification evidence need a real repository;
            # GitDiffTests and VerificationTests cover them.
            "AI_SECURITY_CONTEXT_BYTES": "0", "AI_SECURITY_MAX_VERIFICATIONS": "0",
            "GITHUB_STEP_SUMMARY": str(Path(self.temp.name) / "summary.md"),
            "GITHUB_EVENT_PATH": str(Path(self.temp.name) / "event.json"),
            "GITHUB_API_URL": "https://api.github.com",
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_REPOSITORY": "example/repository", "GITHUB_TOKEN": "test-github-token",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        Path(os.environ["GITHUB_EVENT_PATH"]).write_text(json.dumps({
            "pull_request": {"number": 7},
        }))

    def successful_report(self, findings=None):
        return {
            "status": "passed", "head_sha": HEAD, "policy": "high",
            "files_reviewed": 1, "binary_files_not_reviewed": [],
            "submodules_not_reviewed": [], "findings_omitted": 0,
            "findings": findings or [],
        }

    def test_changed_line_anchors(self):
        self.assertEqual(audit.changed_lines(DIFF), {"LEFT": {4}, "RIGHT": {4}})
        self.assertEqual(
            audit.changed_lines("@@ -1 +0,0 @@\n-deleted\n"),
            {"LEFT": {1}, "RIGHT": set()},
        )
        self.assertEqual(
            audit.changed_lines("@@ -0,0 +1,2 @@\n+one\u2028two\n+three\n"),
            {"LEFT": set(), "RIGHT": {1, 2}},
        )

    def test_annotate_numbers_only_changed_lines(self):
        numbered, anchors = audit.annotate(DIFF)
        self.assertEqual(anchors, {"LEFT": {4}, "RIGHT": {4}})
        self.assertIn("\nL4\t-old\n", numbered)
        self.assertIn("\nR4\t+new\n", numbered)
        self.assertIn("\n\t context\n", numbered)
        self.assertTrue(numbered.startswith("diff --git a/app.py b/app.py\n--- a/app.py\n"))
        _, deletion = audit.annotate("@@ -5,2 +4,0 @@\n-a\n-b\n")
        self.assertEqual(deletion, {"LEFT": {5, 6}, "RIGHT": set()})

    def test_validate_findings_and_sort(self):
        anchors = {"app.py": audit.changed_lines(DIFF)}
        values = [finding(severity="low"), finding(side="LEFT"), finding(severity="critical")]
        result = audit.validate_findings({"findings": values}, anchors)
        self.assertEqual([item["severity"] for item in result], ["critical", "high", "low"])

    def test_reject_invalid_schema_and_anchors(self):
        anchors = {"app.py": audit.changed_lines(DIFF)}
        for overrides in (
            {"line": True}, {"line": 0}, {"line": "4"},
            {"side": "left"}, {"severity": "urgent"}, {"confidence": 11},
            {"confidence": True}, {"title": ""}, {"description": "a" * 2001},
            {"extra": "unexpected"},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(audit.AuditError):
                audit.validate_findings({"findings": [finding(**overrides)]}, anchors)
        for value in (None, [], {}, {"findings": None}, {"findings": [], "extra": 1},
                      {"findings": [finding()] * 101}):
            with self.subTest(value=str(value)[:50]), self.assertRaises(audit.AuditError):
                audit.validate_findings(value, anchors)

    def test_misplaced_anchor_is_flagged_not_fatal(self):
        anchors = {"app.py": audit.changed_lines(DIFF)}
        for overrides in ({"path": "not-changed.py"}, {"line": 3}, {"line": 5, "side": "LEFT"}):
            with self.subTest(overrides=overrides):
                [result] = audit.validate_findings({"findings": [finding(**overrides)]}, anchors)
                self.assertFalse(result["anchored"])
                self.assertTrue(audit.blocked([result], "high"))
        [result] = audit.validate_findings({"findings": [finding()]}, anchors)
        self.assertTrue(result["anchored"])
        body = audit.markdown(self.successful_report([finding(line=3, anchored=False)]))
        self.assertIn("not on a changed line", body)

    def test_findings_link_to_pr_diff_and_code(self):
        report = dict(self.successful_report([
            finding(path="src/new file.py", line=12, anchored=True, snippet=[9, 15]),
            finding(path="app.py", line=4, side="LEFT", anchored=True),
            finding(path="elsewhere.py", line=3, anchored=False),
        ]), base_sha=BASE, pr_url="https://github.com/example/repository/pull/7")
        body = audit.markdown(report)
        digest = hashlib.sha256(b"src/new file.py").hexdigest()
        self.assertIn(f"[src/new file.py:12](https://github.com/example/repository/pull/7"
                      f"/files#diff-{digest}R12) (RIGHT)", body)
        self.assertIn(f"\n\nhttps://github.com/example/repository/blob/{HEAD}"
                      "/src/new%20file.py#L9-L15\n\n", body)
        # Removed lines link to the base commit and the diff's left side.
        digest = hashlib.sha256(b"app.py").hexdigest()
        self.assertIn(f"/files#diff-{digest}L4)", body)
        self.assertIn(f"/blob/{BASE}/app.py#L4\n", body)
        # An unanchored path is unchecked model output and gets no link.
        self.assertIn("\nelsewhere.py:3 (RIGHT)", body)
        self.assertNotIn("elsewhere.py#", body)
        for unsafe in ({"pr_url": None}, {"pr_url": "javascript:alert(1)//pull/7"},
                       {"head_sha": "unknown", "base_sha": None}):
            with self.subTest(unsafe=unsafe):
                body = audit.markdown({**report, **unsafe})
                self.assertNotIn("](", body)
                self.assertNotIn("/blob/", body)

    def test_audit_records_pull_request_url(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        with patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", return_value=completion([finding()])):
            result = audit.audit()
        self.assertEqual(result["pr_url"], "https://github.com/example/repository/pull/7")
        self.assertEqual(result["base_sha"], BASE)
        # No such commit here, so the link falls back to the single line.
        self.assertNotIn("snippet", result["findings"][0])
        self.assertIn(f"/blob/{HEAD}/app.py#L4\n", audit.markdown(result))
        Path(os.environ["GITHUB_EVENT_PATH"]).write_text("{}")
        self.assertIsNone(audit.pull_request_url())

    def test_thresholds(self):
        for policy, severity, expected in (
            ("high", "medium", False), ("high", "high", True),
            ("high", "critical", True), ("critical", "high", False),
            ("low", "low", True), ("none", "critical", False),
        ):
            with self.subTest(policy=policy, severity=severity):
                self.assertEqual(audit.blocked([finding(severity=severity)], policy), expected)

    def test_audit_request_and_gate(self):
        data = ([{"path": "app.py", "diff": DIFF}],
                {"app.py": audit.changed_lines(DIFF)}, ["image.png"], ["module (aaa..bbb)"], [])
        with patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", return_value=completion([finding()])) as api:
            result = audit.audit()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["binary_files_not_reviewed"], ["image.png"])
        self.assertEqual(result["submodules_not_reviewed"], ["module (aaa..bbb)"])
        url, key, payload = api.call_args.args
        self.assertEqual(url, "https://local.example/v1/chat/completions")
        self.assertEqual(key, os.environ["LITELLM_API_KEY"])
        self.assertEqual(payload["model"], "security-auditor")
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["temperature"], 0)
        self.assertNotIn("seed", payload)
        self.assertNotIn(key, json.dumps(payload))
        self.assertNotIn(os.environ["GITHUB_TOKEN"], json.dumps(payload))
        self.assertIn("application security lead", payload["messages"][0]["content"])
        self.assertEqual(json.loads(payload["messages"][1]["content"])["changes"], data[0])

    def test_optional_seed(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        with patch.dict(os.environ, {"LITELLM_SEED": "42"}), \
                patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", return_value=completion()) as api:
            audit.audit()
        self.assertEqual(api.call_args.args[2]["seed"], 42)
        with patch.dict(os.environ, {"LITELLM_SEED": "-1"}), \
                patch.object(audit, "collect_diff", return_value=data), \
                self.assertRaisesRegex(audit.AuditError, "LITELLM_SEED"):
            audit.audit()

    def test_findings_beyond_cap_are_counted_and_still_gate(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        values = [finding(severity="low")] * 30 + [finding(severity="critical")]
        with patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", return_value=completion(values)):
            result = audit.audit()
        self.assertEqual(len(result["findings"]), audit.MAX_FINDINGS)
        self.assertEqual(result["findings_omitted"], 31 - audit.MAX_FINDINGS)
        self.assertEqual(result["findings"][0]["severity"], "critical")
        self.assertIn("findings omitted", audit.markdown(result))

    def test_invalid_model_output_is_retried_once(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        with patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", side_effect=[
                    completion(finish="content_filter"), completion([finding()]),
                ]) as api, contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            result = audit.audit()
        self.assertEqual(api.call_count, 2)
        self.assertEqual(result["status"], "blocked")

    def test_output_limit_splits_batch_instead_of_retrying(self):
        changes = [{"path": f"{name}.py", "diff": "x" * 10} for name in "abc"]
        anchors = {c["path"]: {"LEFT": set(), "RIGHT": {1}} for c in changes}
        responses = [
            completion(finish="length", usage=(9000, 32000)),  # a, b, c together
            completion([finding(path="a.py", line=1)]),         # a
            completion([], usage=(5000, 900)),                  # b, c
        ]
        with patch.object(audit, "collect_diff", return_value=(changes, anchors, [], [], [])), \
                patch.object(audit, "request_completion", side_effect=responses) as api, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            result = audit.audit()
        sent = [[c["path"] for c in json.loads(call.args[2]["messages"][1]["content"])["changes"]]
                for call in api.call_args_list]
        self.assertEqual(sent, [["a.py", "b.py", "c.py"], ["a.py"], ["b.py", "c.py"]])
        self.assertEqual(result["batches"], 3)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("Model finished: length; 9000 prompt / 32000 completion tokens.", out.getvalue())
        self.assertIn("splitting this batch in two", out.getvalue())

    def test_output_limit_on_single_file_fails_with_diagnosis(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        with patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion",
                             return_value=completion(finish="length", usage=(100, 32000))) as api, \
                contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(audit.AuditError,
                                       r"finish reason length; 100 prompt / 32000 completion "
                                       r"tokens; limit 32000\). Raise AI_SECURITY_MAX_TOKENS"):
            audit.audit()
        self.assertEqual(api.call_count, 1)

    def test_token_budget_and_timeout_settings(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        with patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", return_value=completion()) as api, \
                contextlib.redirect_stdout(io.StringIO()):
            audit.audit()
            self.assertEqual(api.call_args.args[2]["max_tokens"], 32000)
            self.assertEqual(api.call_args.kwargs["timeout"], 900)
            with patch.dict(os.environ, {"AI_SECURITY_MAX_TOKENS": "8000",
                                         "AI_SECURITY_REQUEST_TIMEOUT": "120"}):
                audit.audit()
            self.assertEqual(api.call_args.args[2]["max_tokens"], 8000)
            self.assertEqual(api.call_args.kwargs["timeout"], 120)
        for name in ("AI_SECURITY_MAX_TOKENS", "AI_SECURITY_REQUEST_TIMEOUT"):
            with self.subTest(name=name), patch.dict(os.environ, {name: "0"}), \
                    patch.object(audit, "collect_diff", return_value=data), \
                    self.assertRaisesRegex(audit.AuditError, "must be positive"):
                audit.audit()

    def test_untrusted_finish_reason_and_usage_are_not_echoed(self):
        response = {"choices": [{"finish_reason": "stop\n@everyone", "message": {"content": "{}"}}],
                    "usage": {"prompt_tokens": "lots", "completion_tokens": 1}}
        self.assertEqual(audit.finish_reason(response["choices"][0]), "missing")
        self.assertEqual(audit.usage_summary(response), "token usage not reported")
        self.assertEqual(audit.usage_summary([]), "token usage not reported")

    def test_repository_notes_are_appended_when_present(self):
        notes = Path(self.temp.name) / "security-audit-context.md"
        with patch.object(audit, "CONTEXT_FILE", notes):
            self.assertEqual(audit.system_prompt(), audit.SYSTEM_PROMPT)
            notes.write_text("The API runs as root.\n")
            prompt = audit.system_prompt()
            self.assertTrue(prompt.startswith(audit.SYSTEM_PROMPT))
            self.assertIn("(trusted)\nThe API runs as root.", prompt)
            notes.write_text("x" * (audit.MAX_CONTEXT_FILE_BYTES + 1))
            with self.assertRaisesRegex(audit.AuditError, "exceeds"):
                audit.system_prompt()

    def test_invalid_context_budget(self):
        with patch.dict(os.environ, {"AI_SECURITY_CONTEXT_BYTES": "lots"}), \
                self.assertRaisesRegex(audit.AuditError, "AI_SECURITY_CONTEXT_BYTES"):
            audit.audit()

    def test_large_diff_is_audited_in_batches(self):
        changes = [{"path": f"src/{name}.py", "diff": "x" * 60} for name in "abcde"]
        anchors = {change["path"]: {"LEFT": set(), "RIGHT": {1}} for change in changes}
        data = (changes, anchors, [], [], [])
        responses = [completion([finding(path="src/a.py", line=1, severity="low")]),
                     completion([]),
                     completion([finding(path="src/e.py", line=1, severity="critical")])]
        with patch.dict(os.environ, {"AI_SECURITY_BATCH_BYTES": "130"}), \
                patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", side_effect=responses) as api, \
                contextlib.redirect_stdout(io.StringIO()):
            result = audit.audit()
        sent = [[c["path"] for c in json.loads(call.args[2]["messages"][1]["content"])["changes"]]
                for call in api.call_args_list]
        self.assertEqual(sent, [["src/a.py", "src/b.py"], ["src/c.py", "src/d.py"], ["src/e.py"]])
        self.assertEqual(result["batches"], 3)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual([f["severity"] for f in result["findings"]], ["critical", "low"])
        self.assertIn("Reviewed in 3 batches", audit.markdown(result))

    def test_failed_batch_fails_whole_audit(self):
        changes = [{"path": f"{name}.py", "diff": "x" * 60} for name in "ab"]
        data = (changes, {c["path"]: {"LEFT": set(), "RIGHT": {1}} for c in changes}, [], [], [])
        with patch.dict(os.environ, {"AI_SECURITY_BATCH_BYTES": "100"}), \
                patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", side_effect=[
                    completion([]), completion(finish="length"), completion(finish="length"),
                ]), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(audit.AuditError):
            audit.audit()

    def test_batch_limits(self):
        changes = [{"path": f"{n}.py", "diff": "x" * 50} for n in range(3)]
        self.assertEqual(len(audit.make_batches(changes, 100, 2)), 2)
        with self.assertRaisesRegex(audit.AuditError, "3 model requests, over the limit of 2"):
            audit.make_batches(changes, 60, 2)
        with self.assertRaisesRegex(audit.AuditError, "big.py alone exceeds 10 bytes"):
            audit.make_batches([{"path": "big.py", "diff": "x" * 11}], 10, 8)
        self.assertEqual(audit.make_batches([], 10, 1), [])
        for name, value in (("AI_SECURITY_BATCH_BYTES", "0"), ("AI_SECURITY_MAX_BATCHES", "x")):
            with self.subTest(name=name), patch.dict(os.environ, {name: value}), \
                    self.assertRaises(audit.AuditError):
                audit.audit()

    def test_low_confidence_findings_are_reported_but_do_not_block(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        for confidence, status in ((6, "passed"), (7, "blocked")):
            with self.subTest(confidence=confidence), \
                    patch.object(audit, "collect_diff", return_value=data), \
                    patch.object(audit, "request_completion",
                                 return_value=completion([finding(confidence=confidence)])), \
                    contextlib.redirect_stdout(io.StringIO()):
                result = audit.audit()
            self.assertEqual(result["status"], status)
            self.assertEqual(len(result["findings"]), 1)
            self.assertEqual(result["min_blocking_confidence"], 7)
            body = audit.markdown(result)
            self.assertIn("confidence 7/10 or higher", body)
            self.assertIn("Blocks merge" if status == "blocked" else "Does not block", body)
        for value in ("0", "11"):
            with self.subTest(value=value), \
                    patch.dict(os.environ, {"AI_SECURITY_MIN_BLOCKING_CONFIDENCE": value}), \
                    self.assertRaisesRegex(audit.AuditError, "between 1 and 10"):
                audit.audit()

    def test_verification_verdicts_decide_blocking(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        values = [finding(title="first"), finding(title="second", severity="critical")]
        verdicts = [
            {"verdict": "refuted", "severity": "low", "confidence": 9,
             "reason": "main.py:128 validates the token first."},
            {"verdict": "confirmed", "severity": "medium", "confidence": 8,
             "reason": "Reachable, but only by administrators."},
        ]
        with patch.dict(os.environ, {"AI_SECURITY_MAX_VERIFICATIONS": "5"}), \
                patch.object(audit, "collect_diff", return_value=data), \
                patch.object(audit, "request_completion", return_value=completion(values)), \
                patch.object(audit, "verify_finding", side_effect=verdicts) as check, \
                contextlib.redirect_stdout(io.StringIO()):
            result = audit.audit()
        self.assertEqual(check.call_count, 2)
        self.assertEqual(check.call_args_list[0].args[4]["title"], "second")  # Most severe first.
        self.assertEqual(check.call_args_list[0].args[5], DIFF)
        self.assertEqual(result["status"], "passed")
        self.assertEqual([f["blocking"] for f in result["findings"]], [False, False])
        body = audit.markdown(result)
        self.assertIn("Verification: refuted.", body)
        self.assertIn("Verification: confirmed (now medium, confidence 8/10).", body)

    def test_unverifiable_findings_keep_blocking(self):
        data = ([{"path": "app.py", "diff": DIFF}], {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        values = [finding(title="first"), finding(title="second")]
        refuted = {"verdict": "refuted", "severity": "low", "confidence": 9, "reason": "Blocked."}
        for limit, side_effect in (("1", [refuted]), ("5", audit.AuditError("verifier down"))):
            with self.subTest(limit=limit), \
                    patch.dict(os.environ, {"AI_SECURITY_MAX_VERIFICATIONS": limit}), \
                    patch.object(audit, "collect_diff", return_value=data), \
                    patch.object(audit, "request_completion", return_value=completion(values)), \
                    patch.object(audit, "verify_finding", side_effect=side_effect), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                result = audit.audit()
            self.assertEqual(result["status"], "blocked")
            self.assertIn("unverified", [f["verification"]["verdict"] for f in result["findings"]])

    def test_would_block_matrix(self):
        def check(verdict, severity="high", confidence=9):
            return {"verdict": verdict, "severity": severity, "confidence": confidence, "reason": "r"}
        for verification, expected in (
            (None, True), (check("refuted"), False), (check("confirmed"), True),
            (check("confirmed", "medium"), False), (check("confirmed", confidence=6), False),
            (check("uncertain", "low", 2), True), ({"verdict": "unverified", "reason": "r"}, True),
        ):
            value = finding()
            if verification:
                value["verification"] = verification
            with self.subTest(verification=verification):
                self.assertEqual(audit.would_block(value, "high", 7), expected)
        self.assertFalse(audit.would_block(finding(), "none", 1))

    def test_verdict_validation(self):
        good = {"verdict": "refuted", "severity": "low", "confidence": 8, "reason": "x"}
        self.assertEqual(audit.validate_verdict(dict(good)), good)
        for overrides in ({"verdict": "maybe"}, {"severity": "urgent"}, {"confidence": 0},
                          {"confidence": True}, {"reason": ""}, {"reason": "x" * 1001},
                          {"extra": 1}):
            with self.subTest(overrides=overrides), self.assertRaises(audit.AuditError):
                audit.validate_verdict(dict(good, **overrides))

    def test_empty_text_diff_does_not_call_model(self):
        with patch.object(audit, "collect_diff", return_value=([], {}, ["image.png"], [], [])), \
                patch.object(audit, "request_completion") as api:
            self.assertEqual(audit.audit()["status"], "passed")
        api.assert_not_called()

    def test_invalid_configuration(self):
        for key, value in (
            ("LITELLM_BASE_URL", ""), ("LITELLM_BASE_URL", "ftp://server/v1"),
            ("LITELLM_BASE_URL", "https://user:password@server/v1"),
            ("LITELLM_BASE_URL", "https://server/v1?key=secret"),
            ("LITELLM_API_KEY", ""), ("LITELLM_MODEL", ""),
            ("AI_SECURITY_FAIL_ON", "invalid"),
        ):
            with self.subTest(key=key, value=value), patch.dict(os.environ, {key: value}), \
                    self.assertRaises(audit.AuditError):
                audit.audit()

    def test_invalid_model_output_is_not_clean(self):
        data = ([{"path": "app.py", "diff": DIFF}],
                {"app.py": audit.changed_lines(DIFF)}, [], [], [])
        responses = [
            completion(finish="length"), completion(finish="content_filter"),
            {"choices": []}, {}, {"choices": [{"finish_reason": "stop",
                                               "message": {"content": "not json"}}]},
        ]
        for response in responses:
            with self.subTest(response=response), \
                    patch.object(audit, "collect_diff", return_value=data), \
                    patch.object(audit, "request_completion", return_value=response) as api, \
                    contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaises(audit.AuditError):
                audit.audit()
            # A length cutoff is split, not retried; one file cannot be split further.
            truncated = response is responses[0]
            self.assertEqual(api.call_count, 1 if truncated else audit.MODEL_ATTEMPTS)

    def test_main_persists_failed_report_and_nonzero_exit(self):
        audit.save_report(self.successful_report())
        with patch.object(audit, "audit", side_effect=audit.AuditError("Endpoint failed.")), \
                patch.object(audit.sys, "argv", ["audit.py", "audit"]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(audit.main(), 1)
        report = json.loads((audit.report_directory() / "report.json").read_text())
        self.assertEqual(report["status"], "error")
        self.assertIn("Endpoint failed.", (audit.report_directory() / "report.md").read_text())

    def test_main_gate_exit_codes(self):
        for status, expected in (("passed", 0), ("blocked", 1)):
            report = dict(self.successful_report(), status=status)
            with patch.object(audit, "audit", return_value=report), \
                    patch.object(audit.sys, "argv", ["audit.py", "audit"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(audit.main(), expected)

    def test_pending_status_is_bound_to_pr_head(self):
        with patch.object(audit, "request_json", return_value={}) as api, \
                patch.object(audit.sys, "argv", ["audit.py", "pending"]):
            self.assertEqual(audit.main(), 0)
        url, token, payload, method = api.call_args.args
        self.assertEqual(url, f"https://api.github.com/repos/example/repository/statuses/{HEAD}")
        self.assertEqual(token, "test-github-token")
        self.assertEqual(method, "POST")
        self.assertEqual(payload["state"], "pending")
        self.assertEqual(payload["context"], "AI security audit / changed code")
        self.assertEqual(payload["target_url"], "https://github.com/example/repository/actions/runs/123")
        result = json.loads((audit.report_directory() / "report.json").read_text())
        self.assertEqual(result["status"], "error")

    def test_report_posts_final_head_status(self):
        for status, expected in (("passed", "success"), ("blocked", "failure"), ("error", "failure")):
            report = dict(self.successful_report(), status=status, error="Test failure")
            audit.save_report(report)
            with self.subTest(status=status), \
                    patch.object(audit, "publish"), \
                    patch.object(audit, "commit_status") as post_status, \
                    patch.object(audit.sys, "argv", ["audit.py", "report"]):
                self.assertEqual(audit.main(), 0)
                post_status.assert_called_once_with(expected)

    def test_comment_failure_does_not_leave_successful_gate(self):
        audit.save_report(self.successful_report())
        with patch.object(audit, "publish", side_effect=audit.AuditError("No write permission")), \
                patch.object(audit, "commit_status") as post_status, \
                patch.object(audit.sys, "argv", ["audit.py", "report"]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(audit.main(), 1)
        post_status.assert_called_once_with("failure")

    def test_report_escapes_untrusted_model_text(self):
        value = finding(title="<script> @everyone [link](https://bad.example)",
                        description="line one\n## fake heading")
        body = audit.markdown(self.successful_report([value]))
        self.assertNotIn("<script>", body)
        self.assertNotIn("@everyone", body)
        self.assertNotIn("[link](", body)
        self.assertNotIn("\n## fake", body)

    def test_publish_updates_existing_bot_comment(self):
        audit.save_report(self.successful_report([finding()]))
        comments = [
            {"id": 10, "user": {"login": "someone"},
             "body": audit.MARKER},
            {"id": 11, "user": {"login": "github-actions[bot]"},
             "body": audit.MARKER + "\nold report"},
        ]
        with patch.object(audit, "request_json", side_effect=[
                {"head": {"sha": HEAD}}, comments, {},
        ]) as api:
            audit.publish()
        self.assertEqual(api.call_args.args[0],
                         "https://api.github.com/repos/example/repository/issues/comments/11")
        self.assertEqual(api.call_args.args[3], "PATCH")
        self.assertIn("AI security audit", Path(os.environ["GITHUB_STEP_SUMMARY"]).read_text())

    def test_publish_updates_comment_with_legacy_marker(self):
        audit.save_report(self.successful_report())
        comments = [
            {"id": 20, "user": {"login": "github-actions[bot]"}, "body": "Mentions " + audit.MARKER},
            {"id": 21, "user": {"login": "github-actions[bot]"},
             "body": "<!-- myrepo-ai-security-audit -->\nold report"},
        ]
        with patch.object(audit, "request_json", side_effect=[
                {"head": {"sha": HEAD}}, comments, {},
        ]) as api:
            audit.publish()
        self.assertTrue(api.call_args.args[0].endswith("/issues/comments/21"))
        self.assertTrue(api.call_args.args[2]["body"].startswith("<!-- ai-security-audit -->"))

    def test_publish_creates_error_comment_when_audit_did_not_run(self):
        with patch.object(audit, "request_json", side_effect=[
                {"head": {"sha": HEAD}}, [], {},
        ]) as api:
            audit.publish()
        self.assertEqual(api.call_args.args[3], "POST")
        self.assertIn("Audit incomplete", api.call_args.args[2]["body"])

    def test_run_attempt_has_no_stale_success_report(self):
        audit.save_report(self.successful_report())
        with patch.dict(os.environ, {"GITHUB_RUN_ATTEMPT": "2"}), \
                patch.object(audit, "request_json", side_effect=[
                    {"head": {"sha": HEAD}}, [], {},
                ]) as api:
            audit.publish()
        self.assertIn("Audit incomplete", api.call_args.args[2]["body"])

    def test_stale_head_does_not_update_comment(self):
        audit.save_report(self.successful_report())
        with patch.object(audit, "request_json", return_value={"head": {"sha": "c" * 40}}) as api, \
                contextlib.redirect_stdout(io.StringIO()):
            audit.publish()
        self.assertEqual(api.call_count, 1)

    def test_large_report_has_summary_comment(self):
        report = self.successful_report([finding(description="x" * 2000)] * 100)
        audit.save_report(report)
        with patch.object(audit, "request_json", side_effect=[
                {"head": {"sha": HEAD}}, [], {},
        ]) as api:
            audit.publish()
        self.assertLess(len(api.call_args.args[2]["body"]), 60_000)
        self.assertIn("Report exceeds", api.call_args.args[2]["body"])
        self.assertGreater((audit.report_directory() / "report.md").stat().st_size, 60_000)


class GitRepoCase(unittest.TestCase):
    """A throwaway repository with one committed file, app.py."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        previous = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        self.run_git("init", "--quiet", "--template=")
        self.run_git("config", "user.name", "Audit Tests")
        self.run_git("config", "user.email", "audit@example.invalid")
        self.run_git("config", "core.hooksPath", "/dev/null")
        self.run_git("config", "commit.gpgsign", "false")
        (self.root / "app.py").write_text("first\nold\nlast\n")
        self.base = self.commit()

    def run_git(self, *args):
        return subprocess.check_output(["git", *args], stderr=subprocess.PIPE).decode().strip()

    def commit(self):
        self.run_git("add", "--all")
        self.run_git("commit", "--quiet", "-m", "fixture")
        return self.run_git("rev-parse", "HEAD")


class GitDiffTests(GitRepoCase):
    def test_real_diff_includes_added_and_removed_lines(self):
        (self.root / "app.py").write_text("first\nnew\nlast\n")
        (self.root / "new file.py").write_text("new\n")
        (self.root / "image.bin").write_bytes(b"\0binary")
        head = self.commit()
        patches, anchors, binary, submodules, _ = audit.collect_diff(self.base, head)
        self.assertEqual({value["path"] for value in patches}, {"app.py", "new file.py"})
        self.assertEqual(anchors["app.py"], {"LEFT": {2}, "RIGHT": {2}})
        self.assertEqual(binary, ["image.bin"])
        self.assertEqual(submodules, [])
        diff = next(value["diff"] for value in patches if value["path"] == "app.py")
        self.assertIn("L2\t-old", diff)
        self.assertIn("R2\t+new", diff)

    def test_changed_files_get_numbered_context_within_budget(self):
        (self.root / "app.py").write_text("first\nnew\nlast\n")
        (self.root / "added.py").write_text("brand new\n")
        head = self.commit()
        patches, _, _, _, _ = audit.collect_diff(self.base, head)
        self.assertTrue(all("file" not in value for value in patches))
        by_path = {value["path"]: value for value in audit.add_context(head, patches, 1000)}
        self.assertEqual(by_path["app.py"]["file"], "1\tfirst\n2\tnew\n3\tlast\n4\t")
        self.assertNotIn("file", by_path["added.py"])  # The diff already has all of it.
        patches, _, _, _, _ = audit.collect_diff(self.base, head)
        self.assertTrue(all("file" not in v for v in audit.add_context(head, patches, 5)))
        self.assertTrue(all("file" not in v for v in audit.add_context(head, patches, 0)))

    def test_snippets_cover_nearby_lines_within_the_file(self):
        (self.root / "app.py").write_text("".join(f"line {n}\n" for n in range(1, 21)))
        head = self.commit()
        values = [finding(line=2, anchored=True), finding(line=19, anchored=True),
                  finding(line=2, side="LEFT", anchored=True),
                  finding(line=10, anchored=False), finding(line=40, anchored=True)]
        audit.add_snippets(values, self.base, head)
        self.assertEqual(values[0]["snippet"], [1, 5])
        self.assertEqual(values[1]["snippet"], [16, 20])
        self.assertEqual(values[2]["snippet"], [1, 3])  # Base app.py has three lines.
        self.assertNotIn("snippet", values[3])
        self.assertNotIn("snippet", values[4])

    def test_deleted_file_has_no_context(self):
        (self.root / "app.py").unlink()
        head = self.commit()
        patches, anchors, _, _, _ = audit.collect_diff(self.base, head)
        self.assertNotIn("file", audit.add_context(head, patches, 1000)[0])
        self.assertEqual(anchors["app.py"]["LEFT"], {1, 2, 3})

    def test_eval_fixtures_are_listed_not_reviewed(self):
        fixture = self.root / ".github" / "security-audit-eval" / "case" / "after"
        fixture.parent.mkdir(parents=True)
        fixture.write_text("os.system(user_input)\n")
        head = self.commit()
        patches, _, _, _, fixtures = audit.collect_diff(self.base, head)
        self.assertEqual(patches, [])
        self.assertEqual(fixtures, [".github/security-audit-eval/case/after"])

    def test_merge_base_diff_excludes_base_only_changes(self):
        self.run_git("checkout", "--quiet", "-b", "pr")
        (self.root / "app.py").write_text("first\nnew\nlast\n")
        head = self.commit()
        self.run_git("checkout", "--quiet", "--detach", self.base)
        (self.root / "base-only.py").write_text("base only\n")
        base = self.commit()
        patches, _, _, _, _ = audit.collect_diff(base, head)
        self.assertEqual([value["path"] for value in patches], ["app.py"])

    def test_rename_is_audited_as_delete_and_add(self):
        (self.root / "app.py").rename(self.root / "moved.py")
        head = self.commit()
        _, anchors, _, _, _ = audit.collect_diff(self.base, head)
        self.assertEqual(anchors["app.py"]["LEFT"], {1, 2, 3})
        self.assertEqual(anchors["moved.py"]["RIGHT"], {1, 2, 3})

    def test_pathspec_like_filename_is_literal(self):
        (self.root / ":odd.py").write_text("literal\n")
        head = self.commit()
        patches, anchors, _, _, _ = audit.collect_diff(self.base, head)
        self.assertEqual([value["path"] for value in patches], [":odd.py"])
        self.assertEqual(anchors[":odd.py"]["RIGHT"], {1})

    def test_oversized_file_diff_fails_without_truncating(self):
        (self.root / "app.py").write_text("large\n" * 100)
        head = self.commit()
        patches, _, _, _, _ = audit.collect_diff(self.base, head)
        with self.assertRaisesRegex(audit.AuditError, "No truncated audit"):
            audit.make_batches(patches, 100, 8)

    def test_non_utf8_text_fails(self):
        (self.root / "app.py").write_bytes(b"invalid \xff\n")
        head = self.commit()
        with self.assertRaisesRegex(audit.AuditError, "not UTF-8"):
            audit.collect_diff(self.base, head)

    def add_gitlink(self, path, commit):
        self.run_git("update-index", "--add", "--cacheinfo", f"160000,{commit},{path}")
        self.run_git("commit", "--quiet", "-m", "submodule fixture")
        return self.run_git("rev-parse", "HEAD")

    def test_submodule_changes_are_listed_not_reviewed(self):
        added = self.add_gitlink("module", self.base)
        (self.root / "app.py").write_text("first\nnew\nlast\n")
        self.run_git("add", "app.py")
        bumped = self.add_gitlink("module", added)
        patches, _, _, submodules, _ = audit.collect_diff(self.base, added)
        self.assertEqual(patches, [])
        self.assertEqual(submodules, [f"module (none..{self.base[:12]})"])
        patches, _, _, submodules, _ = audit.collect_diff(added, bumped)
        self.assertEqual([value["path"] for value in patches], ["app.py"])
        self.assertEqual(submodules, [f"module ({self.base[:12]}..{added[:12]})"])
        report = dict(AuditTests.successful_report(None), submodules_not_reviewed=submodules)
        self.assertIn("Not reviewed (submodule update)", audit.markdown(report))

    def test_submodule_type_change_fails(self):
        self.run_git("rm", "--quiet", "--cached", "app.py")
        head = self.add_gitlink("app.py", self.base)
        with self.assertRaisesRegex(audit.AuditError, "submodule type change"):
            audit.collect_diff(self.base, head)

    def test_invalid_revision_is_rejected(self):
        with self.assertRaisesRegex(audit.AuditError, "full base/head"):
            audit.collect_diff("--bad-option", self.base)


class VerificationTests(GitRepoCase):
    def test_evidence_includes_flagged_file_and_callers_only(self):
        (self.root / "app.py").write_text("def load_token(token):\n    return open(token).read()\n")
        (self.root / "main.py").write_text("from app import load_token\n"
                                           "if re.match(SAFE, t):\n    load_token(t)\n")
        (self.root / "unrelated.py").write_text("print('nothing to see')\n")
        (self.root / "big.py").write_text("load_token\n" + "x" * 5000)
        fixture = self.root / ".github" / "security-audit-eval" / "case"
        fixture.mkdir(parents=True)
        (fixture / "after").write_text("load_token(evil)\n")
        head = self.commit()
        value = finding(path="app.py", line=2,
                        description="load_token opens attacker paths; the caller may skip checks.")
        files = audit.evidence_files(head, value, 1000)
        self.assertEqual(list(files), ["app.py", "main.py"])
        self.assertTrue(files["main.py"].startswith("1\tfrom app import load_token"))
        self.assertIn("load_token", audit.search_terms(value, files["app.py"]))
        self.assertNotIn("caller", audit.search_terms(value, files["app.py"]))

    def test_small_pr_sends_every_changed_file_first(self):
        (self.root / "middleware.py").write_text('EXEMPT = ("/health", "/hub-config")\n')
        (self.root / "routes.py").write_text("def bundle():\n    return PRIVATE_KEY\n")
        (self.root / "other.py").write_text("EXEMPT = ()\n")
        head = self.commit()
        value = finding(path="middleware.py", line=1,
                        description="Adding '/hub-config' to EXEMPT skips the API key.")
        self.assertIn("/hub-config", audit.search_terms(value, "/hub-config EXEMPT"))
        files = audit.evidence_files(head, value, 10_000, ["middleware.py", "routes.py"])
        # routes.py shares no term with the finding but is part of the change.
        self.assertEqual(list(files), ["middleware.py", "routes.py", "other.py"])
        self.assertEqual(list(audit.evidence_files(head, value, 10_000)),
                         ["middleware.py", "other.py"])

    def test_large_pr_only_favours_changed_files_that_match(self):
        names = [f"f{number}.py" for number in range(audit.SMALL_PR_FILES + 2)]
        for name in names:
            (self.root / name).write_text("unrelated = 1\n")
        (self.root / "flagged.py").write_text("load_token = 1\n")
        (self.root / "changed_match.py").write_text("load_token()\n")
        (self.root / "unchanged_match.py").write_text("load_token()\n")
        head = self.commit()
        value = finding(path="flagged.py", line=1, description="load_token is unsafe.")
        changed = ["flagged.py", "changed_match.py", *names]
        self.assertEqual(list(audit.evidence_files(head, value, 10_000, changed)),
                         ["flagged.py", "changed_match.py", "unchanged_match.py"])

    def test_verify_finding_sends_finding_diff_and_evidence(self):
        (self.root / "app.py").write_text("def load_token(token):\n    return token\n")
        head = self.commit()
        verdict = {"verdict": "confirmed", "severity": "high", "confidence": 8, "reason": "app.py:2"}
        value = dict(finding(path="app.py", line=2, title="load_token issue"), anchored=True)
        with patch.object(audit, "request_completion",
                          return_value={"choices": [{"finish_reason": "stop", "message": {
                              "content": json.dumps(verdict)}}]}) as api, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audit.verify_finding("http://x/v1", "k", "m", head, value,
                                                  "the diff", 1000), verdict)
        messages = api.call_args.args[2]["messages"]
        self.assertEqual(messages[0]["content"], audit.VERIFY_PROMPT)
        sent = json.loads(messages[1]["content"])
        self.assertEqual(sent["diff"], "the diff")
        self.assertNotIn("anchored", sent["finding"])
        self.assertEqual([f["path"] for f in sent["files"]], ["app.py"])


class EvalTests(unittest.TestCase):
    def test_every_case_is_well_formed(self):
        directories = sorted(d for d in evaluation.CASES.iterdir() if d.is_dir())
        self.assertGreaterEqual(len(directories), 20)
        clean = 0
        for directory in directories:
            with self.subTest(case=directory.name):
                case, change, anchors = evaluation.load_case(directory)
                self.assertEqual(change["path"], case["path"])
                self.assertTrue(anchors["RIGHT"] or anchors["LEFT"])
                expect = case["expect"]
                if expect is None:
                    clean += 1
                    continue
                self.assertIn(expect["min_severity"], audit.SEVERITIES)
                if "lines" in expect:
                    low, high = expect["lines"]
                    self.assertTrue({low, high} <= anchors[expect["side"]],
                                    "expected lines must be changed lines")
        self.assertGreaterEqual(clean, 5)

    def test_scoring(self):
        case = {"path": "a.py", "expect": {"min_severity": "high", "side": "RIGHT", "lines": [10, 10]}}
        self.assertEqual(evaluation.score(case, [finding(path="a.py", line=12)])[0], "caught")
        self.assertEqual(evaluation.score(case, [finding(path="a.py", line=13)])[0], "missed")
        self.assertEqual(evaluation.score(case, [finding(path="a.py", line=10, severity="medium")])[0],
                         "missed")
        self.assertEqual(evaluation.score(case, [finding(path="b.py", line=10)])[0], "missed")
        clean = {"path": "a.py", "expect": None}
        self.assertEqual(evaluation.score(clean, [finding(severity="low")])[0], "clean")
        self.assertEqual(evaluation.score(clean, [finding(severity="medium")])[0], "false alarm")

    def test_main_runs_cases_through_audit_request(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
                    "LITELLM_BASE_URL": "https://local.example/v1", "LITELLM_API_KEY": "k",
                    "LITELLM_MODEL": "m", "AI_EVAL_OUTPUT": str(Path(temp) / "out.json"),
                }), patch.object(evaluation.sys, "argv",
                                 ["eval", "py-command-injection", "clean-docs-change"]), \
                patch.object(evaluation.audit, "request_findings", side_effect=[
                    [], [finding(path="backend/app/routes/diagnostics.py", line=11)],
                ]), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(evaluation.main(), 0)
            results = json.loads((Path(temp) / "out.json").read_text())
        self.assertEqual([r["outcome"] for r in results], ["clean", "caught"])
        self.assertIn("Detection:    1/1", out.getvalue())


class HTTPTests(unittest.TestCase):
    def test_openai_protocol_and_safe_failures(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, self.headers["Authorization"], json.loads(body)))
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/should-not-be-requested")
                    self.end_headers()
                    return
                if self.path == "/unauthorized":
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b"sensitive response body")
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(completion()).encode())

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            response = audit.request_json(base + "/v1/chat/completions", "fake-token", {"model": "local"})
            self.assertEqual(response, completion())
            self.assertEqual(requests[0], (
                "/v1/chat/completions", "Bearer fake-token", {"model": "local"},
            ))
            with self.assertRaisesRegex(audit.AuditError, "redirect refused"):
                audit.request_json(base + "/redirect", "fake-token", {})
            with self.assertRaisesRegex(audit.AuditError, "^API request failed with HTTP 401.$"):
                audit.request_json(base + "/unauthorized", "fake-token", {})
            self.assertNotIn("/should-not-be-requested", [item[0] for item in requests])
            with patch.object(audit, "MAX_RESPONSE_BYTES", 10), \
                    self.assertRaisesRegex(audit.AuditError, "size limit"):
                audit.request_json(base + "/v1/chat/completions", "fake-token", {})
        finally:
            server.shutdown()
            server.server_close()
            thread.join()



class StreamingTests(unittest.TestCase):
    """request_completion against a real local server speaking OpenAI-style SSE."""

    def setUp(self):
        self.requests = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, self.headers["Accept"], body))
                if self.path == "/408":
                    self.send_response(408)
                    self.end_headers()
                    self.wfile.write(b"upstream timed out with secret details")
                    return
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/elsewhere")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                try:
                    for event in STREAMS[self.path]:
                        if event == "sleep":
                            time.sleep(0.6)
                            continue
                        if isinstance(event, str) and event.startswith(":"):
                            line = event  # An SSE comment, not a data event.
                        else:
                            payload = event if isinstance(event, str) else json.dumps(event)
                            line = f"data: {payload}"
                        self.wfile.write(f"{line}\n\n".encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass  # The client stopped reading at a limit, as tested.

            def log_message(self, *args):
                pass

        answer = json.dumps({"findings": [finding()]})
        thinking = {"choices": [{"delta": {"reasoning_content": "secret-free thoughts"}}]}
        STREAMS = {
            "/ok": [
                ": keep-alive comment",
                thinking, thinking,
                {"choices": [{"delta": {"content": answer[:20]}}]},
                {"choices": [{"delta": {"content": answer[20:]}}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
                {"choices": [], "usage": {"prompt_tokens": 400, "completion_tokens": 90,
                                          "completion_tokens_details": {"reasoning_tokens": 60}}},
                "[DONE]",
            ],
            "/length": [thinking, {"choices": [{"delta": {}, "finish_reason": "length"}]}, "[DONE]"],
            "/unfinished": [{"choices": [{"delta": {"content": "{\"findings\""}}]}],
            "/garbage": ["not json"],
            "/slow": [thinking, "sleep", thinking, "sleep", thinking, "[DONE]"],
        }
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.quiet = contextlib.redirect_stdout(io.StringIO())
        self.output = self.quiet.__enter__()
        self.addCleanup(self.quiet.__exit__, None, None, None)

    def complete(self, path, timeout=30):
        return audit.request_completion(self.base + path, "fake-token", {"model": "m"}, timeout)

    def test_stream_is_assembled_without_reasoning_text(self):
        response = self.complete("/ok")
        choice = response["choices"][0]
        self.assertEqual(choice["finish_reason"], "stop")
        self.assertEqual(json.loads(choice["message"]["content"]), {"findings": [finding()]})
        self.assertNotIn("thoughts", json.dumps(response))
        self.assertEqual(audit.usage_summary(response),
                         "400 prompt / 90 completion tokens, 60 of them reasoning")
        path, accept, body = self.requests[0]
        self.assertEqual(accept, "text/event-stream")
        self.assertEqual(body, {"model": "m", "stream": True,
                                "stream_options": {"include_usage": True}})

    def test_request_findings_validates_streamed_answer(self):
        anchors = {"app.py": audit.changed_lines(DIFF)}
        stream = audit.request_completion
        # request_findings appends /chat/completions; route that to the /ok stream.
        with patch.object(audit, "request_completion", side_effect=lambda url, key, payload, timeout:
                          stream(self.base + "/ok", key, payload, timeout)):
            findings = audit.request_findings("http://unused/v1", "k", "m",
                                              [{"path": "app.py", "diff": DIFF}], anchors)
        self.assertEqual(self.requests[0][2]["max_tokens"], audit.MAX_TOKENS)
        self.assertEqual([f["severity"] for f in findings], ["high"])
        self.assertTrue(findings[0]["anchored"])

    def test_length_and_unfinished_streams_report_their_finish_reason(self):
        self.assertEqual(self.complete("/length")["choices"][0]["finish_reason"], "length")
        unfinished = self.complete("/unfinished")["choices"][0]
        self.assertIsNone(unfinished["finish_reason"])
        self.assertEqual(audit.finish_reason(unfinished), "missing")

    def test_http_errors_and_redirects_do_not_leak_bodies(self):
        with self.assertRaisesRegex(audit.AuditError, "^API request failed with HTTP 408.$"):
            self.complete("/408")
        with self.assertRaisesRegex(audit.AuditError, "redirect refused"):
            self.complete("/redirect")
        self.assertNotIn("/elsewhere", [request[0] for request in self.requests])

    def test_invalid_events_and_limits(self):
        with self.assertRaisesRegex(audit.AuditError, "invalid stream event"):
            self.complete("/garbage")
        with patch.object(audit, "MAX_STREAM_BYTES", 50), \
                self.assertRaisesRegex(audit.AuditError, "size limit"):
            self.complete("/ok")
        with patch.object(audit, "MAX_RESPONSE_BYTES", 5), \
                self.assertRaisesRegex(audit.AuditError, "size limit"):
            self.complete("/ok")

    def test_total_timeout_and_progress_logging(self):
        with self.assertRaisesRegex(audit.AuditError, r"AI_SECURITY_REQUEST_TIMEOUT \(1s\)"):
            self.complete("/slow", timeout=1)
        with patch.object(audit, "PROGRESS_SECONDS", 0.5):
            self.complete("/slow")
        self.assertIn("Model still working after", self.output.getvalue())
        self.assertIn("reasoning and 0 answer characters", self.output.getvalue())


if __name__ == "__main__":
    unittest.main()
