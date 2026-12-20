#!/bin/bash

# Bash の PreToolUse フック
# このプラグインの `*-task` subagent が task-control.py start を実行するとき、
# 呼び出し元の subagent とセッションの ID をコマンドに加え、run に記録させる

PAYLOAD="$(cat)"

if [[ "$PAYLOAD" != *task-control.py* || "$PAYLOAD" != *start* ]]; then
  exit 0
fi

AGENT_TYPE="$(printf '%s' "$PAYLOAD" | sed -n 's/.*"agent_type"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
PLUGIN_NAME="$(sed -n 's/.*"name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json" | head -1)"

if [[ "$AGENT_TYPE" != "${PLUGIN_NAME}:"*"-task" ]]; then
  exit 0
fi

printf '%s' "$PAYLOAD" | bash "${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" \
  "${CLAUDE_PLUGIN_ROOT}/bin/task-control.py" tag-start
