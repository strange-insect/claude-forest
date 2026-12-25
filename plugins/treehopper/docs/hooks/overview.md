# hooks

7 つのフックを提供する。いずれも agent が正しく動作するための基盤となる。

## 一覧

| フック | タイミング | 目的 |
|---|---|---|
| `SessionStart` | セッション開始時 | `CLAUDE_SESSION_ID` を環境変数として後続プロセスに継承させる |
| `SubagentStart` | subagent 起動時 | `CLAUDE_PLUGIN_ROOT` / `CLAUDE_PLUGIN_DATA` を additionalContext 経由で subagent に伝える |
| `PreToolUse`（Bash） | Bash ツール呼び出し前 | `opencode-task` の subagent が作業を開始するとき、呼び出し元の subagent とセッションの ID を作業に記録させる |
| `SubagentStop` | subagent 終了時 | `opencode-task` の subagent が開始した作業のうち、実行中のものを中断させる |
| `PostToolUse`（TaskStop） | TaskStop ツール実行後 | 停止した subagent が開始した `opencode-task` の作業のうち、実行中のものを中断させる |
| `SessionEnd` | セッション終了時 | セッションの subagent が開始した `opencode-task` の作業のうち、実行中のものを中断させる |
| `PreToolUse` | Agent ツール呼び出し前 | ペアリング済みの場合、指定外のセッション ID での `opencode-ask` / `opencode-review` 呼び出しをブロックする |

## SessionStart

セッション開始時に発火し、`CLAUDE_SESSION_ID` を `CLAUDE_ENV_FILE` 経由で後続の subprocess に継承させる。

## SubagentStart

subagent 起動時に発火し、`CLAUDE_PLUGIN_ROOT` と `CLAUDE_PLUGIN_DATA` を `additionalContext` として subagent に渡す。
これらの値は入力コンテキストの一部としてsubagentに伝えられるもので、環境変数として設定されるわけではない。

※ Windows パスの `\` は JSON 出力時に `\\` にエスケープされる。

## PreToolUse（tag-task-start）

`opencode-task` の subagent が Bash を実行する直前に発火する。コマンドが `task-control.py start` の場合、入力の `agent_id`（呼び出し元の subagent の ID）と `session_id`（セッションの ID）を `--caller-agent-id` / `--caller-session-id` としてコマンドに加える（`updatedInput`）。`start` はこれらを run に記録する。

## SubagentStop / PostToolUse / SessionEnd（stop-task-runs）

`opencode-task` の subagent が終了した時点（SubagentStop）、TaskStop ツールで subagent を停止した直後（PostToolUse）、セッションが終了した時点（SessionEnd）に発火する。run に記録された呼び出し元の ID と、入力の次の値を照合し、一致する run のうち実行中のものの supervisor に作業の中断を要求する。このプラグインの run が 1 つも無い場合は、Python を起動せずに終了する。

- SubagentStop: `agent_id` と、呼び出し元の subagent の ID を照合する
- PostToolUse（TaskStop）: `tool_response.task_id` と、呼び出し元の subagent の ID を照合する
- SessionEnd: `session_id` と、呼び出し元のセッションの ID を照合する

## PreToolUse（opencode-pairing）

`opencode-pairing` agent によるペアリング実行後に有効になる。

`opencode-ask` / `opencode-review` の Agent 呼び出し時に発火し、プロンプトにペアリング済みの opencode セッション ID が含まれているかを検証する。含まれていない場合は呼び出しをブロックし、正しい Session ID を通知する。

ペアリングファイル（`$CLAUDE_PLUGIN_DATA/opencode-pairing.txt`）が存在しない、または現在の `CLAUDE_SESSION_ID` に対応するエントリがない場合はブロックしない。
