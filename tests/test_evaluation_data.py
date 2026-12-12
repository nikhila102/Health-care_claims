"""Exercise separately labeled evaluation input and leakage protection."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src.evaluation_data import MAX_FILE_BYTES, load_evaluation_file
from src.support_filter import TRAIN_CASES, evaluate_support_filter


class EvaluationDataTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "evaluation.json"

    def write(self, cases):
        self.path.write_text(json.dumps({"synthetic_only": True, "cases": cases}), encoding="utf-8")

    def test_valid_labels_preserve_queries_and_fingerprint_original_bytes(self):
        self.write([
            {"query": "Describe the needed appeal attachments", "relevant_source_ids": ["demo-appeal"]},
            {"query": "What is the claim payment date?", "relevant_source_ids": []},
        ])
        cases, digest = load_evaluation_file(self.path)
        self.assertEqual(cases[0], ("Describe the needed appeal attachments", {"demo-appeal"}))
        self.assertEqual(cases[1][1], set())
        self.assertEqual(digest, hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_invalid_schema_labels_and_duplicate_queries(self):
        bad_cases = [[], [None], [{"query": "x"}],
                     [{"query": 1, "relevant_source_ids": []}],
                     [{"query": " ", "relevant_source_ids": []}],
                     [{"query": "x", "relevant_source_ids": "demo-appeal"}],
                     [{"query": "x", "relevant_source_ids": [False]}],
                     [{"query": "x", "relevant_source_ids": ["unknown"]}],
                     [{"query": "x", "relevant_source_ids": ["demo-appeal", "demo-appeal"]}],
                     [{"query": "Same  Query", "relevant_source_ids": []},
                      {"query": " same\tquery ", "relevant_source_ids": []}]]
        for cases in bad_cases:
            with self.subTest(cases=cases):
                self.write(cases)
                with self.assertRaises(ValueError):
                    load_evaluation_file(self.path)

    def test_invalid_json_declarations_and_file_size(self):
        for raw in (b"\xff", b"{", b'{"synthetic_only":true,"synthetic_only":false,"cases":[]}',
                    b'{"synthetic_only":false,"cases":[]}', b'{"cases":[]}',
                    b'{"synthetic_only":true,"cases":NaN}', b"x" * (MAX_FILE_BYTES + 1)):
            with self.subTest(prefix=raw[:30]):
                self.path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    load_evaluation_file(self.path)

    def test_training_overlap_normalizes_internal_whitespace_before_fitting(self):
        query = "\t" + "  ".join(TRAIN_CASES[0][0].upper().split()) + "\n"
        self.write([{"query": query, "relevant_source_ids": []}])
        with patch("src.support_filter.fit_support_model") as fit:
            with self.assertRaisesRegex(ValueError, "overlaps"):
                evaluate_support_filter(self.path)
            fit.assert_not_called()

    def test_cli_external_only_report_and_invalid_input_has_no_report(self):
        self.write([
            {"query": "Describe the needed appeal attachments", "relevant_source_ids": ["demo-appeal"]},
            {"query": "What is the claim payment date?", "relevant_source_ids": []},
        ])
        command = [sys.executable, "-m", "src.support_filter", "--evaluation-file", str(self.path)]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report, evaluate_support_filter(self.path))
        self.assertEqual(set(report["splits"]), {"external"})
        self.assertEqual(report["training_cases"], 24)
        self.assertEqual(report["evaluation_file_sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.path.write_text("{", encoding="utf-8")
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
