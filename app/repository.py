from .models import Course, ProgressSummary, Resource, Task


MODELS = {"courses": Course, "tasks": Task, "resources": Resource}
ORDER = {
    "tasks": "due_date, created_at DESC, id DESC",
    "resources": "updated_at DESC, id DESC",
}
PAGE_SIZE = 20


class StudyRepository:
    def __init__(self, conn):
        self.conn = conn

    def get(self, table, record_id):
        model = MODELS[table]
        row = self.conn.execute(
            f"SELECT * FROM {table} WHERE id=?", (record_id,)
        ).fetchone()
        return model(**row) if row else None

    def save(self, table, record_id, fields):
        # 表和列仅来自服务层固定字典，表单值始终使用 SQL 参数。
        model = MODELS[table]
        assert set(fields) <= model.__dataclass_fields__.keys() - {"id"}
        values = list(fields.values())
        if record_id is None:
            columns = ", ".join(fields)
            placeholders = ", ".join("?" for _ in fields)
            cursor = self.conn.execute(
                f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", values
            )
            return cursor.lastrowid
        assignments = ", ".join(f"{name}=?" for name in fields)
        self.conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id=?", [*values, record_id]
        )
        return record_id

    def delete(self, table, record_id):
        assert table in MODELS
        self.conn.execute(f"DELETE FROM {table} WHERE id=?", (record_id,))

    def list_courses(self):
        rows = self.conn.execute(
            "SELECT * FROM courses ORDER BY semester DESC, name, id"
        )
        return [Course(**row) for row in rows]

    def task_options(self):
        return self.conn.execute(
            "SELECT id,course_id,title FROM tasks ORDER BY course_id,due_date,id"
        ).fetchall()

    def touch_task_resources(self, task_id, timestamp):
        self.conn.execute(
            "UPDATE resources SET updated_at=? WHERE task_id=?", (timestamp, task_id)
        )

    def task_resources(self, task_id):
        rows = self.conn.execute(
            "SELECT * FROM resources WHERE task_id=? ORDER BY updated_at DESC,id DESC",
            (task_id,),
        )
        return [Resource(**row) for row in rows]

    def count_children(self, course_id):
        row = self.conn.execute(
            """SELECT
            (SELECT COUNT(*) FROM tasks WHERE course_id=?),
            (SELECT COUNT(*) FROM resources WHERE course_id=?)""",
            (course_id, course_id),
        ).fetchone()
        return tuple(row)

    def find(self, table, filters, page):
        clauses, values = [], []
        for key, value in filters.items():
            if key == "q":
                escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
                clauses.append("title LIKE ? ESCAPE '!'")
                values.append(f"%{escaped}%")
            elif key in ("due_from", "due_to"):
                clauses.append(
                    "due_date >= ?" if key == "due_from" else "due_date <= ?"
                )
                values.append(value)
            elif key == "status" and value == "unfinished":
                clauses.append("status IN ('todo','doing')")
            else:
                assert key in {"course_id", "priority", "status", "kind"}
                clauses.append(f"{key}=?")
                values.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        order = ORDER[table]
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM {table}{where}", values
        ).fetchone()[0]
        if (page - 1) * PAGE_SIZE >= total:
            return [], total
        rows = self.conn.execute(
            f"SELECT * FROM {table}{where} ORDER BY {order} LIMIT ? OFFSET ?",
            [*values, PAGE_SIZE, (page - 1) * PAGE_SIZE],
        )
        return [MODELS[table](**row) for row in rows], total

    def task_counts(self, course_id, today, end):
        query = """SELECT COUNT(*) total, COUNT(CASE WHEN status='todo' THEN 1 END) todo,
            COUNT(CASE WHEN status='doing' THEN 1 END) doing,
            COUNT(CASE WHEN status='done' THEN 1 END) done,
            COUNT(CASE WHEN status!='done' AND due_date<? THEN 1 END) overdue,
            COUNT(CASE WHEN status!='done' AND due_date BETWEEN ? AND ? THEN 1 END) soon
            FROM tasks"""
        values = [today, today, end]
        if course_id:
            query += " WHERE course_id=?"
            values.append(course_id)
        return ProgressSummary(**self.conn.execute(query, values).fetchone())
