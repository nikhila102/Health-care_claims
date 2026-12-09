"""WSGI boundary tests and a real loopback HTTP request using fictional inputs."""
import io
import json
from http.client import HTTPConnection
import threading
import unittest
from unittest.mock import patch
from wsgiref.simple_server import make_server

from src.api import MAX_BODY_BYTES, application
from src.policy_context import route_with_policy


def request(body=b"{}", *, path="/review", method="POST", content_type="application/json",
            length=None):
    environ = {"PATH_INFO": path, "REQUEST_METHOD": method,
               "CONTENT_TYPE": content_type,
               "CONTENT_LENGTH": str(len(body)) if length is None else length,
               "wsgi.input": io.BytesIO(body)}
    captured = {}
    def start_response(status, headers):
        captured.update(status=status, headers=dict(headers))
    output = b"".join(application(environ, start_response))
    return captured, json.loads(output)


class ApiTests(unittest.TestCase):
    def test_policy_routes_match_python_interface(self):
        for policy_id in (None, "demo-policy-v1", "another-policy"):
            with self.subTest(policy_id=policy_id):
                payload = {"query": "appeal denial", "policy_id": policy_id}
                meta, result = request(json.dumps(payload).encode())
                self.assertEqual(meta["status"], "200 OK")
                self.assertEqual(result, route_with_policy(**payload))
                self.assertEqual(meta["headers"]["Cache-Control"], "no-store")
                self.assertEqual(meta["headers"]["Content-Type"],
                                 "application/json; charset=utf-8")

    def test_missing_policy_metadata_requires_human_review(self):
        _, result = request(b'{"query":"appeal denial"}')
        self.assertEqual(result["reason"], "scope_unverified")
        self.assertEqual(result["citations"], [])

    def test_health_unknown_paths_and_methods(self):
        meta, result = request(path="/health", method="GET")
        self.assertEqual(meta["status"], "200 OK")
        self.assertEqual(result, {"synthetic_only": True, "status": "ok"})
        meta, _ = request(path="/missing")
        self.assertEqual(meta["status"], "404 Not Found")
        meta, _ = request(method="GET")
        self.assertEqual(meta["status"], "405 Method Not Allowed")
        self.assertEqual(meta["headers"]["Allow"], "POST")

    def test_json_rejects_invalid_bytes_duplicates_and_nonstandard_numbers(self):
        for body in (b"{", b"\xff", b'{"query":NaN}',
                     b'{"query":"a","query":"b"}',
                     b'{"policy_id":"demo-policy-v1","policy_id":"other"}'):
            with self.subTest(body=body), patch("src.api.route_with_policy") as route:
                meta, result = request(body)
                self.assertEqual(meta["status"], "400 Bad Request")
                self.assertEqual(result["error"], "invalid_json")
                route.assert_not_called()

    def test_schema_rejects_scope_override_and_invalid_values(self):
        for payload in ([], {}, {"query": ""}, {"query": 42},
                        {"query": "appeal", "policy_id": False},
                        {"query": "appeal", "scope": "demo-policy"}):
            with self.subTest(payload=payload):
                meta, result = request(json.dumps(payload).encode())
                self.assertEqual(meta["status"], "422 Unprocessable Entity")
                self.assertNotIn("citations", result)

    def test_media_type_and_body_limits_fail_before_routing(self):
        cases = (
            ({"content_type": "text/plain"}, "415"),
            ({"length": ""}, "411"),
            ({"length": "abc"}, "400"),
            ({"length": "-1"}, "400"),
            ({"length": str(MAX_BODY_BYTES + 1)}, "413"),
            ({"length": "10"}, "400"),
        )
        for options, status in cases:
            with self.subTest(options=options), patch("src.api.route_with_policy") as route:
                meta, _ = request(**options)
                self.assertTrue(meta["status"].startswith(status))
                route.assert_not_called()

    def test_live_http_request_matches_workflow(self):
        with make_server("127.0.0.1", 0, application) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                payload = {"query": "appeal denial", "policy_id": "demo-policy-v1"}
                connection.request("POST", "/review", body=json.dumps(payload),
                                   headers={"Content-Type": "application/json"})
                response = connection.getresponse()
                raw = response.read()
                self.assertEqual(response.status, 200)
                self.assertEqual(int(response.getheader("Content-Length")), len(raw))
                self.assertEqual(json.loads(raw), route_with_policy(**payload))
            finally:
                connection.close()
                server.shutdown()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
