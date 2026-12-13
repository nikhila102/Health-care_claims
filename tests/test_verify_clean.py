"""Test retained verification evidence using real successful and failing commands."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.verify_clean import run_checks


class VerificationReportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / "src").mkdir()
        (self.root / "src/example.py").write_text("value = 1\n", encoding="utf-8")
        self.output = self.root / "report"

    def test_success_records_logs_hashes_commands_and_sources(self):
        commands = [["-c", "import sys; print('out'); print('err', file=sys.stderr)"]]
        run_checks(sys.executable, self.root, commands, self.output)
        report = json.loads((self.output / "verification.json").read_text())
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["steps"][0]["returncode"], 0)
        self.assertEqual(report["steps"][0]["command"], [sys.executable, *commands[0]])
        log = (self.output / report["steps"][0]["log"]).read_bytes()
        self.assertIn(b"out", log)
        self.assertIn(b"err", log)
        self.assertEqual(hashlib.sha256(log).hexdigest(), report["steps"][0]["log_sha256"])
        self.assertEqual(report["source_sha256"]["src/example.py"],
                         hashlib.sha256((self.root / "src/example.py").read_bytes()).hexdigest())

    def test_failure_is_recorded_and_later_command_is_not_run(self):
        commands = [["-c", "print('failed check'); raise SystemExit(7)"],
                    ["-c", "from pathlib import Path; Path('unexpected').touch()"]]
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            run_checks(sys.executable, self.root, commands, self.output)
        self.assertEqual(caught.exception.returncode, 7)
        report = json.loads((self.output / "verification.json").read_text())
        self.assertEqual(report["status"], "failed")
        self.assertEqual(len(report["steps"]), 1)
        self.assertEqual(report["steps"][0]["returncode"], 7)
        self.assertFalse((self.root / "unexpected").exists())

    def test_existing_report_is_preserved(self):
        self.output.mkdir()
        marker = self.output / "verification.json"
        marker.write_bytes(b"previous result")
        with self.assertRaises(FileExistsError):
            run_checks(sys.executable, self.root, [], self.output)
        self.assertEqual(marker.read_bytes(), b"previous result")

    def test_failed_process_launch_is_not_reported_as_success(self):
        with self.assertRaises(OSError):
            run_checks(self.root / "missing-python", self.root, [["-V"]], self.output)
        report = json.loads((self.output / "verification.json").read_text())
        self.assertEqual(report["status"], "failed")
        self.assertIsNone(report["steps"][0]["returncode"])


if __name__ == "__main__":
    unittest.main()
