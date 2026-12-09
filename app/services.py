import re
from ipaddress import IPv6Address
import sqlite3
from datetime import date, timedelta
from urllib.parse import urlsplit

from .db import Database

STATUS = {"todo": "待开始", "doing": "进行中", "done": "已完成"}
PRIORITY = {"low": "低", "normal": "普通", "high": "高"}
KIND = {"note": "文字笔记", "web": "网页链接"}
SINGULAR = {"courses": "课程", "tasks": "任务", "resources": "资料"}


class Problem(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def field(form, key, label, limit, required=False):
    value = form.get(key, "").strip()
    if required and not value:
        raise Problem(f"请填写{label}。")
    if len(value) > limit:
        raise Problem(f"{label}最多可填 {limit} 个字符。")
    return value


def number(value, label):
    if not re.fullmatch(r"[0-9]{1,19}", str(value)) or not 0 < int(value) <= 2**63 - 1:
        raise Problem(f"{label}须为有效的正整数。")
    return int(value)


def valid_date(value, label):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise Problem(f"请为{label}填写有效日期（年-月-日）。")


def choice(value, choices, label):
    if value not in choices:
        raise Problem(f"请选择有效的{label}。")
    return value


def valid_host(host):
    if not host:
        return False
    if ":" in host:
        try:
            IPv6Address(host)
            return True
        except ValueError:
            return False
    try:
        domain = host.rstrip(".").encode("idna").decode("ascii")
    except UnicodeError:
        return False
    label = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    return len(domain) <= 253 and all(
        re.fullmatch(label, part) for part in domain.split(".")
    )


class StudyService:
    def __init__(self, repo, clock):
        self.repo = repo
        self.clock = clock

    def required(self, table, record_id):
        if record_id > 2**63 - 1:
            raise Problem("记录编号超出范围。", 404)
        row = self.repo.get(table, record_id)
        if row is None:
            raise Problem(f"这条{SINGULAR[table]}已不存在。", 404)
        return row

    def list_courses(self):
        return self.repo.list_courses()

    def save_course(self, form, record_id=None):
        fields = {
            "name": field(form, "name", "课程名称", 50, True),
            "semester": field(form, "semester", "学期", 20, True),
            "teacher": field(form, "teacher", "教师姓名", 50),
            "description": field(form, "description", "课程说明", 500),
        }
        try:
            with Database.transaction(self.repo.conn):
                if record_id is not None:
                    self.required("courses", record_id)
                return self._save("courses", record_id, fields)
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
                raise Problem(
                    "同一学期已有这门课程，请更改课程名或学期。", 409
                ) from exc
            raise

    def _save(self, table, record_id, fields):
        fields["updated_at"] = self.clock().isoformat()
        if record_id is None:
            fields["created_at"] = fields["updated_at"]
        return self.repo.save(table, record_id, fields)

    def delete_course(self, record_id):
        with Database.transaction(self.repo.conn):
            self.required("courses", record_id)
            tasks, resources = self.repo.count_children(record_id)
            if tasks or resources:
                raise Problem(
                    f"课程中还有 {tasks} 项任务和 {resources} 条资料，请先处理这些记录。",
                    409,
                )
            self.repo.delete("courses", record_id)

    def _course_for(self, form, table, record_id):
        course_id = number(form.get("course_id", ""), "所属课程")
        if (
            record_id is not None
            and self.required(table, record_id).course_id != course_id
        ):
            raise Problem("创建后不能更改所属课程。")
        if self.repo.get("courses", course_id) is None:
            raise Problem("请选择仍然存在的课程。")
        return course_id

    def save_task(self, form, record_id=None):
        if "status" in form or "completed_at" in form:
            raise Problem("请通过状态操作更新任务进度。")
        fields = {
            "title": field(form, "title", "任务名称", 100, True),
            "description": field(form, "description", "任务说明", 2000),
            "due_date": valid_date(form.get("due_date", ""), "截止日期"),
            "priority": choice(form.get("priority", "normal"), PRIORITY, "优先级"),
        }
        with Database.transaction(self.repo.conn):
            fields["course_id"] = self._course_for(form, "tasks", record_id)
            if record_id is None:
                fields.update(status="todo", completed_at=None)
            return self._save("tasks", record_id, fields)

    def get_task(self, record_id):
        return self.required("tasks", record_id), self.repo.task_resources(record_id)

    def set_status(self, record_id, status):
        choice(status, STATUS, "状态")
        with Database.transaction(self.repo.conn):
            task = self.required("tasks", record_id)
            if task.status != status:
                now = self.clock().isoformat()
                self.repo.save(
                    "tasks",
                    record_id,
                    {
                        "status": status,
                        "updated_at": now,
                        "completed_at": now if status == "done" else None,
                    },
                )

    def delete_task(self, record_id):
        with Database.transaction(self.repo.conn):
            self.required("tasks", record_id)
            self.repo.touch_task_resources(record_id, self.clock().isoformat())
            self.repo.delete("tasks", record_id)  # 外键将关联资料的 task_id 置空。

    def save_resource(self, form, record_id=None):
        kind = choice(form.get("kind"), KIND, "资料类型")
        fields = {
            "title": field(form, "title", "资料标题", 100, True),
            "kind": kind,
            "note": field(form, "note", "笔记", 5000, kind == "note"),
            "url": None,
        }
        if kind == "web":
            url = field(form, "url", "网页链接", 2048, True)
            try:
                parsed = urlsplit(url)
                valid = (
                    parsed.scheme in {"http", "https"}
                    and valid_host(parsed.hostname)
                    and not any(c.isspace() or ord(c) < 32 for c in url)
                    and chr(92) not in url
                    and parsed.port != 0
                )
            except ValueError:
                valid = False
            if not valid:
                raise Problem("请填写带主机名的 http 或 https 网页链接。")
            fields["url"] = url
        with Database.transaction(self.repo.conn):
            fields["course_id"] = self._course_for(form, "resources", record_id)
            fields["task_id"] = None
            if form.get("task_id"):
                task_id = number(form["task_id"], "关联任务")
                task = self.repo.get("tasks", task_id)
                if not task or task.course_id != fields["course_id"]:
                    raise Problem("关联任务必须存在且属于当前课程，请重新选择。")
                fields["task_id"] = task_id
            return self._save("resources", record_id, fields)

    def get_resource(self, record_id):
        return self.required("resources", record_id)

    def delete_resource(self, record_id):
        with Database.transaction(self.repo.conn):
            self.get_resource(record_id)
            self.repo.delete("resources", record_id)

    def _find(self, table, args, enums):
        filters = {}
        keyword = field(args, "q", "关键词", 100)
        if keyword:
            filters["q"] = keyword
        if args.get("course_id"):
            filters["course_id"] = number(args["course_id"], "课程")
        for key, (choices, label) in enums.items():
            if args.get(key):
                filters[key] = choice(args[key], choices, label)
        if table == "tasks":
            for key in ("due_from", "due_to"):
                if args.get(key):
                    filters[key] = valid_date(args[key], "筛选日期")
            if filters.get("due_from", "") > filters.get("due_to", "9999-12-31"):
                raise Problem("开始日期不能晚于结束日期。")
        page = number(args.get("page", "1"), "页码")
        return self.repo.find(table, filters, page)

    def find_tasks(self, args):
        return self._find(
            "tasks",
            args,
            {
                "status": (set(STATUS) | {"unfinished"}, "状态"),
                "priority": (PRIORITY, "优先级"),
            },
        )

    def find_resources(self, args):
        return self._find("resources", args, {"kind": (KIND, "资料类型")})

    def progress(self, raw_course):
        today = self.clock().date()
        start, end = today.isoformat(), (today + timedelta(days=3)).isoformat()
        course_id = number(raw_course, "课程") if raw_course else None
        if course_id:
            self.required("courses", course_id)
        counts = self.repo.task_counts(course_id, start, end)
        filters = {"status": "unfinished", "due_from": start, "due_to": end}
        if course_id:
            filters["course_id"] = course_id
        upcoming, _ = self.find_tasks(filters)
        return counts, upcoming, filters
