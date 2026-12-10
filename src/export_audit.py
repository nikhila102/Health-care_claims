"""Export reproducible synthetic workflow audits without external dependencies.

Run from the repository root:
    python -m src.export_audit --output audit-run --min-scores 0.4 0.6 0.8
The destination must be new and its parent must already exist.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform

from src.evaluate_workflow import evaluate_workflow
from src.evidence_response import validate_min_score

SOURCE_FILES = (
    "src/export_audit.py", "src/evaluate_workflow.py",
    "src/evaluate_responses.py", "src/evaluate_retrieval.py",
    "src/claims_workflow.py", "src/evidence_response.py", "src/retrieve_demo.py",
)


def _json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def _source_hashes():
    root = Path(__file__).resolve().parents[1]
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in SOURCE_FILES}


def export_audit(output, *, min_scores=(0.4, 0.6, 0.8)):
    """Write reports and a final completion manifest, preserving prior runs.

All evaluations and serialization finish before creating the output directory.
An I/O failure may leave an incomplete directory; only a valid complete manifest
marks a finished run. Choose a new destination for a retry.
"""
    output = Path(output)
    if output.exists():
        raise FileExistsError("output already exists; choose a new directory")
    if not output.parent.is_dir():
        raise ValueError("output parent directory must exist")
    scores = tuple(min_scores)
    if not scores:
        raise ValueError("at least one cutoff is required")
    for score in scores:
        validate_min_score(score)
    if len(set(scores)) != len(scores):
        raise ValueError("cutoffs must be distinct")
    scores = tuple(float(score) for score in scores)

    sources = _source_hashes()
    artifacts = []
    entries = []
    for index, score in enumerate(scores):
        for split in ("intent-pairs", "contrast"):
            report = evaluate_workflow(split, min_score=score)
            data = _json_bytes(report)
            name = f"{index:02d}-{split}.json"
            artifacts.append((name, data))
            entries.append({"file": name, "split": split, "min_score": score,
                            "sha256": hashlib.sha256(data).hexdigest()})
    if _source_hashes() != sources:
        raise RuntimeError("source files changed during evaluation; rerun from a stable checkout")
    manifest = {
        "schema_version": 1, "complete": True, "synthetic_only": True,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.system(),
        "min_scores": list(scores), "source_sha256": sources, "reports": entries,
    }
    manifest_data = _json_bytes(manifest)
    output.mkdir()  # Exclusive creation also protects against a concurrent writer.
    for name, data in artifacts:
        with (output / name).open("xb") as destination:
            destination.write(data)
    with (output / "manifest.json").open("xb") as destination:
        destination.write(manifest_data)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-scores", type=float, nargs="+", default=[0.4, 0.6, 0.8])
    args = parser.parse_args()
    try:
        manifest = export_audit(args.output, min_scores=args.min_scores)
    except (ValueError, OSError, RuntimeError) as error:
        parser.error(str(error))
    print(f"Saved {len(manifest['reports'])} reports and manifest.json to {args.output}")


if __name__ == "__main__":
    main()
