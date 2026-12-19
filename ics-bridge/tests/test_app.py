"""Unit tests for the Vikunja -> RFC 5545 ICS calendar bridge."""

from __future__ import annotations

from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
import json
import os
import sys
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app  # noqa: E402


class TestIcsHelpers(unittest.TestCase):
    def test_escape_ics_text(self) -> None:
        raw = "Line 1; with, comma\\slash\r\nLine 2\nLine 3"
        expected = r"Line 1\; with\, comma\\slash\nLine 2\nLine 3"
        self.assertEqual(app.escape_ics_text(raw), expected)

    def test_fold_ics_line_utf8_octets(self) -> None:
        # Contains multi-byte Slovak diacritics to ensure characters are never split mid-codepoint.
        long_line = "SUMMARY:[Thesis] Finálna kapitola o spracovaní dát, štatistike a vyhodnotení výsledkov 2026"
        folded = app.fold_ics_line(long_line, limit=75)
        self.assertIn("\r\n ", folded)
        parts = folded.split("\r\n")
        for idx, part in enumerate(parts):
            self.assertLessEqual(len(part.encode("utf-8")), 75)
            if idx > 0:
                self.assertTrue(part.startswith(" "))
        # Re-unfolding must reproduce the exact original string.
        unfolded = parts[0] + "".join(p[1:] for p in parts[1:])
        self.assertEqual(unfolded, long_line)

    def test_zero_date_detection(self) -> None:
        self.assertTrue(app.is_zero_date(None))
        self.assertTrue(app.is_zero_date(""))
        self.assertTrue(app.is_zero_date("0001-01-01T00:00:00Z"))
        self.assertFalse(app.is_zero_date("2026-06-15T00:00:00Z"))


class TestCalendarGeneration(unittest.TestCase):
    def test_filters_done_and_zero_dates_and_applies_exam_alarms(self) -> None:
        config = app.Config(
            vikunja_api_token="tok",
            ics_feed_token="feed",
            calendar_name="Uni Planner",
            vikunja_public_url="https://uni.example.ts.net",
        )
        projects = {
            1: "Bachelor Thesis",
            2: "Finals & Exams",
            3: "Projects & Deadlines",
        }
        tasks = [
            {
                "id": 10,
                "project_id": 1,
                "title": "Chapter 2, Draft; Intro",
                "description": "<p>Write intro</p>",
                "due_date": "2026-05-10T00:00:00Z",
                "done": False,
                "labels": [{"title": "Thesis"}],
                "priority": 4,
            },
            {
                "id": 11,
                "project_id": 2,
                "title": "Algorithms Final",
                "due_date": "2026-06-20T09:00:00Z",
                "done": False,
                "labels": [],
            },
            {
                "id": 12,
                "project_id": 3,
                "title": "Midterm Quiz",
                "due_date": "2026-04-15T14:30:00Z",
                "done": False,
                "labels": [{"title": "Exam / Final"}],
            },
            {
                "id": 13,
                "project_id": 1,
                "title": "Already finished task",
                "due_date": "2026-05-01T00:00:00Z",
                "done": True,
            },
            {
                "id": 14,
                "project_id": 3,
                "title": "Undated backlog task",
                "due_date": "0001-01-01T00:00:00Z",
                "done": False,
            },
        ]

        ics = app.build_ics_calendar(
            tasks,
            projects,
            config,
            now=datetime(2026, 4, 1, 12, 0, tzinfo=timezone.utc),
        )

        # Must use CRLF line endings everywhere.
        self.assertTrue(ics.endswith("\r\n"))
        self.assertNotIn("\n", ics.replace("\r\n", ""))

        # Unfold for structural assertions.
        unfolded = ics.replace("\r\n ", "")
        self.assertIn("BEGIN:VCALENDAR", unfolded)
        self.assertIn("END:VCALENDAR", unfolded)
        self.assertIn("UID:vikunja-task-10@uni-planner", unfolded)
        self.assertIn("UID:vikunja-task-11@uni-planner", unfolded)
        self.assertIn("UID:vikunja-task-12@uni-planner", unfolded)
        self.assertNotIn("vikunja-task-13@", unfolded)
        self.assertNotIn("vikunja-task-14@", unfolded)

        # All-day event for midnight date-only thesis task + escaping.
        self.assertIn("DTSTART;VALUE=DATE:20260510", unfolded)
        self.assertIn("DTEND;VALUE=DATE:20260511", unfolded)
        self.assertIn(r"SUMMARY:[Thesis] Chapter 2\, Draft\; Intro", unfolded)

        # Timed 1-hour event for explicit due time.
        self.assertIn("DTSTART:20260620T090000Z", unfolded)
        self.assertIn("DTEND:20260620T100000Z", unfolded)
        self.assertIn("SUMMARY:[Finals] Algorithms Final", unfolded)

        # Regular task gets 2 alarms (-P1D, -PT1H); 2 exam tasks get 3 alarms each (-P7D, -P1D, -PT2H).
        self.assertEqual(unfolded.count("BEGIN:VALARM"), 2 + 3 + 3)
        self.assertEqual(unfolded.count("TRIGGER:-P7D"), 2)
        self.assertEqual(unfolded.count("TRIGGER:-PT2H"), 2)
        self.assertEqual(unfolded.count("TRIGGER:-PT1H"), 1)


class TestPaginationAndHttp(unittest.TestCase):
    def test_pagination_across_multiple_pages(self) -> None:
        config = app.Config(vikunja_api_token="api-secret", ics_feed_token="feed-secret", per_page=2)
        requested_urls: list[str] = []

        def fake_fetcher(url: str, token: str, timeout: int):
            self.assertEqual(token, "api-secret")
            requested_urls.append(url)
            parsed = urlparse(url)
            page = int(parse_qs(parsed.query).get("page", ["1"])[0])
            if parsed.path == "/api/v1/projects":
                return ([{"id": 1, "title": "Bachelor Thesis"}], {"x-pagination-total-pages": "1"})
            if parsed.path == "/api/v1/tasks/all":
                if page == 1:
                    return (
                        [
                            {"id": 1, "project_id": 1, "title": "T1", "due_date": "2026-05-01T00:00:00Z"},
                            {"id": 2, "project_id": 1, "title": "T2", "due_date": "2026-05-02T00:00:00Z"},
                        ],
                        {"x-pagination-total-pages": "2"},
                    )
                if page == 2:
                    return (
                        [
                            {"id": 3, "project_id": 1, "title": "T3", "due_date": "2026-05-03T00:00:00Z"},
                        ],
                        {"x-pagination-total-pages": "2"},
                    )
            return ([], {})

        tasks = app.fetch_all_tasks(config, fetcher=fake_fetcher)
        projects = app.fetch_projects_map(config, fetcher=fake_fetcher)
        self.assertEqual([t["id"] for t in tasks], [1, 2, 3])
        self.assertEqual(projects, {1: "Bachelor Thesis"})
        self.assertTrue(any("page=2" in u for u in requested_urls))

    def _start_server(self, config: app.Config, fetcher):
        handler = app.make_handler(config, fetcher=fetcher)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, server.server_address[1]

    def test_http_endpoints_and_auth(self) -> None:
        config = app.Config(vikunja_api_token="api-secret", ics_feed_token="feed-secret")

        def fake_fetcher(url: str, token: str, timeout: int):
            if "/api/v1/projects" in url:
                return ([{"id": 2, "title": "Finals & Exams"}], {})
            return (
                [
                    {
                        "id": 99,
                        "project_id": 2,
                        "title": "Math Final",
                        "due_date": "2026-06-01T08:00:00Z",
                        "done": False,
                    }
                ],
                {},
            )

        server, port = self._start_server(config, fake_fetcher)
        try:
            # /health -> 200 JSON
            with urlopen(f"http://127.0.0.1:{port}/health") as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["status"], "ok")
                self.assertTrue(data["vikunja_configured"])

            # Missing token -> 401
            with self.assertRaises(HTTPError) as ctx:
                urlopen(f"http://127.0.0.1:{port}/uni.ics")
            self.assertEqual(ctx.exception.code, 401)
            ctx.exception.close()

            # Wrong token -> 401
            with self.assertRaises(HTTPError) as ctx:
                urlopen(f"http://127.0.0.1:{port}/calendar/uni.ics?token=wrong")
            self.assertEqual(ctx.exception.code, 401)
            ctx.exception.close()

            # Valid token on both /uni.ics and /calendar/uni.ics -> 200 text/calendar
            for path in ("/uni.ics", "/calendar/uni.ics"):
                with urlopen(f"http://127.0.0.1:{port}{path}?token=feed-secret") as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("text/calendar", resp.headers.get("Content-Type", ""))
                    body = resp.read().decode("utf-8")
                    self.assertIn("BEGIN:VCALENDAR", body)
                    self.assertIn("UID:vikunja-task-99@uni-planner", body)
        finally:
            server.shutdown()
            server.server_close()

    def test_returns_503_when_vikunja_api_token_unset(self) -> None:
        config = app.Config(vikunja_api_token="", ics_feed_token="feed-secret")
        server, port = self._start_server(config, lambda u, t, to: ([], {}))
        try:
            with self.assertRaises(HTTPError) as ctx:
                urlopen(f"http://127.0.0.1:{port}/uni.ics?token=feed-secret")
            self.assertEqual(ctx.exception.code, 503)
            ctx.exception.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
