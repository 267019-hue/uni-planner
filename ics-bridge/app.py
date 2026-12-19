"""Zero-dependency Vikunja -> RFC 5545 ICS calendar bridge."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
import hmac
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_PORT = 8080
DEFAULT_PER_PAGE = 100
DEFAULT_CALENDAR_NAME = "University Planner"
DEFAULT_TIMEZONE = "Europe/Bratislava"
DEFAULT_REGULAR_ALARMS = ("-P1D", "-PT1H")
DEFAULT_EXAM_ALARMS = ("-P7D", "-P1D", "-PT2H")
FEED_PATHS = frozenset({"/uni.ics", "/calendar/uni.ics"})

PROJECT_TAG_MAP = {
    "finals & exams": "Finals",
    "bachelor thesis": "Thesis",
    "projects & deadlines": "Project",
}

_ZERO_DATE_PREFIX = "0001-01-01"
_RFC5545_DURATION_RE = re.compile(r"^-?P(?:\d+D)?(?:T(?:\d+H)?(?:\d+M)?(?:\d+S)?)?$")
_PRIORITY_MAP = {
    5: 1,  # Urgent / Do Now
    4: 3,  # High
    3: 5,  # Medium
    2: 7,  # Low
    1: 9,  # Very low
}


def parse_alarm_list(raw: str | None, fallback: tuple[str, ...]) -> tuple[str, ...]:
    """Parse a comma-separated list of RFC 5545 VALARM trigger durations."""
    if raw is None or not raw.strip():
        return fallback
    items: list[str] = []
    for part in raw.split(","):
        trigger = part.strip()
        if trigger and _RFC5545_DURATION_RE.match(trigger):
            items.append(trigger)
    return tuple(items) if items else fallback


@dataclass(frozen=True)
class Config:
    vikunja_url: str = "http://vikunja:3456"
    vikunja_public_url: str = ""
    vikunja_api_token: str = ""
    ics_feed_token: str = ""
    calendar_name: str = DEFAULT_CALENDAR_NAME
    timezone_name: str = DEFAULT_TIMEZONE
    default_alarms: tuple[str, ...] = field(default_factory=lambda: DEFAULT_REGULAR_ALARMS)
    exam_alarms: tuple[str, ...] = field(default_factory=lambda: DEFAULT_EXAM_ALARMS)
    port: int = DEFAULT_PORT
    per_page: int = DEFAULT_PER_PAGE
    request_timeout: int = 15

    @classmethod
    def from_env(cls) -> "Config":
        vikunja_url = (
            os.environ.get("VIKUNJA_INTERNAL_URL")
            or os.environ.get("VIKUNJA_URL")
            or "http://vikunja:3456"
        ).rstrip("/")
        port_raw = os.environ.get("PORT", str(DEFAULT_PORT)).strip()
        try:
            port = int(port_raw)
        except ValueError:
            port = DEFAULT_PORT
        return cls(
            vikunja_url=vikunja_url,
            vikunja_public_url=os.environ.get("VIKUNJA_PUBLIC_URL", "").strip().rstrip("/"),
            vikunja_api_token=os.environ.get("VIKUNJA_API_TOKEN", "").strip(),
            ics_feed_token=os.environ.get("ICS_FEED_TOKEN", "").strip(),
            calendar_name=os.environ.get("ICS_CALENDAR_NAME", DEFAULT_CALENDAR_NAME).strip()
            or DEFAULT_CALENDAR_NAME,
            timezone_name=os.environ.get("TZ", DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE,
            default_alarms=parse_alarm_list(
                os.environ.get("ICS_DEFAULT_ALARMS"), DEFAULT_REGULAR_ALARMS
            ),
            exam_alarms=parse_alarm_list(os.environ.get("ICS_EXAM_ALARMS"), DEFAULT_EXAM_ALARMS),
            port=port,
        )


def resolve_tz(tz_name: str) -> tzinfo:
    """Resolve an IANA timezone name, falling back to UTC if unavailable."""
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return timezone.utc


def escape_ics_text(value: str) -> str:
    """Escape text according to RFC 5545 Section 3.3.11."""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return (
        normalized.replace("\\", "\\\\")
        .replace(";", r"\;")
        .replace(",", r"\,")
        .replace("\n", r"\n")
    )


def fold_ics_line(line: str, limit: int = 75) -> str:
    """Fold an ICS content line to at most `limit` UTF-8 octets per line."""
    encoded = line.encode("utf-8")
    if len(encoded) <= limit:
        return line

    chunks: list[str] = []
    current_bytes = 0
    current_chars: list[str] = []
    max_len = limit

    for ch in line:
        ch_bytes = ch.encode("utf-8")
        if current_chars and current_bytes + len(ch_bytes) > max_len:
            chunks.append("".join(current_chars))
            current_chars = [ch]
            current_bytes = len(ch_bytes)
            # Continuation lines carry a leading single space (1 octet).
            max_len = limit - 1
        else:
            current_chars.append(ch)
            current_bytes += len(ch_bytes)

    if current_chars:
        chunks.append("".join(current_chars))

    return "\r\n ".join(chunks)


def is_zero_date(raw: Any) -> bool:
    """Return True if a Vikunja date field is empty or the 0001-01-01 sentinel."""
    if not raw or not isinstance(raw, str):
        return True
    return raw.strip().startswith(_ZERO_DATE_PREFIX)


def parse_iso_datetime(raw: Any) -> datetime | None:
    """Parse an ISO 8601 timestamp string into an aware UTC datetime."""
    if is_zero_date(raw):
        return None
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def is_all_day_due(dt_utc: datetime, tz: tzinfo) -> bool:
    """Treat UTC-midnight or local-midnight due timestamps as all-day events."""
    if dt_utc.hour == 0 and dt_utc.minute == 0 and dt_utc.second == 0:
        return True
    dt_local = dt_utc.astimezone(tz)
    return dt_local.hour == 0 and dt_local.minute == 0 and dt_local.second == 0


def format_project_tag(project_name: str) -> str:
    """Return a concise display tag for a project title."""
    cleaned = project_name.strip()
    if not cleaned:
        return ""
    return PROJECT_TAG_MAP.get(cleaned.lower(), cleaned)


def extract_label_titles(task: dict[str, Any]) -> list[str]:
    labels = task.get("labels")
    if not isinstance(labels, list):
        return []
    titles: list[str] = []
    for label in labels:
        if isinstance(label, dict):
            title = str(label.get("title", "")).strip()
            if title:
                titles.append(title)
    return titles


def is_exam_task(task: dict[str, Any], project_name: str) -> bool:
    """Return True when a task belongs to Finals & Exams or carries Exam / Final label."""
    if project_name.strip().lower() == "finals & exams":
        return True
    for label_title in extract_label_titles(task):
        if label_title.strip().lower() == "exam / final":
            return True
    return False


def format_utc_timestamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def strip_html(text: str) -> str:
    """Lightly strip simple HTML tags that Vikunja rich text descriptions may contain."""
    if "<" not in text:
        return text
    cleaned = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"</p\s*>", "\n\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    return cleaned.strip()


def _http_get_json(
    url: str,
    api_token: str,
    timeout: int,
) -> tuple[Any, dict[str, str]]:
    req = Request(
        url,
        headers={
            "Authorization": f"Bearer {api_token}",
            "Accept": "application/json",
            "User-Agent": "uni-planner-ics-bridge/1.0",
        },
        method="GET",
    )
    with urlopen(req, timeout=timeout) as resp:
        raw_body = resp.read().decode("utf-8")
        headers = {k.lower(): v for k, v in resp.headers.items()}
        data = json.loads(raw_body) if raw_body else []
        return data, headers


HttpFetcher = Callable[[str, str, int], tuple[Any, dict[str, str]]]


def _fetch_paginated_list(
    base_url: str,
    path: str,
    api_token: str,
    per_page: int,
    timeout: int,
    fetcher: HttpFetcher,
    max_pages: int = 100,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    page = 1

    while page <= max_pages:
        query = urlencode({"page": page, "per_page": per_page})
        url = f"{base_url}{path}?{query}"
        payload, headers = fetcher(url, api_token, timeout)
        if not isinstance(payload, list) or not payload:
            break

        items.extend(entry for entry in payload if isinstance(entry, dict))

        total_pages_raw = headers.get("x-pagination-total-pages")
        if total_pages_raw is not None:
            try:
                total_pages = int(total_pages_raw)
                if page >= total_pages:
                    break
            except ValueError:
                pass
        elif len(payload) < per_page:
            break

        page += 1

    return items


def fetch_projects_map(
    config: Config,
    fetcher: HttpFetcher = _http_get_json,
) -> dict[int, str]:
    """Fetch Vikunja projects and map project_id -> title."""
    projects = _fetch_paginated_list(
        config.vikunja_url,
        "/api/v1/projects",
        config.vikunja_api_token,
        config.per_page,
        config.request_timeout,
        fetcher,
    )
    mapping: dict[int, str] = {}
    for proj in projects:
        proj_id = proj.get("id")
        title = str(proj.get("title", "")).strip()
        if isinstance(proj_id, int) and title:
            mapping[proj_id] = title
    return mapping


def fetch_all_tasks(
    config: Config,
    fetcher: HttpFetcher = _http_get_json,
) -> list[dict[str, Any]]:
    """Fetch all Vikunja tasks across every page."""
    return _fetch_paginated_list(
        config.vikunja_url,
        "/api/v1/tasks/all",
        config.vikunja_api_token,
        config.per_page,
        config.request_timeout,
        fetcher,
    )


def build_ics_calendar(
    tasks: list[dict[str, Any]],
    projects_map: dict[int, str],
    config: Config,
    now: datetime | None = None,
) -> str:
    """Convert Vikunja tasks into an RFC 5545 iCalendar string with CRLF endings."""
    tz = resolve_tz(config.timezone_name)
    dtstamp = format_utc_timestamp(now or datetime.now(timezone.utc))

    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//University Planner//Vikunja ICS Bridge//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_ics_text(config.calendar_name)}",
        f"X-WR-TIMEZONE:{escape_ics_text(config.timezone_name)}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
    ]

    for task in tasks:
        if task.get("done") is True:
            continue

        due_dt = parse_iso_datetime(task.get("due_date"))
        if due_dt is None:
            continue

        task_id = task.get("id")
        if task_id is None:
            continue

        raw_title = str(task.get("title", "")).strip() or f"Task #{task_id}"
        project_id = task.get("project_id")
        project_name = projects_map.get(project_id, "") if isinstance(project_id, int) else ""
        tag = format_project_tag(project_name)
        summary = f"[{tag}] {raw_title}" if tag else raw_title
        escaped_summary = escape_ics_text(summary)

        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:vikunja-task-{task_id}@uni-planner")
        lines.append(f"DTSTAMP:{dtstamp}")

        updated_dt = parse_iso_datetime(task.get("updated"))
        if updated_dt is not None:
            lines.append(f"LAST-MODIFIED:{format_utc_timestamp(updated_dt)}")

        if is_all_day_due(due_dt, tz):
            if due_dt.hour == 0 and due_dt.minute == 0 and due_dt.second == 0:
                event_date = due_dt.date()
            else:
                event_date = due_dt.astimezone(tz).date()
            next_date = event_date + timedelta(days=1)
            lines.append(f"DTSTART;VALUE=DATE:{event_date.strftime('%Y%m%d')}")
            lines.append(f"DTEND;VALUE=DATE:{next_date.strftime('%Y%m%d')}")
        else:
            lines.append(f"DTSTART:{format_utc_timestamp(due_dt)}")
            lines.append(f"DTEND:{format_utc_timestamp(due_dt + timedelta(hours=1))}")

        lines.append(f"SUMMARY:{escaped_summary}")

        description_parts: list[str] = []
        raw_desc = strip_html(str(task.get("description") or "").strip())
        if raw_desc:
            description_parts.append(raw_desc)
        if project_name:
            description_parts.append(f"Project: {project_name}")
        labels = extract_label_titles(task)
        if labels:
            description_parts.append(f"Labels: {', '.join(labels)}")
        if config.vikunja_public_url:
            description_parts.append(f"Link: {config.vikunja_public_url}/tasks/{task_id}")

        if description_parts:
            lines.append(f"DESCRIPTION:{escape_ics_text(chr(10).join(description_parts))}")

        if labels:
            escaped_cats = ",".join(escape_ics_text(lbl) for lbl in labels)
            lines.append(f"CATEGORIES:{escaped_cats}")

        priority = task.get("priority")
        if isinstance(priority, int) and priority in _PRIORITY_MAP:
            lines.append(f"PRIORITY:{_PRIORITY_MAP[priority]}")

        alarms = config.exam_alarms if is_exam_task(task, project_name) else config.default_alarms
        for trigger in alarms:
            lines.append("BEGIN:VALARM")
            lines.append("ACTION:DISPLAY")
            lines.append(f"TRIGGER:{trigger}")
            lines.append(f"DESCRIPTION:{escaped_summary}")
            lines.append("END:VALARM")

        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")

    folded_lines = [fold_ics_line(line) for line in lines]
    return "\r\n".join(folded_lines) + "\r\n"


def make_handler(
    config: Config,
    fetcher: HttpFetcher = _http_get_json,
) -> type[BaseHTTPRequestHandler]:
    """Create a request handler class bound to the provided config and fetcher."""

    class BridgeRequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "vikunja_configured": bool(config.vikunja_api_token),
                        "feed_token_configured": bool(config.ics_feed_token),
                    },
                )
                return

            if path not in FEED_PATHS:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return

            if not config.ics_feed_token:
                self._send_json(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {
                        "error": "ICS_FEED_TOKEN is not configured.",
                        "hint": "Set ICS_FEED_TOKEN in your .env file and restart ics-bridge.",
                    },
                )
                return

            query = parse_qs(parsed.query, keep_blank_values=True)
            provided_token = (query.get("token") or [""])[0]
            if not hmac.compare_digest(provided_token, config.ics_feed_token):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid or missing token"})
                return

            if not config.vikunja_api_token:
                self._send_json(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    {
                        "error": "VIKUNJA_API_TOKEN is not configured.",
                        "hint": (
                            "Create an API token in Vikunja (Settings -> API Tokens), "
                            "set VIKUNJA_API_TOKEN in .env, and restart ics-bridge."
                        ),
                    },
                )
                return

            try:
                projects_map = fetch_projects_map(config, fetcher=fetcher)
                tasks = fetch_all_tasks(config, fetcher=fetcher)
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    {"error": f"Failed to fetch tasks from Vikunja: {exc}"},
                )
                return

            ics_body = build_ics_calendar(tasks, projects_map, config).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header("Content-Disposition", 'inline; filename="uni.ics"')
            self.send_header("Content-Length", str(len(ics_body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(ics_body)

        def log_message(self, format: str, *args: Any) -> None:
            # Avoid logging full query strings containing ICS_FEED_TOKEN.
            safe_path = urlparse(self.path).path
            sys_stderr_msg = f"{self.address_string()} - {self.command} {safe_path}\n"
            import sys

            sys.stderr.write(sys_stderr_msg)

    return BridgeRequestHandler


def main() -> None:
    config = Config.from_env()
    handler_cls = make_handler(config)
    server = ThreadingHTTPServer(("0.0.0.0", config.port), handler_cls)
    print(f"ics-bridge listening on 0.0.0.0:{config.port} (vikunja={config.vikunja_url})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
