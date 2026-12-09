"""Local-only WSGI integration demo for fictional claims questions.

Run: python -m src.api --port 8000
Uses the standard library development server, bound to 127.0.0.1 only.
Policy IDs are unverified demo inputs, not authenticated policy ownership.
"""
import argparse
import json
from wsgiref.simple_server import make_server

from src.policy_context import route_with_policy

MAX_BODY_BYTES = 16 * 1024


def _object_without_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("nonstandard JSON number")


def application(environ, start_response):
    """Serve GET /health and POST /review; no persistence or external calls."""
    def respond(status, payload, extra_headers=()):
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        start_response(status, [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
            *extra_headers,
        ])
        return [body]

    def error(status, code):
        return respond(status, {"synthetic_only": True, "error": code})

    path = environ.get("PATH_INFO", "")
    method = environ.get("REQUEST_METHOD", "")
    allowed = {"/health": "GET", "/review": "POST"}
    if path not in allowed:
        return error("404 Not Found", "not_found")
    if method != allowed[path]:
        return respond("405 Method Not Allowed",
                       {"synthetic_only": True, "error": "method_not_allowed"},
                       [("Allow", allowed[path])])
    if path == "/health":
        return respond("200 OK", {"synthetic_only": True, "status": "ok"})

    media_type = environ.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        return error("415 Unsupported Media Type", "application_json_required")
    length_header = environ.get("CONTENT_LENGTH", "")
    if not length_header:
        return error("411 Length Required", "content_length_required")
    try:
        length = int(length_header)
    except ValueError:
        return error("400 Bad Request", "invalid_content_length")
    if length < 0:
        return error("400 Bad Request", "invalid_content_length")
    if length > MAX_BODY_BYTES:
        return error("413 Content Too Large", "body_too_large")

    raw = environ["wsgi.input"].read(length)
    if len(raw) != length:
        return error("400 Bad Request", "incomplete_body")
    try:
        request = json.loads(raw.decode("utf-8"),
                             object_pairs_hook=_object_without_duplicates,
                             parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        return error("400 Bad Request", "invalid_json")
    if not isinstance(request, dict) or set(request) - {"query", "policy_id"}:
        return error("422 Unprocessable Entity", "invalid_request_fields")
    try:
        result = route_with_policy(request.get("query"), policy_id=request.get("policy_id"))
    except ValueError:
        return error("422 Unprocessable Entity", "invalid_query_or_policy_id")
    return respond("200 OK", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    with make_server("127.0.0.1", args.port, application) as server:
        print(f"Fictional-data demo at http://127.0.0.1:{args.port}; Ctrl+C to stop", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
