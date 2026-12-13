"""Install pinned dependencies in a temporary venv and run the repository checks.

Use --report-dir NEW_DIRECTORY to retain logs and a verification manifest.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import venv


def run_checks(python, root, commands, report_dir=None):
    """Run sequential checks, stopping on failure and optionally retaining evidence."""
    if report_dir is None:
        for arguments in commands:
            subprocess.run([str(python), *arguments], cwd=root, check=True)
        return
    report_dir = Path(report_dir)
    report_dir.mkdir()  # Never overwrite a previous verification run.
    paths = [root / "requirements.txt", root / "src/medical-cost-personal-datasets.ipynb"]
    for directory in ("src", "scripts", "tests"):
        paths.extend((root / directory).rglob("*.py"))
    manifest = {
        "schema_version": 1, "status": "running",
        "python_version": platform.python_version(), "platform": platform.system(),
        "source_sha256": {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(set(paths)) if path.is_file()},
        "steps": [],
    }
    def save():
        (report_dir / "verification.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    save()
    try:
        for index, arguments in enumerate(commands):
            command = [str(python), *map(str, arguments)]
            log_name = f"step-{index:02d}.log"
            step = {"command": command, "log": log_name, "returncode": None}
            manifest["steps"].append(step)
            save()
            with (report_dir / log_name).open("xb") as log:
                result = subprocess.run(command, cwd=root, stdout=log, stderr=subprocess.STDOUT)
            step["returncode"] = result.returncode
            step["log_sha256"] = hashlib.sha256((report_dir / log_name).read_bytes()).hexdigest()
            save()
            result.check_returncode()
    except (OSError, subprocess.CalledProcessError) as error:
        manifest.update(status="failed", error=str(error))
        save()
        raise
    manifest["status"] = "passed"
    save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path,
                        help="New directory for logs, source hashes, and pass/fail summary")
    args = parser.parse_args()
    report_dir = args.report_dir.resolve() if args.report_dir else None
    if report_dir is not None and (report_dir.exists() or not report_dir.parent.is_dir()):
        parser.error("report directory must be new and its parent must exist")
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="healthcare-check-") as directory:
        environment = Path(directory) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        commands = [
            ["-m", "pip", "install", "-r", str(root / "requirements.txt")],
            ["-m", "pip", "check"],
            ["-m", "unittest", "discover", "-s", "tests", "-v"],
            ["-m", "src.evaluate_retrieval", "--compare", "--split", "challenge"],
            ["src/evaluate_synthetic.py", "--seed", "42"],
            ["-m", "src.evaluate_workflow"],
            ["-m", "src.evaluate_intent", "--split", "original"],
            ["-m", "src.evaluate_intent", "--split", "paraphrases"],
            ["-m", "src.evaluate_normalization", "--split", "development"],
            ["-m", "src.evaluate_normalization", "--split", "fresh"],
            ["-m", "src.evaluate_workflow", "--split", "contrast"],
            ["-m", "src.support_filter"],
            ["-m", "src.export_audit", "--output",
             str((report_dir if report_dir else Path(directory)) / "audit-bundle")],
        ]
        run_checks(python, root, commands, report_dir)
        if report_dir:
            print(f"Verification passed; retained results in {report_dir}")

if __name__ == "__main__":
    main()
