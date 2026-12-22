import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import monitor


class FakeResponse:
    status = 204

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class MonitorTests(unittest.TestCase):
    def test_load_sites_accepts_valid_config(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "sites.json"
            config.write_text(json.dumps({"sites": [{"name": "Docs", "url": "https://example.com"}]}))
            self.assertEqual(monitor.load_sites(config), [monitor.Site("Docs", "https://example.com")])

    @patch("monitor.urlopen", return_value=FakeResponse())
    def test_check_site_marks_2xx_response_up(self, mocked_urlopen):
        result = monitor.check_site(monitor.Site("Docs", "https://example.com"), timeout=5)
        self.assertEqual(result.status, "up")
        self.assertEqual(result.status_code, 204)
        mocked_urlopen.assert_called_once()

    @patch("monitor.urlopen", side_effect=HTTPError("https://example.com", 503, "Unavailable", {}, None))
    def test_check_site_marks_http_errors_down(self, mocked_urlopen):
        result = monitor.check_site(monitor.Site("Docs", "https://example.com"), timeout=5)
        self.assertEqual(result.status, "down")
        self.assertEqual(result.status_code, 503)

    def test_report_calculates_uptime_and_average_time(self):
        history = [
            {"name": "Docs", "url": "https://example.com", "status": "up", "response_time_ms": 100},
            {"name": "Docs", "url": "https://example.com", "status": "down", "response_time_ms": 300},
        ]
        report = monitor.render_report(history)
        self.assertIn("50.0%", report)
        self.assertIn("200 ms", report)
        self.assertIn("DOWN", report)


if __name__ == "__main__":
    unittest.main()
