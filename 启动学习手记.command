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
exec .venv/bin/python run.py "$@"
