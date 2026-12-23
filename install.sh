#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
if [[ $# -eq 0 || $1 == -* ]]; then set -- install "$@"; fi
for candidate in "${HAGEMDEX_PYTHON:-python3}" python3.14 python3.13 python3.12 python3.11 python "$HOME/miniforge3/bin/python" "$HOME/miniconda3/bin/python"; do
  if "$candidate" -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
    exec "$candidate" -B install.py "$@"
  fi
done
echo 'Python 3.11+ required / 请安装 Python 3.11+ 或设置 HAGEMDEX_PYTHON' >&2
exit 2
