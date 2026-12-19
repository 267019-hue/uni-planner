#!/usr/bin/env python3
"""Idempotent Vikunja REST API bootstrap script for the Balanced Uni Template."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Balanced Uni Template definition
# ---------------------------------------------------------------------------

PROJECTS: list[dict[str, Any]] = [
    {
        "title": "Bachelor Thesis",
        "description": "Thesis research, writing milestones, supervisor reviews, and submission.",
        "hex_color": "8b5cf6",
        "buckets": [
            {"title": "Backlog"},
            {"title": "Research & Reading"},
            {"title": "Writing & Code"},
            {"title": "Supervisor Review"},
            {"title": "Done", "is_done_bucket": True},
        ],
    },
    {
        "title": "Finals & Exams",
        "description": "Exam preparation, study blocks, practice exams, and final dates.",
        "hex_color": "ef4444",
        "buckets": [
            {"title": "Not Started"},
            {"title": "Studying"},
            {"title": "Practice Exams"},
            {"title": "Exam Ready", "is_done_bucket": True},
        ],
    },
    {
        "title": "Projects & Deadlines",
        "description": "Course projects, lab deliverables, team milestones, and hard deadlines.",
        "hex_color": "3b82f6",
        "buckets": [
            {"title": "To Do"},
            {"title": "In Progress"},
            {"title": "Waiting / Blocked"},
            {"title": "Submitted", "is_done_bucket": True},
        ],
    },
]

LABELS: list[dict[str, str]] = [
    {"title": "Exam / Final", "hex_color": "ef4444"},
    {"title": "Hard Deadline", "hex_color": "f97316"},
    {"title": "Thesis", "hex_color": "8b5cf6"},
    {"title": "Project", "hex_color": "3b82f6"},
    {"title": "Quick Win", "hex_color": "22c55e"},
]

SAVED_FILTERS: list[dict[str, Any]] = [
    {
        "title": "Next 14 Days (Deadlines & Finals)",
        "description": "Open tasks and exams due within the next two weeks.",
        "filters": {
            "filter": "done = false && due_date >= now/d && due_date <= now+14d/d",
            "filter_include_nulls": False,
            "sort_by": ["due_date"],
            "order_by": ["asc"],
        },
    },
    {
        "title": "High Priority & Urgent",
        "description": "Unfinished urgent and high-priority items across all projects.",
        "filters": {
            "filter": "done = false && priority >= 4",
            "filter_include_nulls": False,
            "sort_by": ["priority", "due_date"],
            "order_by": ["desc", "asc"],
        },
    },
]


def build_example_tasks(base_date: dt.date | None = None) -> list[dict[str, Any]]:
    """Return example tasks with realistic start/due dates for testing views and ICS."""
    today = base_date or dt.date.today()

    def date_iso(days_offset: int, hour: int = 0, minute: int = 0) -> str:
        target = dt.datetime.combine(
            today + dt.timedelta(days=days_offset),
            dt.time(hour=hour, minute=minute, tzinfo=dt.timezone.utc),
        )
        return target.strftime("%Y-%m-%dT%H:%M:%SZ")

    return [
        {
            "project": "Bachelor Thesis",
            "bucket": "Research & Reading",
            "title": "[Example] Finalize thesis literature review",
            "description": "Organize key papers and summarize findings for Chapter 1.",
            "labels": ["Thesis"],
            "priority": 3,
            "start_date": date_iso(0),
            "due_date": date_iso(7),
        },
        {
            "project": "Bachelor Thesis",
            "bucket": "Writing & Code",
            "title": "[Example] Chapter 2 draft — Methodology",
            "description": "Send first draft of methodology section to supervisor.",
            "labels": ["Thesis", "Hard Deadline"],
            "priority": 4,
            "start_date": date_iso(4),
            "due_date": date_iso(18),
        },
        {
            "project": "Finals & Exams",
            "bucket": "Studying",
            "title": "[Example] Algorithms Final Exam",
            "description": "Covers graph algorithms, dynamic programming, and NP-completeness.",
            "labels": ["Exam / Final", "Hard Deadline"],
            "priority": 5,
            "start_date": date_iso(1),
            "due_date": date_iso(10, hour=9, minute=0),
        },
        {
            "project": "Projects & Deadlines",
            "bucket": "In Progress",
            "title": "[Example] Submit Distributed Systems Lab 3",
            "description": "Run integration tests, push repo tag, and upload report PDF.",
            "labels": ["Project", "Quick Win"],
            "priority": 3,
            "start_date": date_iso(0),
            "due_date": date_iso(3),
        },
    ]


# ---------------------------------------------------------------------------
# Minimal stdlib Vikunja HTTP Client
# ---------------------------------------------------------------------------


class VikunjaAPIError(RuntimeError):
    """Raised when a Vikunja API request returns an HTTP error status."""

    def __init__(self, status: int, message: str, url: str = "") -> None:
        super().__init__(f"HTTP {status} for {url}: {message}")
        self.status = status
        self.message = message
        self.url = url


class VikunjaClient:
    """Zero-dependency Vikunja REST API v1 client using urllib.request."""

    def __init__(self, base_url: str, token: str, timeout: int = 15) -> None:
        cleaned = base_url.rstrip("/")
        if cleaned.endswith("/api/v1"):
            cleaned = cleaned[: -len("/api/v1")]
        self.base_url = cleaned
        self.token = token
        self.timeout = timeout

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}/api/v1{path}"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
        }
        data: bytes | None = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            raise VikunjaAPIError(exc.code, err_body, url=url) from exc
        except urllib.error.URLError as exc:
            raise VikunjaAPIError(0, str(exc.reason), url=url) from exc

    def list_projects(self) -> list[dict[str, Any]]:
        result = self.request("GET", "/projects")
        return result if isinstance(result, list) else []

    def create_project(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.request("PUT", "/projects", data)

    def list_project_views(self, project_id: int) -> list[dict[str, Any]]:
        result = self.request("GET", f"/projects/{project_id}/views")
        return result if isinstance(result, list) else []

    def update_project_view(
        self, project_id: int, view_id: int, data: dict[str, Any]
    ) -> dict[str, Any]:
        return self.request("POST", f"/projects/{project_id}/views/{view_id}", data)

    def list_buckets(self, project_id: int, view_id: int) -> list[dict[str, Any]]:
        result = self.request("GET", f"/projects/{project_id}/views/{view_id}/buckets")
        return result if isinstance(result, list) else []

    def create_bucket(
        self, project_id: int, view_id: int, data: dict[str, Any]
    ) -> dict[str, Any]:
        return self.request("PUT", f"/projects/{project_id}/views/{view_id}/buckets", data)

    def list_labels(self) -> list[dict[str, Any]]:
        result = self.request("GET", "/labels")
        return result if isinstance(result, list) else []

    def create_label(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.request("PUT", "/labels", data)

    def list_filters(self) -> list[dict[str, Any]]:
        result = self.request("GET", "/filters")
        return result if isinstance(result, list) else []

    def create_filter(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.request("PUT", "/filters", data)

    def list_project_tasks(self, project_id: int) -> list[dict[str, Any]]:
        result = self.request("GET", f"/projects/{project_id}/tasks")
        return result if isinstance(result, list) else []

    def create_task(self, project_id: int, data: dict[str, Any]) -> dict[str, Any]:
        return self.request("PUT", f"/projects/{project_id}/tasks", data)

    def add_label_to_task(self, task_id: int, label_id: int) -> Any:
        return self.request("PUT", f"/tasks/{task_id}/labels", {"label_id": label_id})


# ---------------------------------------------------------------------------
# Idempotent provisioning logic
# ---------------------------------------------------------------------------


def _norm(value: str) -> str:
    return value.strip().lower()


def _log(msg: str, logger: Callable[[str], None]) -> None:
    logger(msg)


def bootstrap_workspace(
    client: Any,
    seed_examples: bool = False,
    logger: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Provision the Balanced Uni Template idempotently.

    Returns a summary dictionary counting created and skipped items.
    """
    summary: dict[str, Any] = {
        "projects_created": [],
        "projects_skipped": [],
        "buckets_created": [],
        "buckets_skipped": [],
        "labels_created": [],
        "labels_skipped": [],
        "filters_created": [],
        "filters_skipped": [],
        "filters_warnings": [],
        "tasks_created": [],
        "tasks_skipped": [],
    }

    # 1. Projects & Kanban buckets
    existing_projects = {
        _norm(p.get("title", "")): p for p in client.list_projects() if isinstance(p, dict)
    }
    project_map: dict[str, dict[str, Any]] = {}
    bucket_map: dict[str, dict[str, dict[str, Any]]] = {}

    for spec in PROJECTS:
        title = spec["title"]
        key = _norm(title)
        if key in existing_projects:
            project = existing_projects[key]
            summary["projects_skipped"].append(title)
            _log(f"[skip] Project already exists: {title} (id={project['id']})", logger)
        else:
            project = client.create_project(
                {
                    "title": title,
                    "description": spec["description"],
                    "hex_color": spec["hex_color"],
                }
            )
            existing_projects[key] = project
            summary["projects_created"].append(title)
            _log(f"[create] Project created: {title} (id={project['id']})", logger)

        project_id = int(project["id"])
        project_map[key] = project
        bucket_map[key] = {}

        # Find Kanban view
        views = client.list_project_views(project_id)
        kanban_view = next(
            (v for v in views if isinstance(v, dict) and v.get("view_kind") == "kanban"),
            None,
        )
        if not kanban_view:
            _log(f"[warn] No Kanban view found for project '{title}'; skipping buckets.", logger)
            continue

        view_id = int(kanban_view["id"])
        existing_buckets = {
            _norm(b.get("title", "")): b
            for b in client.list_buckets(project_id, view_id)
            if isinstance(b, dict)
        }
        done_bucket_id: int | None = None

        for position, b_spec in enumerate(spec["buckets"], start=1):
            b_title = b_spec["title"]
            b_key = _norm(b_title)
            if b_key in existing_buckets:
                bucket = existing_buckets[b_key]
                summary["buckets_skipped"].append(f"{title}/{b_title}")
                _log(f"  [skip] Bucket exists: {title} -> {b_title}", logger)
            else:
                bucket = client.create_bucket(
                    project_id,
                    view_id,
                    {
                        "title": b_title,
                        "project_view_id": view_id,
                        "position": position * 1000,
                    },
                )
                existing_buckets[b_key] = bucket
                summary["buckets_created"].append(f"{title}/{b_title}")
                _log(f"  [create] Bucket created: {title} -> {b_title}", logger)

            bucket_map[key][b_key] = bucket
            if b_spec.get("is_done_bucket") and "id" in bucket:
                done_bucket_id = int(bucket["id"])

        # Mark done bucket if supported by this Vikunja version
        if done_bucket_id is not None and kanban_view.get("done_bucket_id") != done_bucket_id:
            try:
                client.update_project_view(
                    project_id,
                    view_id,
                    {
                        "title": kanban_view.get("title", "Kanban"),
                        "view_kind": "kanban",
                        "done_bucket_id": done_bucket_id,
                    },
                )
                _log(f"  [update] Set done bucket for '{title}' (bucket_id={done_bucket_id})", logger)
            except Exception as exc:  # pragma: no cover - defensive across API versions
                _log(f"  [warn] Could not set done bucket for '{title}': {exc}", logger)

    # 2. Labels
    existing_labels = {
        _norm(lbl.get("title", "")): lbl for lbl in client.list_labels() if isinstance(lbl, dict)
    }
    label_map: dict[str, dict[str, Any]] = {}

    for lbl_spec in LABELS:
        title = lbl_spec["title"]
        key = _norm(title)
        if key in existing_labels:
            label = existing_labels[key]
            summary["labels_skipped"].append(title)
            _log(f"[skip] Label already exists: {title}", logger)
        else:
            label = client.create_label(
                {"title": title, "hex_color": lbl_spec["hex_color"]}
            )
            existing_labels[key] = label
            summary["labels_created"].append(title)
            _log(f"[create] Label created: {title} (#{lbl_spec['hex_color']})", logger)
        label_map[key] = label

    # 3. Saved filters (gracefully handle endpoint/schema differences)
    existing_filters: dict[str, dict[str, Any]] = {}
    filter_list_supported = True
    try:
        for flt in client.list_filters():
            if isinstance(flt, dict) and flt.get("title"):
                existing_filters[_norm(flt["title"])] = flt
    except VikunjaAPIError as exc:
        if exc.status in (404, 405, 501):
            # Fallback: newer Vikunja versions expose saved filters as negative-id projects
            existing_filters = {
                _norm(p.get("title", "")): p
                for p in existing_projects.values()
                if isinstance(p.get("id"), int) and p["id"] < 0
            }
        else:
            filter_list_supported = False
            msg = f"Could not list saved filters: {exc}"
            summary["filters_warnings"].append(msg)
            _log(f"[warn] {msg}", logger)

    if filter_list_supported:
        for f_spec in SAVED_FILTERS:
            title = f_spec["title"]
            key = _norm(title)
            if key in existing_filters:
                summary["filters_skipped"].append(title)
                _log(f"[skip] Saved filter already exists: {title}", logger)
                continue
            try:
                client.create_filter(f_spec)
                summary["filters_created"].append(title)
                _log(f"[create] Saved filter created: {title}", logger)
            except VikunjaAPIError as exc:
                msg = f"Could not create saved filter '{title}' ({exc.status}): {exc.message}"
                summary["filters_warnings"].append(msg)
                _log(f"[warn] {msg}", logger)

    # 4. Optional example tasks
    if seed_examples:
        for task_spec in build_example_tasks():
            p_key = _norm(task_spec["project"])
            project = project_map.get(p_key)
            if not project:
                continue
            project_id = int(project["id"])
            existing_tasks = {
                _norm(t.get("title", ""))
                for t in client.list_project_tasks(project_id)
                if isinstance(t, dict)
            }
            t_title = task_spec["title"]
            if _norm(t_title) in existing_tasks:
                summary["tasks_skipped"].append(t_title)
                _log(f"[skip] Example task already exists: {t_title}", logger)
                continue

            b_key = _norm(task_spec["bucket"])
            bucket = bucket_map.get(p_key, {}).get(b_key)
            payload: dict[str, Any] = {
                "title": t_title,
                "description": task_spec["description"],
                "project_id": project_id,
                "priority": task_spec["priority"],
                "start_date": task_spec["start_date"],
                "due_date": task_spec["due_date"],
            }
            if bucket and "id" in bucket:
                payload["bucket_id"] = int(bucket["id"])

            created_task = client.create_task(project_id, payload)
            task_id = int(created_task["id"])
            for lbl_name in task_spec["labels"]:
                lbl = label_map.get(_norm(lbl_name))
                if lbl and "id" in lbl:
                    client.add_label_to_task(task_id, int(lbl["id"]))
            summary["tasks_created"].append(t_title)
            _log(f"[create] Example task created: {t_title}", logger)

    return summary


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Idempotently initialize the Balanced Uni Template in Vikunja."
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("VIKUNJA_PUBLIC_URL")
        or os.environ.get("VIKUNJA_URL")
        or "http://localhost:3456",
        help="Base URL of your Vikunja instance (default: http://localhost:3456)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("VIKUNJA_API_TOKEN", ""),
        help="Vikunja API token (or set VIKUNJA_API_TOKEN env var).",
    )
    parser.add_argument(
        "--seed-examples",
        action="store_true",
        help="Create 4 dated example tasks to test Kanban, Gantt, and ICS sync.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.token:
        print(
            "ERROR: Missing Vikunja API token. Pass --token <TOKEN> or set VIKUNJA_API_TOKEN.",
            file=sys.stderr,
        )
        return 1

    client = VikunjaClient(args.url, args.token)
    try:
        summary = bootstrap_workspace(client, seed_examples=args.seed_examples)
    except VikunjaAPIError as exc:
        print(f"ERROR: Vikunja API call failed: {exc}", file=sys.stderr)
        return 1

    print(
        "\nSummary:"
        f" projects +{len(summary['projects_created'])} (skip {len(summary['projects_skipped'])}),"
        f" buckets +{len(summary['buckets_created'])} (skip {len(summary['buckets_skipped'])}),"
        f" labels +{len(summary['labels_created'])} (skip {len(summary['labels_skipped'])}),"
        f" filters +{len(summary['filters_created'])} (skip {len(summary['filters_skipped'])},"
        f" warn {len(summary['filters_warnings'])}),"
        f" tasks +{len(summary['tasks_created'])} (skip {len(summary['tasks_skipped'])})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
