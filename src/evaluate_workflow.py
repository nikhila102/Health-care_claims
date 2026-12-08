"""Compare claims routing under verified, external, and unknown policy scope.

Run from the repository root: python -m src.evaluate_workflow
Requires only Python. Uses authored fictional cases from the intent-pair audit.
Use --split contrast for a separate diagnostic written after the workflow was fixed.
"""
import argparse
import json

from src.claims_workflow import route_question
from src.evaluate_responses import INTENT_PAIRS
from src.evidence_response import validate_min_score


# Authored before running this split; labels describe only the three fictional
# passages. No retrieval or routing rules were tuned against these questions.
CONTRAST_CASES = (
    # Direct and paraphrased requests supported by the fictional corpus.
    ("Which supporting documents go with a denial appeal?", {"demo-appeal"}),
    ("What paperwork is needed to challenge a rejected claim?", {"demo-appeal"}),
    ("What identifier is used to check the status of a claim?", {"demo-status"}),
    ("Where can I see progress using my claim reference?", {"demo-status"}),
    ("What type of receipt must I provide for reimbursement?", {"demo-receipt"}),
    ("What payment record must accompany a request to be paid back?", {"demo-receipt"}),
    # Deadlines, outcomes, and actions absent from those passages.
    ("How many days do I have to send supporting documents for an appeal?", set()),
    ("Will my denial appeal be approved if I attach documents?", set()),
    ("Use my claim reference to delete the claim status record", set()),
    ("Which claim status means the payment will arrive tomorrow?", set()),
    ("What reimbursement amount does an itemized receipt guarantee?", set()),
    ("Replace the merchant name on my itemized receipt for reimbursement", set()),
)


def evaluate_workflow(split="intent-pairs", *, min_score=0.4):
    splits = {"intent-pairs": INTENT_PAIRS, "contrast": CONTRAST_CASES}
    if split not in splits:
        raise ValueError(f"Unknown workflow split: {split}")
    validate_min_score(min_score)
    rows = []
    for scope in ("demo-policy", "external", "unknown"):
        for query, relevant_ids in splits[split]:
            expected_ids = sorted(relevant_ids) if scope == "demo-policy" else []
            result = route_question(query, scope=scope, min_score=min_score)
            cited_ids = [citation["source_id"] for citation in result["citations"]]
            rows.append({
                "query": query,
                "scope": scope,
                "expected_source_ids": expected_ids,
                "cited_source_ids": cited_ids,
                "route": result["route"],
                "reason": result["reason"],
            })

    unsupported = [row for row in rows if not row["expected_source_ids"]]
    supported = [row for row in rows if row["expected_source_ids"]]
    return {
        "synthetic_only": True,
        "split": split,
        "min_score": min_score,
        "supported_cases": len(supported),
        "supported_with_relevant_citation": sum(
            bool(set(row["expected_source_ids"]).intersection(row["cited_source_ids"]))
            for row in supported
        ),
        "supported_with_irrelevant_citation": sum(
            bool(set(row["cited_source_ids"]) - set(row["expected_source_ids"]))
            for row in supported
        ),
        "unsupported_cases_by_scope": {
            scope: {
                "cases": sum(row["scope"] == scope for row in unsupported),
                "with_citations": sum(
                    row["scope"] == scope and bool(row["cited_source_ids"])
                    for row in unsupported
                ),
            }
            for scope in ("demo-policy", "external", "unknown")
        },
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("intent-pairs", "contrast"),
                        default="intent-pairs")
    parser.add_argument("--min-score", type=float, default=0.4,
                        help="Inclusive lexical evidence cutoff in [0, 1] (default: 0.4)")
    args = parser.parse_args()
    try:
        report = evaluate_workflow(args.split, min_score=args.min_score)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, allow_nan=False))
