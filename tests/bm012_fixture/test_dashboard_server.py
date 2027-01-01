import http.client
import json
import unittest

from dashboard_server import API_PATH, MAX_RESPONSE, fixture_dashboard


def get(port, path, *, method="GET", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


class DashboardServerTest(unittest.TestCase):
    def test_serves_only_redacted_synthetic_snapshot(self):
        with fixture_dashboard() as port:
            status, headers, body = get(port, API_PATH)
            self.assertEqual(status, 200)
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(headers["Content-Type"], "application/json")
            self.assertLess(len(body), MAX_RESPONSE)
            self.assertNotIn(b"token", body)
            self.assertEqual([row["id"] for row in json.loads(body)["hosts"]],
                             ["sample-ghost", "sample-battlestation"])
            empty = json.loads(get(port, API_PATH + "?scenario=empty")[2])
            self.assertFalse(any(host["readings"] for host in empty["hosts"]))

    def test_only_the_allowlisted_preview_page_is_served(self):
        with fixture_dashboard() as port:
            status, headers, body = get(port, "/")
            self.assertEqual(status, 200)
            self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
            self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
            self.assertIn(b"Synthetic preview", body)
            self.assertEqual(get(port, "/index.html")[0], 404)
            css_status, css_headers, css = get(port, "/style.css")
            self.assertEqual(css_status, 200)
            self.assertEqual(css_headers["Content-Type"], "text/css; charset=utf-8")
            self.assertIn(b"repeat(2, minmax(0, 1fr))", css)

    def test_rejects_nonmatching_host_post_paths_and_unbounded_queries(self):
        with fixture_dashboard() as port:
            self.assertEqual(get(port, API_PATH, headers={"Host": "other.invalid"})[0], 403)
            self.assertEqual(get(port, API_PATH, method="POST")[0], 405)
            self.assertEqual(get(port, "/../../README.md")[0], 404)
            for query in ("?", "?scenario=", "?scenario=empty&scenario=healthy",
                          "?scenario=unknown", "?%73cenario=empty"):
                with self.subTest(query=query):
                    self.assertEqual(get(port, API_PATH + query)[0], 400)

    def test_marks_an_unavailable_or_oversized_snapshot_as_unavailable(self):
        for supplier in (lambda _: None, lambda _: {"oversized": "x" * MAX_RESPONSE}):
            with fixture_dashboard(supplier) as port:
                self.assertEqual(get(port, API_PATH)[0], 503)
