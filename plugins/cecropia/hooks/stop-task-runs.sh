#!/bin/bash

# SubagentStop フック / TaskStop の PostToolUse フック / SessionEnd フック
# `*-task` の subagent が終了・停止した時点、またはセッションが終了した時点で、
# その subagent・セッションが開始した作業のうち実行中のものを中断させる

PAYLOAD="$(cat)"

# このプラグインの `*-task` の作業の記録（run）が 1 つも無ければ、中断させる対象も無い。
# NOTE: 置き場は _task_run_store.py の runs_root と同じ。tempfile.gettempdir() と同じ順で環境変数を参照する。
TEMP_ROOT="${TMPDIR:-${TEMP:-${TMP:-/tmp}}}"
TEMP_ROOT="${TEMP_ROOT//\\//}"
HAS_RUN=false
for AGENT_FILE in "${CLAUDE_PLUGIN_ROOT}/agents/"*-task.md; do
  AGENT_NAME="$(basename "$AGENT_FILE" .md)"
  if compgen -G "${TEMP_ROOT}/${AGENT_NAME}/${AGENT_NAME}_*/meta.json" >/dev/null; then
    HAS_RUN=true
  fi
done
if [[ "$HAS_RUN" == false ]]; then
  exit 0
fi

EVENT="$(printf '%s' "$PAYLOAD" | sed -n 's/.*"hook_event_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"

# SubagentStop は、このプラグインの `*-task` の subagent だけを対象にする。
# TaskStop・SessionEnd の入力には subagent の種類が無いため、stop-runs が run の記録と照合する。
if [[ "$EVENT" == "SubagentStop" ]]; then
  AGENT_TYPE="$(printf '%s' "$PAYLOAD" | sed -n 's/.*"agent_type"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
  PLUGIN_NAME="$(sed -n 's/.*"name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json" | head -1)"
  if [[ "$AGENT_TYPE" != "${PLUGIN_NAME}:"*"-task" ]]; then
    exit 0
  fi
fi

printf '%s' "$PAYLOAD" | bash "${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" \
  "${CLAUDE_PLUGIN_ROOT}/bin/task-control.py" stop-runs
