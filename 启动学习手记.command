#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v python3.12 >/dev/null; then
  print "请先安装 Python 3.12，然后重新打开本文件。"
  read "?按回车退出 "
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  python3.12 -m venv .venv
fi
if ! cmp -s requirements.txt .venv/study-installed.txt; then
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/study-installed.txt
fi
# macOS 的系统服务有时会占用 5000。双击时选择本机可用端口。
if (( $# == 0 )); then
  port=$(.venv/bin/python - <<'PY_PORT'
import errno
import socket

with socket.socket() as probe:
    for port in (5000, 5050, 0):
        try:
            probe.bind(("127.0.0.1", port))
            break
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
    print(probe.getsockname()[1])
PY_PORT
)
  set -- --port "$port"
fi
exec .venv/bin/python run.py "$@"
