#!/usr/bin/env python3
"""direnv-load: SessionStart フックの本体。

カレントディレクトリの .envrc を direnv で評価し、Bash ツールの環境との差分を
CLAUDE_ENV_FILE に書き出す。書き出した内容は目印の行で囲み、実行のたびにその範囲だけを
置き換える。前回の結果は、評価に失敗した場合や direnv が無い場合も含めて残さない。

評価の手順:
    1. 起動元のシェルで direnv を適用済みの場合（DIRENV_DIFF がある場合）、
       その適用分をこのプロセスの環境から取り消す
    2. DIRENV_* を外した環境で `direnv export json` を実行し、.envrc を評価する
    3. 評価後の環境とこのプロセスの環境で値が異なる変数を書き出す。PATH は、追加だけで表せる場合は
       追加された要素だけを書き出す

呼び出し（hooks/direnv-load.sh が python-wrapper.sh 経由で起動する）:
    direnv-load.py

環境変数:
    CLAUDE_ENV_FILE            書き出し先。シェルとして source され、他のフックも書き込む
    CECROPIA_DIRENV_HOOK_PATH  python-wrapper.sh を通す前のフックの PATH（Windows では Windows 形式）

stdout: .envrc の読み込みに失敗した場合のみ、対処方法を伝える SessionStart の JSON
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import shlex
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

#: direnv の内部変数の接頭辞。ディレクトリ移動時に環境を切り替えるための値で、Bash ツールでは使わない。
DIRENV_PREFIX = "DIRENV_"

#: .envrc の読み込みに失敗したことをセッションに伝える文言。
LOAD_FAILURE_CONTEXT = (
    "direnv: このディレクトリの .envrc を読み込めませんでした。"
    "未許可の場合は `direnv allow` を実行し、解消しない場合は `direnv export bash` のエラー内容を"
    "確認したうえで、セッションを開始し直す必要がある旨をユーザに通知してください。"
)

#: CLAUDE_ENV_FILE 内で、このフックが書き出した範囲を示す目印の行。
BLOCK_BEGIN = "# >>> cecropia direnv-load >>>"
BLOCK_END = "# <<< cecropia direnv-load <<<"

#: python-wrapper.sh を通す前のフックの PATH を受け取る環境変数。
HOOK_PATH_VAR = "CECROPIA_DIRENV_HOOK_PATH"

#: 起動元で適用済みの設定を取り消すときに対象から外す変数。
#: Windows の direnv は .envrc を MSYS の bash で評価し、MSYS は TERM が未設定なら自ら設定する。
#: そのため PowerShell などから適用すると、.envrc に無い TERM が適用分として DIRENV_DIFF に記録される。
REVERT_EXCLUDED_VARS = frozenset({"TERM"})

#: Windows か。Windows の環境変数名は大文字小文字を区別せず、PATH は `;` 区切りの Windows 形式になる。
IS_WINDOWS = os.name == "nt"


def canon(name: str) -> str:
    """環境変数名を比較用の形にする。Windows では大文字にそろえる。"""
    return name.upper() if IS_WINDOWS else name


def merge_name_variants(values: dict[str, str | None]) -> dict[str, tuple[str, str | None]]:
    """canon() が同じになる変数を 1 つにまとめ、canon() 済みの変数名をキーとする (変数名, 値) を返す。

    Windows の direnv は .envrc を MSYS の bash で評価し、MSYS は `Path` を `PATH`、`SystemRoot` を
    `SYSTEMROOT` のように変数名の表記を変える。direnv は表記の異なる名前を別の変数として扱うため、
    同じ変数が、値を持つ名前と未定義（None）の名前の両方で現れることがある。その場合は値を持つ方を使う。
    """
    merged: dict[str, tuple[str, str | None]] = {}
    for name, value in values.items():
        key = canon(name)
        if value is not None or key not in merged:
            merged[key] = (name, value)
    return merged


def path_entry_key(entry: str) -> str:
    """PATH の要素を比較用の形にする。

    末尾の区切り文字の有無を無視し、Windows では大文字小文字と区切り文字の違いも無視する。
    Windows の direnv は .envrc を MSYS の bash で評価するため、DIRENV_DIFF の適用後の PATH は
    MSYS の変換を通り、適用前の PATH と同じフォルダーでも末尾の `\\` や大文字小文字が異なる。
    """
    separators = "\\/" if IS_WINDOWS else "/"
    return os.path.normcase(entry.rstrip(separators) or entry)


def path_entries(value: str) -> list[str]:
    """PATH の値を、空の要素を除いた要素のリストにする。"""
    return [e for e in value.split(os.pathsep) if e]


def path_entry_keys(value: str) -> list[str]:
    """PATH の値を、空の要素を除いた比較用の要素のリストにする。"""
    return [path_entry_key(e) for e in path_entries(value)]


def decode_diff(raw: str) -> tuple[dict[str, str], dict[str, str]]:
    """DIRENV_DIFF を (適用前の値, 適用後の値) に展開する。

    DIRENV_DIFF は {"p": 適用前, "n": 適用後} の JSON を zlib で圧縮し、URL-safe base64 にした値である。
    どちらの辞書にも、direnv が変更した変数だけが入る。適用前の辞書に無い変数は、適用前は未定義だった。

    Raises:
        binascii.Error, zlib.error, ValueError: 値を展開できない場合
    """
    payload = zlib.decompress(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    data = json.loads(payload.decode("utf-8"))
    return dict(data.get("p") or {}), dict(data.get("n") or {})


def revert_applied(env: dict[str, str], prev: dict[str, str], nxt: dict[str, str]) -> dict[str, str | None]:
    """起動元のシェルで direnv が適用した変更を取り消した値を返す。未定義に戻す変数の値は None。

    PATH は適用前の値に置き換えず、適用で追加された要素だけを取り除く。
    起動後に追加された要素（Git Bash が追加する /usr/bin など）を残すためである。

    Args:
        env: このプロセスの環境変数（キーは canon() 済み）
        prev: DIRENV_DIFF の適用前の値
        nxt: DIRENV_DIFF の適用後の値
    """
    before = merge_name_variants(prev)
    after = merge_name_variants(nxt)
    reverted: dict[str, str | None] = {}
    for key, (name, _) in (after | before).items():
        if name.startswith(DIRENV_PREFIX) or key in REVERT_EXCLUDED_VARS:
            continue
        _, previous = before.get(key, (name, None))
        if key != canon("PATH"):
            reverted[name] = previous
            continue
        _, applied = after.get(key, (name, None))
        added = set(path_entry_keys(applied or "")) - set(path_entry_keys(previous or ""))
        current = env.get(key, "").split(os.pathsep)
        reverted[name] = os.pathsep.join(e for e in current if path_entry_key(e) not in added)
    return reverted


def to_git_bash_path(value: str) -> str:
    """Windows 形式の PATH を Git Bash の形式に変換する。"""
    cygpath = shutil.which("cygpath")
    if cygpath is None:
        raise RuntimeError("cygpath が見つからないため、PATH を Git Bash の形式に変換できません")
    result = subprocess.run(  # noqa: S603
        [cygpath, "-u", "-p", value],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return result.stdout.rstrip("\n")


def split_path_additions(value: str, base: str, original: str) -> tuple[list[str], list[str]] | None:
    """評価後の PATH を、Bash ツールの PATH の前後に加える要素に分ける。

    Args:
        value: 評価後の PATH
        base: .envrc を評価する前の PATH（起動元での適用分を取り消した値）
        original: このプロセスの PATH

    Returns:
        (先頭に加える要素, 末尾に加える要素)。要素の削除や並べ替えを含み、追加だけでは表せない場合は None
    """
    entries, keys, base_keys = path_entries(value), path_entry_keys(value), path_entry_keys(base)
    original_keys = path_entry_keys(original)
    size = len(base_keys)
    for start in range(len(keys) - size + 1):
        end = start + size
        if keys[start:end] != base_keys:
            continue
        # 重複した要素は最初の位置だけが検索順序に影響するため、重複を除いて比べる。
        result = keys[:start] + original_keys + keys[end:]
        if list(dict.fromkeys(result)) == list(dict.fromkeys(keys)):
            return entries[:start], entries[end:]
    return None


def render_path(value: str, base: str, original: str) -> str | None:
    """評価後の PATH を設定する文を返す。追加された要素が無い場合は None。

    追加された要素だけを `$PATH` の前後に加える。Bash ツールはこの文をコマンドラインに含めて実行し、
    Windows ではその長さに上限があるため、PATH 全体は追加だけで表せない場合に限り書き出す。

    Args:
        value: 評価後の PATH
        base: .envrc を評価する前の PATH（起動元での適用分を取り消した値）
        original: このプロセスの PATH
    """
    def quote(path: str) -> str:
        return shlex.quote(to_git_bash_path(path) if IS_WINDOWS else path)

    additions = split_path_additions(value, base, original)
    if additions is None:
        return f"export PATH={quote(value)}"
    front, back = (quote(os.pathsep.join(entries)) if entries else "" for entries in additions)
    if not front and not back:
        return None
    return "export PATH=" + ":".join(part for part in (front, '"$PATH"', back) if part)


def render(changes: dict[str, tuple[str, str | None]], original: dict[str, str], base_path: str) -> str:
    """値が変わった変数を、シェルとして source できる文に変換する。

    Args:
        changes: canon() 済みの変数名をキーとする (変数名, 評価後の値。未定義なら None)
        original: このプロセスの環境変数（キーは canon() 済み）
        base_path: .envrc を評価する前の PATH（起動元での適用分を取り消した値）
    """
    lines = []
    for key, (name, value) in changes.items():
        if value == original.get(key):
            continue
        if value is None:
            lines.append(f"unset {name}")
            continue
        if key == canon("PATH"):
            line = render_path(value, base_path, original[key])
            if line is not None:
                lines.append(line)
            continue
        lines.append(f"export {name}={shlex.quote(value)}")
    return "".join(line + "\n" for line in lines)


def write_block(env_file: Path, body: str) -> None:
    """CLAUDE_ENV_FILE のうち、このフックが書き出した範囲を body で置き換える。

    他のフックが書き込んだ行は残す。body が空の場合は範囲ごと削除する。
    """
    kept: list[str] = []
    inside = False
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines(keepends=True):
            stripped = line.rstrip("\r\n")
            if stripped == BLOCK_BEGIN:
                inside = True
            elif stripped == BLOCK_END:
                inside = False
            elif not inside:
                kept.append(line)
    if kept and not kept[-1].endswith("\n"):
        kept[-1] += "\n"
    if body:
        kept.append(f"{BLOCK_BEGIN}\n{body}{BLOCK_END}\n")
    # source するのは bash なので、Windows でも改行は LF で書く。
    with env_file.open("w", encoding="utf-8", newline="\n") as fp:
        fp.write("".join(kept))


def main() -> int:
    env_file = Path(os.environ["CLAUDE_ENV_FILE"])

    # NOTE: python-wrapper.sh は conda モードで `conda run` を使うため、このプロセスの PATH には
    #       プラグイン用の conda 環境が加わっている。フックの環境の PATH には、wrapper を通す前の値を使う。
    original = {canon(k): v for k, v in os.environ.items()}
    original[canon("PATH")] = original.pop(canon(HOOK_PATH_VAR))
    env = dict(original)

    direnv = shutil.which("direnv", path=original[canon("PATH")])
    if direnv is None:
        write_block(env_file, "")
        return 0

    changes: dict[str, tuple[str, str | None]] = {}

    def apply(name: str, value: str | None) -> None:
        # Windows では PATH の変数名が `Path` などになりうるが、bash は大文字小文字を区別するため `PATH` で書き出す。
        key = canon(name)
        changes[key] = ("PATH" if key == canon("PATH") else name, value)
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value

    raw_diff = env.get(canon("DIRENV_DIFF"), "")
    if raw_diff:
        try:
            prev, nxt = decode_diff(raw_diff)
        except (binascii.Error, zlib.error, ValueError) as exc:
            # NOTE: DIRENV_DIFF は direnv の内部形式で、仕様として公開されていない。
            #       解釈できない場合は取り消しを行わず、適用済みの環境に重ねて評価する。
            print(f"direnv-load: DIRENV_DIFF を解釈できないため、起動元で適用済みの設定を取り消さずに評価します: {exc}",
                  file=sys.stderr)
        else:
            for name, value in revert_applied(env, prev, nxt).items():
                apply(name, value)

    for key in [k for k in env if k.startswith(DIRENV_PREFIX)]:
        del env[key]
    base_path = env[canon("PATH")]

    # 未 allow の .envrc がある場合、direnv は非 0 で終了する（明示的に deny 済みの場合は 0）。
    result = subprocess.run(  # noqa: S603
        [direnv, "export", "json"],
        env=env, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode != 0:
        # 原因は特定できない（未 allow のほか、strict_env 下の未定義変数参照や .envrc 内の非 0 終了でも発生する）。
        # 環境変数は読み込まないまま、対処方法をセッションに伝える。
        write_block(env_file, "")
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": LOAD_FAILURE_CONTEXT,
            }
        }))
        return 0

    exported = json.loads(result.stdout) if result.stdout.strip() else {}
    for name, value in merge_name_variants(exported).values():
        if not name.startswith(DIRENV_PREFIX):
            apply(name, value)

    write_block(env_file, render(changes, original, base_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
