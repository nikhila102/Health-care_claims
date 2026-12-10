"""Validate artifact integrity, repeatability, and failure behavior."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src.evaluate_workflow import evaluate_workflow
from src.export_audit import SOURCE_FILES, export_audit


class ExportAuditTests(unittest.TestCase):
    def test_real_reports_hashes_and_repeatable_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            first, second = Path(directory) / "first", Path(directory) / "second"
            manifest = export_audit(first)
            self.assertTrue(manifest["complete"])
            self.assertTrue(manifest["synthetic_only"])
            self.assertEqual(len(manifest["reports"]), 6)
            self.assertEqual(len(list(first.iterdir())), 7)
            self.assertEqual(json.loads((first / "manifest.json").read_bytes()), manifest)
            for entry in manifest["reports"]:
                raw = (first / entry["file"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["sha256"])
                self.assertEqual(json.loads(raw), evaluate_workflow(
                    entry["split"], min_score=entry["min_score"]))
            root = Path(__file__).resolve().parents[1]
            self.assertEqual(set(manifest["source_sha256"]), set(SOURCE_FILES))
            for name, digest in manifest["source_sha256"].items():
                self.assertEqual(hashlib.sha256((root / name).read_bytes()).hexdigest(), digest)
            export_audit(second)
            for file in first.iterdir():
                self.assertEqual(file.read_bytes(), (second / file.name).read_bytes())

    def test_existing_directory_preserved_without_evaluation(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "run"
            output.mkdir()
            sentinel = output / "manifest.json"
            sentinel.write_bytes(b"previous run")
            with patch("src.export_audit.evaluate_workflow") as evaluate:
                with self.assertRaises(FileExistsError):
                    export_audit(output)
                evaluate.assert_not_called()
            self.assertEqual(sentinel.read_bytes(), b"previous run")
            self.assertEqual(list(output.iterdir()), [sentinel])

    def test_invalid_cutoffs_do_not_create_output_or_evaluate(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "run"
            with patch("src.export_audit.evaluate_workflow") as evaluate:
                for scores in ([], [True], [float("nan")], [float("inf")],
                               [-0.1], [1.1], [0.4, 0.4]):
                    with self.subTest(scores=scores), self.assertRaises(ValueError):
                        export_audit(output, min_scores=scores)
                    self.assertFalse(output.exists())
                evaluate.assert_not_called()

    def test_evaluation_or_source_change_failure_has_no_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "run"
            with patch("src.export_audit.evaluate_workflow", side_effect=RuntimeError("failed")):
                with self.assertRaises(RuntimeError):
                    export_audit(output)
            self.assertFalse(output.exists())
            with patch("src.export_audit._source_hashes", side_effect=[{"a": "old"}, {"a": "new"}]):
                with self.assertRaisesRegex(RuntimeError, "source files changed"):
                    export_audit(output)
            self.assertFalse(output.exists())

    def test_cli_custom_cutoff_and_rejected_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "run"
            command = [sys.executable, "-m", "src.export_audit", "--output", str(output),
                       "--min-scores", "0.6"]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertIn("Saved 2 reports", result.stdout)
            original = (output / "manifest.json").read_bytes()
            self.assertEqual(json.loads(original)["min_scores"], [0.6])
            retry = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(retry.returncode, 2)
            self.assertEqual(retry.stdout, "")
            self.assertEqual((output / "manifest.json").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
