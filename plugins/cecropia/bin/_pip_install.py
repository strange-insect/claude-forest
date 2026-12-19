#!/usr/bin/env python3
"""実行中の interpreter で requirements.txt の依存パッケージをインストールする。

Usage:
    conda run --no-capture-output -p <prefix> <python> _pip_install.py <requirements.txt>

stdout:
    インストールに成功した場合のみ `__plugin_pip_ok__`

exit code:
    pip の exit code
"""

from __future__ import annotations

import subprocess
import sys


def main() -> int:
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", sys.argv[1], "-q", "--disable-pip-version-check"],
        stdout=subprocess.DEVNULL,
    )
    sys.stdout.write("__plugin_pip_ok__" if result.returncode == 0 else "")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
