import argparse
import sqlite3

from waitress import serve
from app import create_app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="启动个人学习任务与资料管理系统")
    parser.add_argument("--port", type=int, default=5000, help="本机端口，默认 5000")
    parser.add_argument("--data-dir", help="数据目录，默认使用源码目录下的 instance")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("端口须在 1 至 65535 之间。")
    try:
        app = create_app(args.data_dir)
        print(
            f"请在浏览器打开 http://127.0.0.1:{args.port} ，按 Ctrl+C 停止服务。",
            flush=True,
        )
        serve(app, host="127.0.0.1", port=args.port, threads=1)
    except (sqlite3.Error, OSError, ValueError) as exc:
        parser.exit(
            1, f"无法启动：{exc}。请检查数据目录，若端口被占用可指定 --port 5050。\n"
        )
