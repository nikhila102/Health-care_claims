"""Experimental question-support classifier for three fictional policy passages.

Run after installing requirements.txt: python -m src.support_filter
Fits only authored training questions; evaluates the existing, separate splits.
This is a narrow lexical ML diagnostic, not semantic verification or a deployed gate.
"""
import argparse
import copy
import hashlib
import json
import platform

import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src.claims_workflow import route_question
from src.evaluate_responses import INTENT_PAIRS
from src.evaluate_workflow import CONTRAST_CASES
from src.evaluation_data import load_evaluation_file, normalized_query

# Labels mean: the three invented passages support answering this question (1)
# or do not (0). Authored examples only; no patient or employer material.
# Fixed before running the diagnostic. Evaluation questions are never fitted.
TRAIN_CASES = (
    ("List the attachments required when submitting a denial appeal", 1),
    ("Tell me the paperwork required for an appeal", 1),
    ("Name the documents to include with an appeal", 1),
    ("Is a denial notice needed with my appeal submission?", 1),
    ("What reference do I need to look up my claim?", 1),
    ("Explain how to look up the current status of a claim", 1),
    ("Tell me how to use the claim reference to check progress", 1),
    ("Which identifier helps me look up claim status?", 1),
    ("Tell me the receipt requirement for requesting reimbursement", 1),
    ("Name the proof I must supply for reimbursement", 1),
    ("Is an itemized payment receipt required to request reimbursement?", 1),
    ("List the documentation needed to request money back", 1),
    ("What is the deadline for filing my appeal?", 0),
    ("How long will the appeal review take?", 0),
    ("Can an appeal guarantee that my claim is approved?", 0),
    ("Change the denial decision on my appeal", 0),
    ("Erase my claim using the reference number", 0),
    ("Update the status of my claim now", 0),
    ("When will a claim status update turn into a payment?", 0),
    ("What does the claim status predict about approval?", 0),
    ("What is the maximum amount payable for reimbursement?", 0),
    ("How long until reimbursement arrives in my account?", 0),
    ("Change the details printed on my receipt", 0),
    ("Does a reimbursement receipt guarantee payment approval?", 0),
)


def fit_support_model():
    """Fit preprocessing and classifier on the training set only."""
    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
        ("classifier", LogisticRegression(C=1.0, solver="liblinear", random_state=42)),
    ])
    model.fit([query for query, _ in TRAIN_CASES], [label for _, label in TRAIN_CASES])
    return model


def apply_support_filter(response, accept):
    """Only suppress existing citations; never add evidence or bypass scope."""
    result = copy.deepcopy(response)
    if not accept and result["citations"]:
        result.update(route="human_review", reason="experimental_support_filter", citations=[])
    return result


def evaluate_support_filter(evaluation_file=None):
    evaluation_sha256 = None
    if evaluation_file is None:
        splits = {"intent-pairs": INTENT_PAIRS, "contrast": CONTRAST_CASES}
    else:
        cases, evaluation_sha256 = load_evaluation_file(evaluation_file)
        splits = {"external": cases}
    training_queries = {normalized_query(query) for query, _ in TRAIN_CASES}
    for cases in splits.values():
        if training_queries & {normalized_query(query) for query, _ in cases}:
            raise ValueError("training and evaluation query text overlaps")
    model = fit_support_model()
    reports = {}
    for split, cases in splits.items():
        rows = []
        predictions = model.predict([query for query, _ in cases])
        for (query, expected), prediction in zip(cases, predictions):
            response = route_question(query, scope="demo-policy")
            filtered = apply_support_filter(response, bool(prediction))
            rows.append({
                "query": query, "expected_source_ids": sorted(expected),
                "classifier_accepts": bool(prediction),
                "baseline_ids": [c["source_id"] for c in response["citations"]],
                "filtered_ids": [c["source_id"] for c in filtered["citations"]],
            })
        reports[split] = {
            "supported_cases": sum(bool(expected) for _, expected in cases),
            "unsupported_cases": sum(not expected for _, expected in cases),
            "metrics": {
                mode: {
                    "supported_with_relevant_citation": sum(
                        bool(set(row["expected_source_ids"]) & set(row[mode])) for row in rows),
                    "unsupported_with_citation": sum(
                        not row["expected_source_ids"] and bool(row[mode]) for row in rows),
                } for mode in ("baseline_ids", "filtered_ids")
            },
            "cases": rows,
        }
    training_bytes = json.dumps(TRAIN_CASES, ensure_ascii=True).encode("utf-8")
    return {
        "synthetic_only": True, "experimental_only": True,
        "training_cases": len(TRAIN_CASES),
        "training_sha256": hashlib.sha256(training_bytes).hexdigest(),
        "evaluation_file_sha256": evaluation_sha256,
        "model": {"features": "word TF-IDF unigrams and bigrams", "C": 1.0,
                  "solver": "liblinear", "random_state": 42,
                  "decision": "LogisticRegression.predict; no threshold tuning"},
        "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__},
        "splits": reports,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation-file", help="Separately labeled synthetic UTF-8 JSON file")
    args = parser.parse_args()
    try:
        report = evaluate_support_filter(args.evaluation_file)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
