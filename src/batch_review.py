"""Route a JSON batch of fictional questions read from stdin.

Run from the repository root with Python 3.10+:
    python -m src.batch_review < questions.json
    python -m src.batch_review --summary < questions.json

Input is a JSON list, for example:
[{"id": "demo-1", "query": "appeal denial", "policy_id": "demo-policy-v1"}]

Use fictional questions only. Policy IDs must be verified by the calling
application. Output is emitted after every record succeeds. Invalid input
produces an error on stderr and a nonzero exit code.
"""
import argparse
from collections import Counter
import json
import sys

from src.policy_context import route_with_policy


def review_batch(records):
    """Preserve record order and IDs while routing each question."""
    if not isinstance(records, list):
        raise ValueError("input must be a JSON list")
    results = []
    seen_ids = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"record {index} must be an object")
        record_id = record.get("id")
        if not isinstance(record_id, str) or not record_id.strip():
            raise ValueError(f"record {index} requires a nonempty text id")
        if record_id in seen_ids:
            raise ValueError(f"record {index} has a duplicate id")
        seen_ids.add(record_id)
        response = route_with_policy(
            record.get("query"), policy_id=record.get("policy_id")
        )
        results.append({"id": record_id, "response": response})
    return {"synthetic_only": True, "results": results}


def summarize_batch(report):
    """Count review workload by route and reason from a completed batch."""
    responses = [row["response"] for row in report["results"]]
    return {
        "total_requests": len(responses),
        "by_route": dict(sorted(Counter(row["route"] for row in responses).items())),
        "by_reason": dict(sorted(Counter(row["reason"] for row in responses).items())),
        "total_citations": sum(len(row["citations"]) for row in responses),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true",
                        help="Include routing counts alongside the completed results")
    args = parser.parse_args()
    try:
        report = review_batch(json.load(sys.stdin))
        if args.summary:
            report["summary"] = summarize_batch(report)
    except (ValueError, TypeError) as error:
        print(f"Invalid batch: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
