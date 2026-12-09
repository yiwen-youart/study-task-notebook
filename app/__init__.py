import hmac
from datetime import datetime
from pathlib import Path
import secrets
import sqlite3
from zoneinfo import ZoneInfo

from flask import Flask, abort, g, render_template, request, session

from .db import Database
from .repository import StudyRepository
from .services import KIND, PRIORITY, SINGULAR, STATUS, Problem, StudyService
from .web import WebController


def create_app(data_dir=None, clock=None):
    folder = Path(
        data_dir or Path(__file__).resolve().parent.parent / "instance"
    ).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    key_file = folder / "session.key"
    if not key_file.exists():
        with key_file.open("xb") as handle:
            key_file.chmod(0o600)
            handle.write(secrets.token_bytes(32))
    key = key_file.read_bytes()
    if len(key) != 32:
        raise ValueError("会话密钥无效，请检查数据目录。")
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=key,
        TRUSTED_HOSTS=["localhost", "127.0.0.1"],
        MAX_CONTENT_LENGTH=256 * 1024,
        SESSION_COOKIE_SAMESITE="Strict",
    )
    database = Database(folder / "study.db")
    database.initialize_if_missing()
    clock = clock or (lambda: datetime.now(ZoneInfo("Asia/Shanghai")))

    @app.before_request
    def prepare():
        if request.endpoint == "static":
            return
        if "token" not in session:
            session["token"] = secrets.token_hex(32)
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if not hmac.compare_digest(token.encode(), session["token"].encode()):
                abort(400, description="表单已失效，请刷新页面后重试。")
        g.conn = database.connect()
        g.service = StudyService(StudyRepository(g.conn), clock)
        g.today = clock().date()

    @app.teardown_appcontext
    def close(_error):
        if (conn := g.pop("conn", None)) is not None:
            conn.close()

    @app.context_processor
    def shared():
        return dict(statuses=STATUS, priorities=PRIORITY, kinds=KIND, nouns=SINGULAR)

    @app.errorhandler(Problem)
    def business_error(exc):
        return render_template("error.html", message=str(exc)), exc.code

    @app.errorhandler(sqlite3.Error)
    def database_error(exc):
        app.logger.error("SQLite %s", type(exc).__name__)
        try:
            with (folder / "study.log").open("a", encoding="utf-8") as output:
                print(clock().isoformat(), type(exc).__name__, file=output)
        except OSError:
            pass  # 数据目录不可写时，控制台仍保留错误类别。
        return render_template(
            "error.html", message="数据库读写失败，请检查数据目录和磁盘空间。"
        ), 500

    @app.errorhandler(404)
    def missing(_exc):
        return render_template("error.html", message="没有找到这个页面或记录。"), 404

    @app.errorhandler(400)
    def bad_request(exc):
        return render_template(
            "error.html",
            message=exc.description
            if request.method == "POST"
            else "请求无效，请检查访问地址。",
        ), 400

    WebController().register(app)
    return app
