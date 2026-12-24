#!/bin/bash

# SessionStart フック
# カレントディレクトリの .envrc を direnv で評価し、得られた環境変数を
# CLAUDE_ENV_FILE 経由で後続の Bash 実行に継承させる。評価と書き出しは bin/direnv-load.py が行う。
#
# SessionStart の発火（startup / resume / clear / compact）ごとに評価し直し、
# CLAUDE_ENV_FILE のうちこのフックが書き出した範囲を評価結果で置き換える。
#
# 前提と安全性:
#   - direnv が PATH に無ければ、このフックが書き出した範囲を削除するだけで何も書き出さない
#   - .envrc が未 allow の場合、direnv はユーザー定義の変数を出力しない。
#     許可していない .envrc が読み込まれることはない

# stdin の hook payload は使わないが、読み捨てないと呼び出し元が SIGPIPE で落ちうる
cat >/dev/null

[[ -n "${CLAUDE_ENV_FILE:-}" ]] || exit 0

# python-wrapper.sh を通す前の PATH を渡す。Git Bash では Python（Windows のプログラム）が扱える
# Windows 形式に変換する。
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*) CECROPIA_DIRENV_HOOK_PATH="$(cygpath -w -p "$PATH")" ;;
  *) CECROPIA_DIRENV_HOOK_PATH="$PATH" ;;
esac
export CECROPIA_DIRENV_HOOK_PATH

exec "${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" "${CLAUDE_PLUGIN_ROOT}/bin/direnv-load.py"
