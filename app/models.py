from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP


@dataclass
class Course:
    id: int
    name: str
    semester: str
    teacher: str
    description: str
    created_at: str
    updated_at: str


@dataclass
class Task:
    id: int
    course_id: int
    title: str
    description: str
    due_date: str
    priority: str
    status: str
    completed_at: str | None
    created_at: str
    updated_at: str

    def is_overdue(self, today: date) -> bool:
        return self.status != "done" and self.due_date < today.isoformat()


@dataclass
class Resource:
    id: int
    course_id: int
    task_id: int | None
    title: str
    kind: str
    url: str | None
    note: str
    created_at: str
    updated_at: str


@dataclass
class ProgressSummary:
    total: int
    todo: int
    doing: int
    done: int
    overdue: int
    soon: int

    @property
    def percent(self):
        ratio = Decimal(100 * self.done) / self.total if self.total else Decimal(0)
        return ratio.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
