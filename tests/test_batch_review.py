"""Batch API and CLI regression checks using fictional questions.

Run: python -m unittest discover -s tests -p test_batch_review.py -v
"""
import copy
import json
import subprocess
import sys
import unittest

from src.batch_review import review_batch, summarize_batch


class BatchReviewTests(unittest.TestCase):
    def test_mixed_batch_preserves_order_input_and_routing(self):
        records = [
            {"id": "evidence", "query": "appeal denial", "policy_id": "demo-policy-v1"},
            {"id": "unknown", "query": "appeal denial"},
            {"id": "external", "query": "appeal denial", "policy_id": "other-policy"},
        ]
        original = copy.deepcopy(records)
        report = review_batch(records)
        self.assertEqual(records, original)
        self.assertEqual([row["id"] for row in report["results"]],
                         ["evidence", "unknown", "external"])
        self.assertEqual([row["response"]["reason"] for row in report["results"]],
                         ["candidate_evidence", "scope_unverified", "external_policy"])
        self.assertEqual(report["results"][1]["response"]["citations"], [])
        self.assertEqual(report["results"][2]["response"]["citations"], [])

    def test_empty_batch_and_invalid_records(self):
        self.assertEqual(review_batch([]), {"synthetic_only": True, "results": []})
        invalid_batches = (
            {}, [None], [{"id": " "}], [{"id": "a", "query": ""}],
            [{"id": "a", "query": "appeal"}, {"id": "a", "query": "status"}],
            [{"id": "a", "query": "appeal", "policy_id": 42}],
        )
        for records in invalid_batches:
            with self.subTest(records=records):
                with self.assertRaises(ValueError):
                    review_batch(records)

    def test_cli_serializes_complete_batch(self):
        records = [{"id": "demo", "query": "appeal denial"}]
        result = subprocess.run(
            [sys.executable, "-m", "src.batch_review"],
            input=json.dumps(records), capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout), review_batch(records))

    def test_cli_failure_emits_no_partial_report(self):
        valid = {"id": "first", "query": "appeal denial", "policy_id": "demo-policy-v1"}
        for payload in ("{", json.dumps([valid, {"id": "second"}]),
                        json.dumps([valid, valid])):
            with self.subTest(payload=payload):
                result = subprocess.run(
                    [sys.executable, "-m", "src.batch_review"],
                    input=payload, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("Invalid batch:", result.stderr)

    def test_summary_counts_requests_and_all_citations(self):
        report = {"synthetic_only": True, "results": [
            {"id": "a", "response": {"route": "evidence_review",
             "reason": "candidate_evidence", "citations": [{}, {}]}},
            {"id": "b", "response": {"route": "human_review",
             "reason": "scope_unverified", "citations": []}},
            {"id": "c", "response": {"route": "human_review",
             "reason": "scope_unverified", "citations": []}},
        ]}
        original = copy.deepcopy(report)
        self.assertEqual(summarize_batch(report), {
            "total_requests": 3,
            "by_route": {"evidence_review": 1, "human_review": 2},
            "by_reason": {"candidate_evidence": 1, "scope_unverified": 2},
            "total_citations": 2,
        })
        self.assertEqual(report, original)

    def test_empty_summary(self):
        self.assertEqual(summarize_batch(review_batch([])), {
            "total_requests": 0, "by_route": {}, "by_reason": {},
            "total_citations": 0,
        })

    def test_summary_cli_preserves_results(self):
        records = [{"id": "demo", "query": "appeal denial"}]
        result = subprocess.run(
            [sys.executable, "-m", "src.batch_review", "--summary"],
            input=json.dumps(records), capture_output=True, text=True, check=True,
        )
        expected = review_batch(records)
        expected["summary"] = summarize_batch(expected)
        self.assertEqual(json.loads(result.stdout), expected)
