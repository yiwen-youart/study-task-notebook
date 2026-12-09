"""从项目根目录执行 python -m tests.benchmark，使用临时数据库和真实 HTTP 服务。"""

import json
from contextlib import closing
from http.cookiejar import CookieJar
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from multiprocessing import get_context
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor

from waitress import create_server

from app import create_app
from app.db import Database


def seed(path):
    timestamp = "2026-12-09T10:00:00+08:00"
    with closing(Database(path).connect()) as conn, Database.transaction(conn):
        conn.executemany(
            "INSERT INTO courses(name,semester,created_at,updated_at) VALUES (?,?,?,?)",
            [(f"演示课程{i}", "2026-2027-1", timestamp, timestamp) for i in range(100)],
        )
        conn.executemany(
            """INSERT INTO tasks(course_id,title,due_date,priority,status,created_at,updated_at)
                            VALUES (?,?,?,'normal','todo',?,?)""",
            [
                (i % 100 + 1, f"作业{i}", "2026-12-10", timestamp, timestamp)
                for i in range(1000)
            ],
        )
        conn.executemany(
            """INSERT INTO resources(course_id,task_id,title,kind,note,created_at,updated_at)
                            VALUES (?,?,?,'note','观察记录',?,?)""",
            [
                (i % 100 + 1, i + 1, f"笔记{i}", timestamp, timestamp)
                for i in range(1000)
            ],
        )


def serve_sample(folder, ready):
    server = create_server(create_app(folder), host="127.0.0.1", port=0, threads=1)
    ready.send(server.effective_port)
    ready.close()
    server.run()


def benchmark(folder):
    create_app(folder)
    seed(Path(folder) / "study.db")
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    worker = context.Process(target=serve_sample, args=(folder, sender), daemon=True)
    worker.start()
    sender.close()
    with receiver:
        if not receiver.poll(10):
            worker.terminate()
            worker.join()
            raise RuntimeError("测试服务启动超时")
        base = f"http://127.0.0.1:{receiver.recv()}"
    browser = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(path, form=None):
        data = urlencode(form).encode() if form else None
        with browser.open(base + path, data, timeout=10) as response:
            return response.read().decode()

    try:
        token = re.search('name="csrf" value="([^"]+)"', request("/tasks/1/edit"))[1]
        form = dict(
            csrf=token,
            course_id=1,
            title="性能样例",
            due_date="2026-12-10",
            priority="normal",
        )
        actions = {
            "任务查询": ("/tasks?" + urlencode({"q": "作业"}), None),
            "资料查询": ("/resources", None),
            "保存任务": ("/tasks/1/edit", form),
            "概览": ("/", None),
        }
        results = {}
        for label, args in actions.items():
            request(*args)
            elapsed = []
            for _ in range(20):
                begin = perf_counter()
                request(*args)
                elapsed.append((perf_counter() - begin) * 1000)
            results[label] = {
                "runs": len(elapsed),
                "within_2s": sum(t <= 2000 for t in elapsed),
                "max_ms": round(max(elapsed), 2),
            }
        return results
    finally:
        worker.terminate()
        worker.join()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        results = benchmark(folder)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        if any(row["within_2s"] < 19 for row in results.values()):
            raise SystemExit(1)
