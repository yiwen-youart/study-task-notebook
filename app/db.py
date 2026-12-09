import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


class Database:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        conn = sqlite3.connect(self.path, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @staticmethod
    @contextmanager
    def transaction(conn):
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield
            conn.commit()
        except BaseException:
            conn.rollback()
            raise

    def initialize_if_missing(self):
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        # 仅新文件允许建表。拒绝覆盖损坏或来源不明的旧库。
        if not self.path.exists():
            with closing(self.connect()) as conn:
                conn.executescript("BEGIN IMMEDIATE;\n" + schema + "\nCOMMIT;")
        with (
            closing(self.connect()) as conn,
            closing(sqlite3.connect(":memory:")) as reference,
        ):
            reference.executescript(schema)
            query = "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
            expected = reference.execute(query).fetchall()
            actual = [tuple(row) for row in conn.execute(query)]
            if (
                actual != expected
                or conn.execute("PRAGMA user_version").fetchone()[0] != 1
            ):
                raise ValueError("数据库结构与本版本不兼容，请检查数据目录或恢复备份。")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("数据库检查失败，请从备份恢复。")
