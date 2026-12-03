"""Regression checks for optional fictional vocabulary normalization."""
import unittest

from src.retrieve_demo import DOCUMENTS, retrieve


class NormalizationTests(unittest.TestCase):
    def test_aliases_recover_sources_without_rewriting_quotes(self):
        sources = {row["id"]: row["text"] for row in DOCUMENTS}
        for query, expected in (("appealing", "demo-appeal"),
                                ("reimbursed", "demo-receipt"),
                                ("receipts", "demo-receipt")):
            with self.subTest(query=query):
                self.assertEqual(retrieve(query, ignore_common=True), [])
                matches = retrieve(query, ignore_common=True, normalize_terms=True)
                self.assertEqual(matches[0]["id"], expected)
                self.assertEqual(matches[0]["text"], sources[expected])

    def test_normalization_happens_before_common_term_filter(self):
        # "requires" is boilerplate, including when entered as "require".
        self.assertEqual(
            retrieve("require", ignore_common=True, normalize_terms=True), []
        )

    def test_optional_mode_preserves_default_and_supported_cutoff(self):
        query = "appealing reimbursed receipts"
        self.assertEqual(retrieve(query), retrieve(query, normalize_terms=False))
        matches = retrieve(query, normalize_terms=True)
        self.assertEqual(retrieve(query, k=1, normalize_terms=True), matches[:1])
        self.assertEqual(matches, retrieve(query, normalize_terms=True))
        self.assertEqual(retrieve("xyzzy", normalize_terms=True), [])
