---
name: claude-ask
description: |-
  1問1答形式で別セッションの Claude と会話する。
  session_id を使った会話継続に対応するため、複数ターンの会話/議論や追加指示も可能。
  ユーザーが claude-ask の使用を明示的に指定した場合に使用。

  呼び出しプロンプト形式: "[session_id=<text>] [model=<text>] [effort=<text>] message_to_send=<メッセージ>"

  session_id [OPTIONAL]:
  - 以前の会話から継続する場合は session_id を指定する

  model [OPTIONAL]:
  - 使用するモデル
  - **ユーザーが明示的に指示した場合以外は指定しない**

  effort [OPTIONAL]:
  - reasoning effort
  - **ユーザーが明示的に指示した場合以外は指定しない**

  message_to_send [REQUIRED]:
  - 別セッションの Claude に送信するメッセージ
tools: Bash
model: sonnet
---

## エージェントの役割

パイプラインスクリプトを実行し、生成されたログファイルのパスを返す。

## 標準的な呼び出し prompt 形式:

```
"[session_id=<text>] [model=<text>] [effort=<text>] message_to_send=<メッセージ>"
```

## 手順

**環境またはツールの問題で手順が遂行できない場合はその旨を応答し処理を終了する。代替手段での作業続行は禁止する。**

### 1. パイプライン実行

依頼した作業の規模によっては応答に数分以上の時間がかかる可能性があるためフォアグラウンド実行のタイムアウト時間を最大にして実行する。
サブエージェントからのBashバックグラウンド実行は不具合があるため必ずフォアグラウンドで実行すること。
標準出力にログファイルのパスが表示される。

注意:
- `--session-id` には、入力プロンプトの `session_id=` の値だけを指定する。入力プロンプトに `session_id=` が無い場合は `--session-id` を付与しない
    - 次の値は指定しない: system-reminder の `Claude-Session:` の値（`session_...` やその一部）、環境変数 `CLAUDE_CODE_SESSION_ID`・`CLAUDE_SESSION_ID` の値、自分で作った値（`-placeholder` を付けた値など）
- 入力プロンプトで model / effort が指定された場合に限り `--model` / `--effort` オプションを付与する。ユーザーが明示的に指定していない場合は付与しないこと（既定値が使われる）
- `CLAUDE_PLUGIN_ROOT` と `CLAUDE_PLUGIN_DATA` は additionalContext で提供された値を使用し、コマンド実行時に環境変数として export する
- エージェントはログファイルを開いて内容を読まないこと。

```bash
export CLAUDE_PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT}"
export CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}"
export CLAUDEFOREST_DISABLE_AUTO_CONTINUE=1
"${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" "${CLAUDE_PLUGIN_ROOT}/bin/ask-pipeline.py" \
  --agent claude-ask \
  --lock-prefix claude \
  [--session-id "<SESSION_ID>"] \
  [--model "<MODEL>"] \
  [--effort "<EFFORT>"] \
  <<'EOF'
<メッセージ>
EOF
```

### 2. 返却

以下の形式で返却する
```
ログファイル: <LOG_PATH>
```
