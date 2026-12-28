import json
import unittest
from contextlib import redirect_stdout
from fractions import Fraction
from io import StringIO
from unittest.mock import patch

from veridistrict.__main__ import llm_demo
from veridistrict.agents import Network
from veridistrict.crypto import canonical, digest, verify
from veridistrict.education import build_pack, rational, verify_pack
from veridistrict.planner import LocalPlanner, MODEL

ROWS = [[1, 2, 3, 4], [1, 3, 2, 5], [3, 7, 1, 6], [2, 3, 5, 9], [7, 8, 4, 11]]
VALID = json.dumps({"pairs": ROWS})


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.network = Network()
        self.addCleanup(self.network.close)
        self.assignment = self.network.prepare("class-4")
        self.summary = self.assignment["summary"]
        self.vendor = self.network.agents[self.assignment["provider"]]
        self.planner = LocalPlanner()
        http = patch("veridistrict.planner.HTTPConnection")
        self.http = http.start()
        self.addCleanup(http.stop)
        self.client = self.http.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.reply(VALID)

    def reply(self, content):
        self.response.read.return_value = json.dumps(
            {"model": MODEL, "response": content, "done": True}).encode()

    def assert_fallback(self):
        actual = self.vendor.produce(self.assignment, planner=self.planner)
        self.assertEqual(self.planner.mode, "fallback")
        self.assertTrue(self.planner.reason)
        self.assertEqual(actual, build_pack(self.summary, self.vendor.owner))

    def test_actual_choices_signed_and_audited(self):
        result = self.network.complete(self.assignment, planner=self.planner)
        self.assertEqual(self.planner.mode, "llm")
        pack = result["artifact"]
        self.assertEqual(verify_pack(pack, self.summary), [])
        for (a, b, c, d), ex in zip(ROWS, pack["exercises"], strict=True):
            self.assertEqual(rational(ex["left"]), Fraction(a, b))
            self.assertEqual(rational(ex["right"]), Fraction(c, d))
            self.assertEqual(rational(ex["answer"]), Fraction(a, b) / Fraction(c, d))
        receipt = result["history"][0]["receipt"].copy()
        self.assertEqual(receipt["provider"], self.vendor.id)
        self.assertEqual(receipt["auditor"], self.network.auditor.id)
        self.assertEqual(receipt["verdict"], "ACCEPTED")
        self.assertEqual(receipt["artifact_hash"], digest(pack))
        sig = receipt.pop("signature")
        self.assertTrue(verify(self.network.gateway.signer.public_key, canonical(receipt), sig))

    def test_one_local_request_only_target_stats(self):
        self.network.complete(self.assignment, planner=self.planner)
        self.http.assert_called_once_with("127.0.0.1", 11434, timeout=40)
        self.client.request.assert_called_once()
        method, path, body, headers = self.client.request.call_args.args
        self.assertEqual((method, path), ("POST", "/api/generate"))
        self.assertEqual(headers, {"Content-Type": "application/json"})
        self.assertIn("fraction_divide", body)
        self.assertEqual(json.loads(body)["options"]["temperature"], 0)
        for token in ("student_id", "SYN-", "FICTIONAL", "example.invalid", "private",
                      "grant-", "task-", "agent:", "attempt-", "class-4", self.summary["source_hash"]):
            self.assertNotIn(token, body)

    def test_no_http_default_or_attack(self):
        self.network.run()
        self.network.complete(self.assignment, malicious_provider=self.vendor.id, planner=self.planner)
        self.http.assert_not_called()

    def test_both_vendors(self):
        for vendor in self.network.vendors:
            pack = vendor.produce(self.assignment, planner=LocalPlanner())
            self.assertEqual(rational(pack["exercises"][0]["left"]), Fraction(1, 2))

    def test_duplicate_and_equivalent(self):
        for row in (ROWS[0], [2, 4, 6, 8]):
            self.reply(json.dumps({"pairs": ROWS[:-1] + [row]}))
            self.assert_fallback()

    def test_zero_denominators_divisor_types_and_bounds(self):
        for row in ([1, 0, 1, 2], [1, 2, 1, 0], [1, 2, 0, 3], [True, 2, 1, 2],
                    [1, 2, 3, -1], [13, 1, 2, 3], [1.0, 3, 1, 2], [1, 2, 3]):
            with self.subTest(row=row):
                self.reply(json.dumps({"pairs": ROWS[:-1] + [row]}))
                self.assert_fallback()

    def test_malformed_json_or_shape(self):
        for value in ("{", "null", VALID + " text", json.dumps({"pairs": ROWS[:-1]}),
                      json.dumps({"pairs": ROWS + [ROWS[0]]}), '{"pairs":[],' + VALID[1:]):
            self.reply(value)
            self.assert_fallback()
        for raw in (b"{", b"[]", b"x" * 16385):
            self.response.read.return_value = raw
            self.assert_fallback()

    def test_untrusted_text_never_logged(self):
        self.reply(json.dumps({"pairs": ROWS, "metadata": "private@example.invalid"}))
        result = self.network.complete(self.assignment, planner=self.planner)
        self.assertEqual(self.planner.mode, "fallback")
        self.assertEqual(result["history"][0]["receipt"]["verdict"], "ACCEPTED")
        self.assertNotIn("private@example.invalid", json.dumps(self.network.gateway.snapshot()))
        self.assertNotIn("private@example.invalid", self.planner.reason)

    def test_timeout_and_unavailable(self):
        for error in (TimeoutError(), ConnectionRefusedError()):
            self.client.getresponse.side_effect = error
            self.assert_fallback()
            self.client.close.assert_called()

    def test_no_redirect(self):
        self.response.status = 302
        self.assert_fallback()
        self.client.request.assert_called_once()

    def test_cli_reports_origin_separately_from_verdict(self):
        for content, mode in ((VALID, "llm"), ("bad", "fallback")):
            self.reply(content)
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(llm_demo("class-1", True), 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report["mode"], mode)
            self.assertEqual(report["verdict"], "ACCEPTED")
            self.assertTrue(report["receipt_valid"])
            self.assertEqual(report["receipt"]["artifact_hash"], digest(report["artifact"]))
            if mode == "llm":
                self.assertEqual(report["pairs"], ROWS)

    def sequence(self, *contents):
        self.response.read.side_effect = [
            json.dumps({"model": MODEL, "response": text, "done": True}).encode()
            for text in contents
        ]

    def test_initial_valid_no_revision(self):
        self.sequence(VALID)
        self.network.complete(self.assignment, planner=self.planner)
        self.assertEqual(self.planner.attempts, [{"stage": "initial", "valid": True}])
        self.client.request.assert_called_once()
        body = json.loads(self.client.request.call_args.args[2])
        self.assertEqual(body["format"]["properties"]["pairs"]["maxItems"], 5)
        self.assertNotIn("Validation error", body["prompt"])

    def test_revised_operands_only_signed_once(self):
        duplicate = json.dumps({"pairs": ROWS[:-1] + [[2, 4, 6, 8]]})
        revised = list(reversed(ROWS))
        self.sequence(duplicate, json.dumps({"pairs": revised}))
        result = self.network.complete(self.assignment, planner=self.planner)
        first, second = self.planner.attempts
        self.assertEqual(first, {"stage": "initial", "error": "row 5 duplicates row 1 after reduction (1/2, 3/4)"})
        self.assertEqual(second, {"stage": "revision", "valid": True})
        initial, retry = [json.loads(c.args[2]) for c in self.client.request.call_args_list]
        self.assertEqual(initial["format"], retry["format"])
        self.assertIn(first["error"], retry["prompt"])
        self.assertLess(self.http.call_args.kwargs["timeout"], 40)
        self.assertEqual(self.planner.mode, "llm")
        for row, ex in zip(revised, result["artifact"]["exercises"], strict=True):
            self.assertEqual(rational(ex["left"]), Fraction(*row[:2]))
            self.assertEqual(rational(ex["right"]), Fraction(*row[2:]))
        state = self.network.gateway.snapshot()
        self.assertEqual(state["receipt_count"], 1)
        self.assertEqual(state["receipts"][0]["verdict"], "ACCEPTED")
        self.assertEqual(state["receipts"][0]["artifact_hash"], digest(result["artifact"]))
        self.assertNotIn(first["error"], json.dumps(state))

    def test_invalid_revision_stops_at_two_and_sanitizes_feedback(self):
        self.sequence("private@example.invalid", json.dumps({"pairs": ROWS[:-1]}))
        self.assert_fallback()
        self.assertEqual(self.client.request.call_count, 2)
        self.assertEqual(self.planner.attempts, [
            {"stage": "initial", "error": "malformed JSON"},
            {"stage": "revision", "error": "expected five rows"}])
        body = self.client.request.call_args.args[2]
        self.assertIn("malformed JSON", body)
        self.assertNotIn("private@example.invalid", body)

    def test_no_revision_on_transport_or_envelope_failure(self):
        self.response.read.side_effect = [ConnectionRefusedError(), TimeoutError(), b"{}"]
        for count in range(1, 4):
            self.assert_fallback()
            self.assertEqual(self.client.request.call_count, count)

    def test_stop_between_attempts_prevents_revision_and_receipt(self):
        def stop_during_read(size):
            self.network.gateway.stop(self.assignment["task"])
            return json.dumps({"model": MODEL, "response": "{}", "done": True}).encode()

        self.response.read.side_effect = stop_during_read
        result = self.network.complete(self.assignment, planner=self.planner)
        self.assertEqual(result["status"], "TASK_CANCELLED")
        self.client.request.assert_called_once()
        self.assertEqual(self.network.gateway.snapshot()["receipt_count"], 0)

    def test_malicious_failover_keeps_penalty_without_planning(self):
        result = self.network.complete(self.assignment, malicious_provider=self.vendor.id,
                                       planner=self.planner)
        self.http.assert_not_called()
        first, second = result["history"]
        self.assertEqual(first["receipt"]["verdict"], "REJECTED")
        self.assertEqual(second["receipt"]["verdict"], "ACCEPTED")
        self.assertNotEqual(first["provider_id"], second["provider_id"])
        self.assertEqual(self.network.gateway.score(self.vendor.id)[2], 1)

    def test_total_budget_rejects_late_revision(self):
        import time

        def delayed_reply(size):
            if self.client.request.call_count == 1:
                text = "{"
            else:
                time.sleep(0.12)
                text = VALID
            return json.dumps({"model": MODEL, "response": text, "done": True}).encode()

        self.response.read.side_effect = delayed_reply
        with patch("veridistrict.planner.BUDGET", 0.1):
            self.assert_fallback()
        self.assertEqual(self.client.request.call_count, 2)
        self.assertEqual(self.planner.attempts[-1], {"stage": "revision", "error": "Ollama timeout"})

    def test_no_generation_after_stop(self):
        self.network.gateway.stop(self.assignment["task"])
        result = self.network.complete(self.assignment, planner=self.planner)
        self.assertEqual(result["status"], "TASK_CANCELLED")
        self.http.assert_not_called()
        self.assertEqual(result["history"], [])
