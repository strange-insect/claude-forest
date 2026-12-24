#!/usr/bin/env python3
"""conda 環境の Python が、指定した環境に属する Python 3.10 以上かを検証する。

Usage:
    conda run --no-capture-output -p <prefix> <candidate-python> _conda_env_check.py <prefix> <candidate-python>

stdout:
    検証を満たす場合のみ `__plugin_python_ok__`

stderr:
    検証を満たさない場合、満たさなかった条件
"""

from __future__ import annotations

import os
import sys


def normalize(value: str) -> str:
    """パスを比較用の形にする。"""
    return os.path.normcase(os.path.realpath(os.path.abspath(value)))


def main() -> int:
    prefix, candidate = sys.argv[1], sys.argv[2]
    if sys.version_info < (3, 10):
        sys.stderr.write(f"Python {sys.version.split()[0]} is older than 3.10\n")
    elif normalize(sys.prefix) != normalize(prefix):
        sys.stderr.write(f"sys.prefix {sys.prefix} does not match {prefix}\n")
    elif normalize(sys.executable) != normalize(candidate):
        sys.stderr.write(f"sys.executable {sys.executable} does not match {candidate}\n")
    else:
        sys.stdout.write("__plugin_python_ok__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
