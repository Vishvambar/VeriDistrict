import json
import unittest
from fractions import Fraction

from app import app
from veridistrict.crypto import canonical, digest, verify
from veridistrict.education import verify_pack


class HostedTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def run_case(self, name):
        response = self.client.post("/api/scenario", json={"scenario": name})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store)
        result = response.get_json()
        self.assertTrue(result["pass"])
        self.assertEqual(result["scenario"], name)
        state = result["state"]
        self.assertTrue(state["events"])
        for receipt in state["receipts"]:
            payload = receipt.copy()
            signature = payload.pop("signature")
            self.assertTrue(verify(state["receipt_public_key"], canonical(payload), signature))
            self.assertNotEqual(payload["provider"], payload["auditor"])
        for forbidden in ("private_key", "grant-", "SYN-", "FICTIONAL-", "example.invalid", "student_id"):
            self.assertNotIn(forbidden, response.get_data(as_text=True))
        return result

    def test_health_and_methods(self):
        self.assertEqual(self.client.get("/api/health").json, {"status": "ok", "mode": "deterministic"})
        self.assertEqual(self.client.get("/api/scenario").status_code, 405)
        self.assertEqual(self.client.post("/api/health").status_code, 405)
        self.assertEqual(self.client.post("/action").status_code, 404)

    def test_invalid_inputs(self):
        for body in ('', '{', 'null', '[]', '{}', '{"scenario":"normal","scenario":"bad-work"}',
                     '{"scenario":"normal","dataset":"class-1"}', '{"scenario":[]}',
                     '{"scenario":1}', '{"scenario":"llm-demo"}', '{"scenario":" normal"}',
                     '{"scenario":"run-all"}', b'\xff'):
            with self.subTest(body=body):
                response = self.client.post("/api/scenario", data=body, content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(set(response.json), {"error"})
        valid = {"scenario": "normal"}
        self.assertEqual(self.client.post("/api/scenario?x=1", json=valid).status_code, 400)
        self.assertEqual(self.client.post("/api/scenario", data=json.dumps(valid)).status_code, 415)
        self.assertEqual(self.client.post("/api/scenario", json=valid,
                                         headers={"Content-Encoding": "gzip"}).status_code, 415)
        oversized = self.client.post("/api/scenario", data=' ' * 256 + json.dumps(valid),
                                     content_type="application/json")
        self.assertEqual(oversized.status_code, 413)

    def test_isolated_runs(self):
        a, b = [self.run_case("normal")["state"] for _ in range(2)]
        self.assertNotEqual(a["receipt_public_key"], b["receipt_public_key"])
        self.assertTrue({t["id"] for t in a["tasks"]}.isdisjoint(t["id"] for t in b["tasks"]))
        for state in (a, b):
            self.assertEqual(state["receipt_count"], 6)
            self.assertEqual(state["events"][0]["seq"], 1)

    def test_normal(self):
        result = self.run_case("normal")
        self.assertEqual(len(result["datasets"]), 6)
        self.assertTrue(all(item["receipt_signature_verified"] for item in result["datasets"]))
        state = result["state"]
        hashes = {r["artifact_hash"] for r in state["receipts"] if r["verdict"] == "ACCEPTED"}
        for task in state["tasks"]:
            self.assertEqual(verify_pack(task["result"], task["summary"]), [])
            self.assertIn(digest(task["result"]), hashes)

    def test_impersonation(self):
        result = self.run_case("impersonation")
        self.assertEqual(result["spoof"]["code"], "INVALID_SIGNATURE")
        self.assertEqual(result["replay"]["code"], "REPLAY_DETECTED")
        self.assertEqual(result["score_before"], result["score_after_attack"])

    def test_fake_reviews(self):
        result = self.run_case("fake-reviews")
        self.assertEqual((result["rejected"], result["submitted"]), (40, 40))
        self.assertEqual(result["score_before"], result["score_after_attack"])

    def test_bad_work(self):
        result = self.run_case("bad-work")
        self.assertEqual(result["score_before"], .75)
        self.assertEqual(result["score_after_attack"], float(Fraction(3, 7)))
        first, second = result["failover"]
        self.assertNotEqual(first["provider"], second["provider"])
        self.assertEqual(first["receipt"]["verdict"], "REJECTED")
        self.assertIn("WRONG_ANSWER_1", first["receipt"]["reasons"])
        self.assertEqual(second["receipt"]["verdict"], "ACCEPTED")

    def test_human_stop(self):
        result = self.run_case("human-stop")
        for field in ("stop", "late_result", "redispatch"):
            self.assertEqual(result[field]["code"], "TASK_CANCELLED")
        self.assertEqual(result["state"]["receipt_count"], 0)
        self.assertEqual(result["score_before"], result["score_after"])
