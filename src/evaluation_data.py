"""Load separately labeled synthetic evaluation cases for the fictional corpus."""
import hashlib
import json
from pathlib import Path

from src.retrieve_demo import DOCUMENTS

MAX_FILE_BYTES = 1024 * 1024


def normalized_query(query):
    """Normalize case and whitespace for exact-text leakage checks only."""
    return " ".join(query.casefold().split())


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("nonstandard JSON number")


def load_evaluation_file(path):
    """Return validated cases and the SHA-256 of the original UTF-8 file bytes.

synthetic_only is the file author's declaration, not automated PHI detection.
Labels must name existing fictional source IDs; [] marks an unsupported query.
"""
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("evaluation file exceeds 1 MiB")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ValueError("evaluation file must contain valid UTF-8 JSON without duplicate fields") from error
    if (not isinstance(data, dict) or set(data) != {"synthetic_only", "cases"}
            or data["synthetic_only"] is not True):
        raise ValueError("expected synthetic_only: true and cases fields only")
    rows = data["cases"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("cases must be a nonempty list")
    known_sources = {source["id"] for source in DOCUMENTS}
    seen = set()
    cases = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or set(row) != {"query", "relevant_source_ids"}:
            raise ValueError(f"case {index} requires query and relevant_source_ids fields only")
        query, labels = row["query"], row["relevant_source_ids"]
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"case {index} query must be nonempty text")
        key = normalized_query(query)
        if key in seen:
            raise ValueError(f"case {index} duplicates a normalized query")
        seen.add(key)
        if (not isinstance(labels, list) or any(not isinstance(label, str) for label in labels)
                or len(set(labels)) != len(labels) or not set(labels) <= known_sources):
            raise ValueError(f"case {index} labels must be distinct known fictional source IDs")
        cases.append((query, set(labels)))
    return tuple(cases), hashlib.sha256(raw).hexdigest()
