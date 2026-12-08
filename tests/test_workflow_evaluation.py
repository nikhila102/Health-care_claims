"""Check audit accounting independently of the lexical retriever's scores."""
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from src.evaluate_workflow import CONTRAST_CASES, evaluate_workflow
from src.evaluate_responses import INTENT_PAIRS
from src.evaluate_retrieval import CASES, CHALLENGE_CASES


class WorkflowEvaluationTests(unittest.TestCase):
    def test_contrast_labels_and_separation(self):
        queries = [query for query, _ in CONTRAST_CASES]
        self.assertEqual(len(queries), 12)
        self.assertEqual(len(set(queries)), 12)
        self.assertEqual(sum(bool(ids) for _, ids in CONTRAST_CASES), 6)
        previous = {query for query, _ in (*INTENT_PAIRS, *CASES, *CHALLENGE_CASES)}
        self.assertFalse(set(queries) & previous)
        self.assertEqual(set().union(*(ids for _, ids in CONTRAST_CASES)),
                         {"demo-appeal", "demo-status", "demo-receipt"})

    def test_relevant_and_irrelevant_citations_are_counted_separately(self):
        cases = (("supported", {"relevant"}), ("missed", {"relevant"}),
                 ("unsupported", set()))
        def fake_route(query, *, scope, min_score):
            # A supported response can contain both a correct and a wrong source.
            ids = ["relevant", "wrong"] if query == "supported" else ["wrong"]
            if query == "missed":
                ids = []
            return {"route": "evidence_review", "reason": "candidate_evidence",
                    "citations": [{"source_id": source} for source in ids]}
        with patch("src.evaluate_workflow.INTENT_PAIRS", cases), patch(
            "src.evaluate_workflow.route_question", side_effect=fake_route
        ):
            report = evaluate_workflow()
        self.assertEqual(report["supported_cases"], 2)
        self.assertEqual(report["supported_with_relevant_citation"], 1)
        self.assertEqual(report["supported_with_irrelevant_citation"], 1)
        self.assertEqual(report["unsupported_cases_by_scope"], {
            "demo-policy": {"cases": 1, "with_citations": 1},
            "external": {"cases": 3, "with_citations": 2},
            "unknown": {"cases": 3, "with_citations": 2},
        })

    def test_contrast_scope_isolation(self):
        report = evaluate_workflow("contrast")
        self.assertEqual(len(report["cases"]), 36)
        self.assertEqual(report["supported_cases"], 6)
        for scope in ("external", "unknown"):
            self.assertEqual(report["unsupported_cases_by_scope"][scope],
                             {"cases": 12, "with_citations": 0})
            rows = [row for row in report["cases"] if row["scope"] == scope]
            self.assertTrue(all(row["route"] == "human_review" for row in rows))

    def test_cli_is_repeatable_and_default_remains_intent_pairs(self):
        command = [sys.executable, "-m", "src.evaluate_workflow", "--split", "contrast"]
        first = subprocess.run(command, capture_output=True, text=True, check=True)
        second = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(json.loads(first.stdout), evaluate_workflow("contrast"))
        self.assertEqual(evaluate_workflow()["split"], "intent-pairs")
        self.assertEqual(evaluate_workflow()["supported_cases"], 3)

    def test_unknown_split_rejected_before_routing(self):
        with patch("src.evaluate_workflow.route_question") as route:
            with self.assertRaises(ValueError):
                evaluate_workflow("missing")
            route.assert_not_called()
        result = subprocess.run(
            [sys.executable, "-m", "src.evaluate_workflow", "--split", "missing"],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")

    def test_cutoff_is_forwarded_for_every_case_and_recorded(self):
        response = {"route": "human_review", "reason": "no_evidence", "citations": []}
        with patch("src.evaluate_workflow.route_question", return_value=response) as route:
            report = evaluate_workflow("contrast", min_score=0.75)
        self.assertEqual(report["min_score"], 0.75)
        self.assertEqual(route.call_count, 36)
        self.assertTrue(all(call.kwargs["min_score"] == 0.75
                            for call in route.call_args_list))
        self.assertEqual(report["supported_with_relevant_citation"], 0)

    def test_invalid_cutoff_rejected_without_routing_or_cli_report(self):
        with patch("src.evaluate_workflow.route_question") as route:
            for value in (True, None, "0.4", -0.1, 1.1, float("nan"), float("inf")):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    evaluate_workflow(min_score=value)
            route.assert_not_called()
        for value in ("nan", "inf", "-0.1", "1.1"):
            result = subprocess.run(
                [sys.executable, "-m", "src.evaluate_workflow", "--min-score", value],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("min_score must be", result.stderr)


if __name__ == "__main__":
    unittest.main()
