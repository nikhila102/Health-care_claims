"""Check data separation, train-only preprocessing, and evidence preservation."""
import copy
import unittest
from unittest.mock import patch

from src.claims_workflow import route_question
from src.support_filter import (
    TRAIN_CASES, apply_support_filter, evaluate_support_filter, fit_support_model,
)


class SupportFilterTests(unittest.TestCase):
    def test_training_labels_and_train_only_vocabulary(self):
        self.assertEqual(len(TRAIN_CASES), 24)
        self.assertEqual(sum(label for _, label in TRAIN_CASES), 12)
        self.assertEqual(len({query for query, _ in TRAIN_CASES}), 24)
        model = fit_support_model()
        words = model.named_steps["tfidf"].vocabulary_
        self.assertNotIn("merchant", words)  # Occurs in the contrast split only.
        before = dict(words)
        model.predict(["merchant qzxholdoutonly"])
        self.assertEqual(words, before)
        self.assertNotIn("qzxholdoutonly", words)

    def test_filter_only_removes_and_does_not_mutate(self):
        response = route_question("appeal denial", scope="demo-policy")
        original = copy.deepcopy(response)
        accepted = apply_support_filter(response, True)
        self.assertEqual(accepted, response)
        accepted["citations"].clear()
        self.assertEqual(response, original)
        rejected = apply_support_filter(response, False)
        self.assertEqual(rejected["route"], "human_review")
        self.assertEqual(rejected["citations"], [])
        self.assertEqual(response, original)
        for scope in ("unknown", "external"):
            scoped = route_question("appeal denial", scope=scope)
            for decision in (True, False):
                self.assertEqual(apply_support_filter(scoped, decision), scoped)

    def test_overlap_is_rejected_before_fitting(self):
        with patch("src.support_filter.INTENT_PAIRS", ((TRAIN_CASES[0][0], set()),)), patch(
            "src.support_filter.fit_support_model"
        ) as fit:
            with self.assertRaisesRegex(ValueError, "overlaps"):
                evaluate_support_filter()
            fit.assert_not_called()

    def test_evaluation_is_repeatable_and_never_adds_citations(self):
        report = evaluate_support_filter()
        self.assertEqual(report, evaluate_support_filter())
        self.assertTrue(report["experimental_only"])
        for name, split in report["splits"].items():
            self.assertEqual(len(split["cases"]), 6 if name == "intent-pairs" else 12)
            for row in split["cases"]:
                self.assertTrue(set(row["filtered_ids"]) <= set(row["baseline_ids"]))
        # No required accuracy gain: regressions and lost evidence must remain visible.

    def test_audit_exposes_all_reject_and_all_accept_behavior(self):
        class ConstantModel:
            def __init__(self, value):
                self.value = value

            def predict(self, queries):
                return [self.value] * len(queries)

        for decision in (0, 1):
            with patch("src.support_filter.fit_support_model", return_value=ConstantModel(decision)):
                report = evaluate_support_filter()
            for split in report["splits"].values():
                expected = split["metrics"]["baseline_ids"] if decision else {
                    "supported_with_relevant_citation": 0, "unsupported_with_citation": 0,
                }
                self.assertEqual(split["metrics"]["filtered_ids"], expected)


if __name__ == "__main__":
    unittest.main()
