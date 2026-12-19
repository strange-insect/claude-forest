#!/usr/bin/env python3
"""実行中の interpreter の識別情報を JSON で出力する。

Usage:
    <python> _interpreter_identity.py

stdout:
    {"executable", "prefix", "stat", "version"} を持つ 1 行の JSON
"""

from __future__ import annotations

import json
import os
import sys


def main() -> int:
    executable = os.path.normcase(os.path.realpath(os.path.abspath(sys.executable)))
    prefix = os.path.normcase(os.path.realpath(os.path.abspath(sys.prefix)))
    stat = os.stat(executable)
    identity = {
        "executable": executable,
        "prefix": prefix,
        "stat": [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns],
        "version": list(sys.version_info[:3]),
    }
    sys.stdout.write(json.dumps(identity, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
