"""Unit tests for scripts/bootstrap_uni.py using an in-memory fake Vikunja API."""

from __future__ import annotations

import pathlib
import sys
import unittest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import bootstrap_uni as bu


class FakeVikunjaClient:
    """In-memory mock mimicking Vikunja REST API v1 state and responses."""

    def __init__(self, fail_filters_status: int | None = None) -> None:
        self._next_id = 1
        self.projects: list[dict] = []
        self.views: dict[int, list[dict]] = {}
        self.buckets: dict[tuple[int, int], list[dict]] = {}
        self.labels: list[dict] = []
        self.filters: list[dict] = []
        self.tasks: dict[int, list[dict]] = {}
        self.task_labels: dict[int, list[int]] = {}
        self.fail_filters_status = fail_filters_status

    def _alloc_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def list_projects(self) -> list[dict]:
        return list(self.projects)

    def create_project(self, data: dict) -> dict:
        pid = self._alloc_id()
        project = {"id": pid, **data}
        self.projects.append(project)
        vid = self._alloc_id()
        self.views[pid] = [
            {"id": vid, "title": "Kanban", "view_kind": "kanban", "done_bucket_id": 0}
        ]
        self.buckets[(pid, vid)] = []
        self.tasks[pid] = []
        return project

    def list_project_views(self, project_id: int) -> list[dict]:
        return list(self.views.get(project_id, []))

    def update_project_view(self, project_id: int, view_id: int, data: dict) -> dict:
        for view in self.views.get(project_id, []):
            if view["id"] == view_id:
                view.update(data)
                return view
        raise AssertionError(f"View {view_id} not found for project {project_id}")

    def list_buckets(self, project_id: int, view_id: int) -> list[dict]:
        return list(self.buckets.get((project_id, view_id), []))

    def create_bucket(self, project_id: int, view_id: int, data: dict) -> dict:
        bid = self._alloc_id()
        bucket = {"id": bid, **data}
        self.buckets.setdefault((project_id, view_id), []).append(bucket)
        return bucket

    def list_labels(self) -> list[dict]:
        return list(self.labels)

    def create_label(self, data: dict) -> dict:
        lid = self._alloc_id()
        label = {"id": lid, **data}
        self.labels.append(label)
        return label

    def list_filters(self) -> list[dict]:
        if self.fail_filters_status is not None:
            raise bu.VikunjaAPIError(self.fail_filters_status, "not supported", "/filters")
        return list(self.filters)

    def create_filter(self, data: dict) -> dict:
        if self.fail_filters_status is not None:
            raise bu.VikunjaAPIError(self.fail_filters_status, "not supported", "/filters")
        fid = self._alloc_id()
        flt = {"id": fid, **data}
        self.filters.append(flt)
        return flt

    def list_project_tasks(self, project_id: int) -> list[dict]:
        return list(self.tasks.get(project_id, []))

    def create_task(self, project_id: int, data: dict) -> dict:
        tid = self._alloc_id()
        task = {"id": tid, **data}
        self.tasks.setdefault(project_id, []).append(task)
        return task

    def add_label_to_task(self, task_id: int, label_id: int) -> dict:
        self.task_labels.setdefault(task_id, []).append(label_id)
        return {"task_id": task_id, "label_id": label_id}


class BootstrapUniTests(unittest.TestCase):
    def test_initial_bootstrap_creates_balanced_uni_template(self) -> None:
        client = FakeVikunjaClient()
        summary = bu.bootstrap_workspace(client, seed_examples=False, logger=lambda _: None)

        self.assertEqual(len(summary["projects_created"]), 3)
        self.assertEqual(
            set(summary["projects_created"]),
            {"Bachelor Thesis", "Finals & Exams", "Projects & Deadlines"},
        )
        # 5 + 4 + 4 = 13 buckets total
        self.assertEqual(len(summary["buckets_created"]), 13)
        self.assertEqual(len(summary["labels_created"]), 5)
        self.assertEqual(len(summary["filters_created"]), 2)
        self.assertEqual(len(summary["tasks_created"]), 0)
        self.assertEqual(summary["filters_warnings"], [])

        # Done bucket is configured on Bachelor Thesis Kanban view
        thesis = next(p for p in client.projects if p["title"] == "Bachelor Thesis")
        kanban_view = client.views[thesis["id"]][0]
        done_bucket = next(
            b for b in client.buckets[(thesis["id"], kanban_view["id"])] if b["title"] == "Done"
        )
        self.assertEqual(kanban_view["done_bucket_id"], done_bucket["id"])

    def test_second_run_is_strictly_idempotent(self) -> None:
        client = FakeVikunjaClient()
        bu.bootstrap_workspace(client, seed_examples=True, logger=lambda _: None)

        project_count = len(client.projects)
        label_count = len(client.labels)
        filter_count = len(client.filters)
        bucket_count = sum(len(v) for v in client.buckets.values())
        task_count = sum(len(v) for v in client.tasks.values())

        second = bu.bootstrap_workspace(client, seed_examples=True, logger=lambda _: None)

        self.assertEqual(second["projects_created"], [])
        self.assertEqual(second["buckets_created"], [])
        self.assertEqual(second["labels_created"], [])
        self.assertEqual(second["filters_created"], [])
        self.assertEqual(second["tasks_created"], [])

        self.assertEqual(len(second["projects_skipped"]), 3)
        self.assertEqual(len(second["buckets_skipped"]), 13)
        self.assertEqual(len(second["labels_skipped"]), 5)
        self.assertEqual(len(second["filters_skipped"]), 2)
        self.assertEqual(len(second["tasks_skipped"]), 4)

        self.assertEqual(len(client.projects), project_count)
        self.assertEqual(len(client.labels), label_count)
        self.assertEqual(len(client.filters), filter_count)
        self.assertEqual(sum(len(v) for v in client.buckets.values()), bucket_count)
        self.assertEqual(sum(len(v) for v in client.tasks.values()), task_count)

    def test_seed_examples_attaches_labels_and_buckets(self) -> None:
        client = FakeVikunjaClient()
        summary = bu.bootstrap_workspace(client, seed_examples=True, logger=lambda _: None)

        self.assertEqual(len(summary["tasks_created"]), 4)
        all_tasks = [t for tasks in client.tasks.values() for t in tasks]
        exam_task = next(t for t in all_tasks if "Algorithms Final Exam" in t["title"])
        self.assertTrue(exam_task["due_date"].endswith("T09:00:00Z"))
        self.assertIn("bucket_id", exam_task)
        self.assertEqual(len(client.task_labels[exam_task["id"]]), 2)

    def test_filter_endpoint_error_is_handled_gracefully(self) -> None:
        client = FakeVikunjaClient(fail_filters_status=404)
        summary = bu.bootstrap_workspace(client, seed_examples=False, logger=lambda _: None)

        self.assertEqual(len(summary["projects_created"]), 3)
        self.assertEqual(len(summary["labels_created"]), 5)
        self.assertEqual(len(summary["filters_created"]), 0)
        self.assertEqual(len(summary["filters_warnings"]), 2)


if __name__ == "__main__":
    unittest.main()
