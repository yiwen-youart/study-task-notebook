import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app import create_app


class SystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.now = datetime(2026, 12, 9, 9, tzinfo=ZoneInfo("Asia/Shanghai"))
        self.connect_app()
        self.course("植物生理学")

    def connect_app(self):
        self.app = create_app(self.folder, clock=lambda: self.now)
        self.client = self.app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.token = session["token"]

    def post(self, path, **form):
        return self.client.post(path, data={"csrf": self.token, **form})

    def course(self, name, semester="2026-2027-1"):
        return self.post("/courses/new", name=name, semester=semester)

    def task(self, title="实验报告", due="2026-12-09", course=1):
        response = self.post("/tasks/new", course_id=course, title=title, due_date=due)
        self.assertEqual(response.status_code, 303)
        return int(response.location.split("/")[-1])

    def note(self, task="", course=1, **overrides):
        fields = dict(
            course_id=course,
            title="叶绿素测定",
            kind="note",
            note="保留实验条件",
            task_id=task,
        )
        return self.post("/resources/new", **(fields | overrides))

    def sql(self, query, args=()):
        with closing(sqlite3.connect(self.folder / "study.db")) as conn:
            return conn.execute(query, args).fetchall()

    def test_course_uniqueness_and_edit(self):
        self.assertEqual(self.course(" 植物生理学 ").status_code, 409)
        self.assertEqual(self.course("植物生理学", "另一学期").status_code, 303)
        self.assertEqual(
            self.post("/courses/2/edit", name="统计学", semester="秋").status_code, 303
        )
        self.assertIn("统计学", self.client.get("/courses").text)

    def test_delete_course_requires_empty(self):
        self.task()
        self.note()
        response = self.post("/courses/1/delete")
        self.assertEqual(response.status_code, 409)
        self.assertIn("1 项任务和 1 条资料", response.text)
        self.post("/tasks/1/delete")
        self.post("/resources/1/delete")
        self.assertEqual(self.post("/courses/1/delete").status_code, 303)

    def test_course_field_validation_and_form_recovery(self):
        r = self.post("/courses/new", name="要保留的名称", semester="")
        self.assertEqual(r.status_code, 400)
        self.assertIn("要保留的名称", r.text)
        self.assertEqual(self.course("字" * 51).status_code, 400)

    def test_task_validation(self):
        for invalid in (
            {"course_id": 99},
            {"title": ""},
            {"due_date": "2026-02-30"},
            {"title": "字" * 101},
            {"priority": "未知"},
        ):
            form = dict(course_id=1, title="实验", due_date="2026-12-09") | invalid
            self.assertEqual(self.post("/tasks/new", **form).status_code, 400)
        self.assertEqual(self.sql("SELECT count(*) FROM tasks"), [(0,)])

    def test_task_edit_preserves_course_and_state(self):
        self.task()
        self.course("统计")
        form = dict(
            title="修改标题", course_id=1, priority="high", due_date="2026-12-11"
        )
        self.assertEqual(self.post("/tasks/1/edit", **form).status_code, 303)
        self.assertEqual(
            self.post("/tasks/1/edit", **(form | {"course_id": 2})).status_code, 400
        )
        self.assertEqual(
            self.post("/tasks/1/edit", **form, status="done").status_code, 400
        )
        self.assertEqual(
            self.sql("SELECT title,course_id,priority,status FROM tasks"),
            [("修改标题", 1, "high", "todo")],
        )

    def test_status_transitions_and_noop(self):
        self.task()
        path = "/tasks/1/status"
        self.post(path, status="doing")
        self.post(path, status="done")
        first = self.sql("SELECT completed_at,updated_at FROM tasks")
        self.assertTrue(first[0][0])
        self.now = self.now.replace(hour=13)
        self.post(path, status="done")
        self.assertEqual(self.sql("SELECT completed_at,updated_at FROM tasks"), first)
        self.post(path, status="todo")
        self.assertEqual(self.sql("SELECT completed_at FROM tasks"), [(None,)])
        self.assertEqual(self.post(path, status="unfinished").status_code, 400)

    def test_soon_overdue_boundaries(self):
        for day in (8, 9, 12, 13):
            self.task(f"日期样例{day}号", f"2026-12-{day:02d}")
        html = self.client.get("/").text
        for day in (9, 12):
            self.assertIn(f"日期样例{day}号", html)
        for day in (8, 13):
            self.assertNotIn(f"日期样例{day}号", html)
        self.assertIn("已逾期", self.client.get("/tasks/1").text)
        self.post("/tasks/1/status", status="done")
        self.assertNotIn("已逾期", self.client.get("/tasks/1").text)
        self.now = self.now.replace(day=10)
        self.assertIn("已逾期", self.client.get("/tasks/2").text)

    def test_same_course_link_and_preservation(self):
        self.task()
        self.course("统计")
        self.assertEqual(self.note(1, 2).status_code, 400)
        self.assertEqual(self.note(999).status_code, 400)
        self.assertEqual(self.note(1).status_code, 303)
        self.assertIn("叶绿素测定", self.client.get("/tasks/1").text)
        self.now = self.now.replace(hour=13)
        self.post("/tasks/1/delete")
        self.assertEqual(
            self.sql("SELECT task_id,course_id,note,updated_at FROM resources"),
            [(None, 1, "保留实验条件", self.now.isoformat())],
        )

    def test_resource_types_and_switch(self):
        self.assertEqual(self.note(kind="web", url="无主机名").status_code, 400)
        self.assertEqual(
            self.note(kind="web", url="https://-bad.example").status_code, 400
        )
        self.assertEqual(self.note(note="  ").status_code, 400)
        self.assertEqual(
            self.note(kind="web", url="https://example.org/notes").status_code, 303
        )
        self.assertIn('rel="noopener noreferrer"', self.client.get("/resources/1").text)
        form = dict(
            course_id=1,
            title="笔记",
            kind="note",
            note="浓度 < 阈值",
            url="https://example.org",
        )
        self.assertEqual(self.post("/resources/1/edit", **form).status_code, 303)
        self.assertEqual(self.sql("SELECT kind,url FROM resources"), [("note", None)])
        self.assertIn("浓度 &lt; 阈值", self.client.get("/resources/1").text)
        self.course("其他课程")
        self.assertEqual(
            self.post("/resources/1/edit", **(form | {"course_id": 2})).status_code, 400
        )

    def test_list_filters_paging_and_literals(self):
        for i in range(24):
            self.task(f"作业{i:02d}")
        self.task("含%_!的作业", "2026-12-11")
        for path in ("/tasks?page=0", "/tasks?due_from=2026-12-10&due_to=2026-12-09"):
            self.assertEqual(self.client.get(path).status_code, 400)
        self.assertIn(
            "含%_!的作业", self.client.get("/tasks", query_string={"q": "%_!"}).text
        )
        self.assertNotIn(
            "作业00", self.client.get("/tasks", query_string={"q": "%_!"}).text
        )
        self.assertIn("下一页", self.client.get("/tasks").text)
        self.assertIn("作业00", self.client.get("/tasks?page=2").text)
        self.assertIn("没有匹配", self.client.get("/tasks?page=100").text)
        self.post("/tasks/25/status", status="done")
        r = self.client.get("/tasks?due_from=2026-12-11&status=unfinished")
        self.assertNotIn("含%_!的作业", r.text)

    def test_resource_filters_and_delete(self):
        self.note()
        self.note(kind="web", url="https://example.org", title="参考网页")
        r = self.client.get("/resources?kind=web&course_id=1&q=参考")
        self.assertIn("参考网页", r.text)
        self.assertNotIn("叶绿素测定", r.text)
        self.post("/resources/2/delete")
        self.assertEqual(self.client.get("/resources/2").status_code, 404)

    def test_progress_formula_and_empty_course(self):
        for i in range(8):
            self.task(f"样例{i}")
        for i in (1, 2, 3):
            self.post(f"/tasks/{i}/status", status="done")
        self.course("空课程")
        self.assertIn("37.5", self.client.get("/?course_id=1&status=done").text)
        result = self.client.get("/?course_id=2").text
        self.assertIn("0.0", result)
        self.assertIn("暂无任务", result)
        self.post("/tasks/1/delete")
        self.assertIn("28.6", self.client.get("/").text)

    def test_data_persists_on_reopen_and_copy(self):
        import shutil

        self.task()
        self.note(1)
        self.connect_app()
        self.assertIn("实验报告", self.client.get("/tasks/1").text)
        with tempfile.TemporaryDirectory() as restored:
            shutil.copy(self.folder / "study.db", Path(restored) / "study.db")
            restored_app = create_app(restored)
            self.assertIn("叶绿素测定", restored_app.test_client().get("/tasks/1").text)

    def test_write_failure_rolls_back_all_changes(self):
        self.task()
        self.note(1)
        before = self.sql("SELECT task_id,updated_at FROM resources")
        with closing(sqlite3.connect(self.folder / "study.db")) as conn:
            conn.execute("""CREATE TRIGGER fail_delete BEFORE DELETE ON tasks
                            BEGIN SELECT RAISE(ABORT,'simulated storage failure'); END""")
        self.now = self.now.replace(hour=16)
        self.assertEqual(self.post("/tasks/1/delete").status_code, 500)
        self.assertEqual(self.sql("SELECT task_id,updated_at FROM resources"), before)
        self.assertEqual(self.sql("SELECT count(*) FROM tasks"), [(1,)])

    def test_incompatible_database_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "study.db"
            path.write_bytes(b"existing file")
            with self.assertRaises((sqlite3.Error, ValueError)):
                create_app(folder)
            self.assertEqual(path.read_bytes(), b"existing file")

    def test_form_protection_and_missing_target(self):
        self.assertEqual(self.client.post("/courses/1/delete").status_code, 400)
        self.assertEqual(self.client.get("/courses/1/delete").status_code, 405)
        self.assertEqual(self.client.get("/tasks/999").status_code, 404)
        self.assertEqual(self.sql("SELECT count(*) FROM courses"), [(1,)])
