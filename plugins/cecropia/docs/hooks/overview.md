# hooks

10 つのフックを提供する。agent や skill が正しく動作するための基盤と、Bash 実行環境の整備、エージェントの停止判定、task の作業の中断を行う。

## 一覧

| フック | タイミング | 目的 |
|---|---|---|
| `SessionStart` | セッション開始時 | `CLAUDE_SESSION_ID` を環境変数として後続プロセスに継承させる |
| `SessionStart`（direnv） | セッション開始時 | `.envrc` を direnv で評価し、得られた環境変数を後続の Bash 実行に継承させる |
| `SessionStart`（development-guidelines） | セッション開始時 | 開発ガイドラインを `additionalContext` としてセッションに注入する |
| `SubagentStart` | subagent 起動時 | `CLAUDE_PLUGIN_ROOT` / `CLAUDE_PLUGIN_DATA` を additionalContext 経由で subagent に伝える |
| `PreToolUse`（Bash） | Bash ツール呼び出し前 | `claude-task` の subagent が作業を開始するとき、呼び出し元の subagent とセッションの ID を作業に記録させる |
| `SubagentStop` | subagent 終了時 | `claude-task` の subagent が開始した作業のうち、実行中のものを中断させる |
| `PostToolUse`（TaskStop） | TaskStop ツール実行後 | 停止した subagent が開始した `claude-task` の作業のうち、実行中のものを中断させる |
| `SessionEnd` | セッション終了時 | セッションの subagent が開始した `claude-task` の作業のうち、実行中のものを中断させる |
| `PreToolUse` | Agent ツール呼び出し前 | ペアリング済みの場合、指定外のセッション ID での `claude-ask` / `claude-review` 呼び出しをブロックする |
| `Stop` | エージェントの応答終了時 | 停止すべきでないときに停止しようとした場合、停止をブロックして処理を続行させる |

## SessionStart

セッション開始時に発火し、`CLAUDE_SESSION_ID` を `CLAUDE_ENV_FILE` 経由で後続の subprocess に継承させる。

これにより `export-session` agent が「現在のセッション」を参照できるようになる。

## SessionStart（direnv-load）

SessionStart の発火（`startup` / `resume` / `clear` / `compact`）ごとに `.envrc` を direnv で評価し、その結果を `CLAUDE_ENV_FILE` に書き出す。これにより `.envrc` で定義した環境変数が Bash ツールの実行時に読み込まれる。評価と書き出しは `bin/direnv-load.py` が行う。

### 評価の手順

1. Claude Code の起動元のシェルで direnv を適用済みの場合、`DIRENV_DIFF` に記録された適用前後の値をもとに、その適用分をフックの環境から取り消す
    - `PATH` 以外の変数は適用前の値に戻し、適用前に未定義だった変数は未定義に戻す
    - `PATH` は適用で追加された要素だけを取り除き、それ以外の要素（Git Bash が追加する `/usr/bin` など）は残す。要素は末尾の区切り文字の有無を無視して比べ、Windows では大文字小文字の違いも無視する
    - `TERM` は取り消さない。Windows の direnv は `.envrc` を MSYS の bash で評価し、MSYS は `TERM` が未設定なら自ら設定するため、PowerShell などから適用すると `.envrc` に無い `TERM` が適用分として記録される
    - Windows では大文字小文字だけが異なる変数名（`Path` と `PATH` など）を同じ変数として扱う。MSYS の bash が変数名の表記を変え、direnv が表記の異なる名前を別の変数として記録するためである。手順 2 の評価結果も同様に扱う
2. `DIRENV_*` を外した環境で `direnv export json` を実行し、`.envrc` を評価する
3. 評価後の環境とフックの環境で値が異なる変数を書き出す

`DIRENV_DIFF` を解釈できない場合は、手順 1 を行わずに評価し、その旨を stderr に出力する。この場合、起動元のシェルで適用済みの設定に重ねて評価するため、起動後に `.envrc` から削除した設定は残る。

### 書き出す内容

`CLAUDE_ENV_FILE` はシェルとして source され、他のフックも書き込む。このフックは書き出した内容を `# >>> cecropia direnv-load >>>` と `# <<< cecropia direnv-load <<<` の行で囲み、実行のたびにその範囲だけを置き換える。書き出す内容が無い場合は範囲ごと削除する。

| 対象 | 書き出す内容 |
|---|---|
| 評価後に値が変わった環境変数（`PATH` 以外） | `export NAME=<値>` |
| `PATH` に追加された要素 | `export PATH=<先頭に追加された要素>:"$PATH":<末尾に追加された要素>`（追加が無い側は省略する） |
| 評価後に未定義になった環境変数 | `unset NAME` |
| `DIRENV_*` | 書き出さない（ディレクトリ移動時に環境を切り替えるための direnv の内部変数で、Bash ツールでは使わない） |

Bash ツールは書き出した内容をコマンドラインに含めて実行し、Windows ではその長さに上限があるため、`PATH` は追加された要素だけを書き出す。要素の削除や並べ替えを含み、追加だけでは表せない場合は `PATH` 全体を書き出す。

Windows（Git Bash）では、書き出す要素を `cygpath -u -p` で Git Bash の形式に変換して書き出す。

### 安全性

| 状況 | 動作 |
|---|---|
| direnv が PATH に無い | 何も書き出さない |
| `.envrc` が未 allow | direnv はユーザー定義の変数を出力しないため、環境変数は設定されない。`direnv allow` が必要 |
| `.envrc` の読み込みに失敗 | 何も書き出さない。`additionalContext` で対処方法をセッションに伝える |
| `.envrc` が存在しない | 起動元のシェルで適用済みの設定だけを取り消す。適用済みの設定が無ければ書き出す内容は無い |

`direnv export json` が非 0 で終了した場合を「読み込み失敗」として扱う。hook が知り得るのは終了コードだけで原因は特定できないため、通知は `direnv allow` の案内に限定せず、direnv 側のエラー確認も促す内容にしている。

非 0 になるのは未 allow のほか、`.envrc` 内で `strict_env` を有効にしたうえで未定義変数を参照した場合や、`.envrc` が非 0 で終了した場合である。なお `.envrc` 内のコマンドが失敗した場合や構文エラーがある場合、direnv は 0 で終了し、成功した分の変数だけを出力する（この場合 hook は通知しない）。明示的に `direnv deny` した場合も 0 で終了するため、通知の対象外となる。

### 制約

SessionStart の発火時にだけ評価する。セッション中に `.envrc` を変更した場合や、別の `.envrc` を持つディレクトリへ移動した場合は、次の SessionStart（`/compact` や `/clear`、セッションの再開など）まで反映されない。

## SessionStart（development-guidelines）

セッション開始時に `agents/development-guidelines.txt` を `additionalContext` としてセッションに注入する。実装・修正時に開発ガイドラインを適用するための機能である。

開発ガイドラインはソースコード、ソースコード上のコメント、ドキュメント、全体構成、AIエージェントによる不正行為の各区分を持ち、遵守事項を示す形式で記述する。

### 無効化

環境変数 `CLAUDEFOREST_DISABLE_DEVELOPMENT_GUIDELINES` に空文字以外を設定すると、何も出力せず終了する。

### 適用範囲

このフックは cecropia が提供する。

## SubagentStart

subagent 起動時に発火し、`CLAUDE_PLUGIN_ROOT` と `CLAUDE_PLUGIN_DATA` を `additionalContext` として subagent に渡す。
これらの値は入力コンテキストの一部としてsubagentに伝えられるもので、環境変数として設定されるわけではない。

※ Windows パスの `\` は JSON 出力時に `\\` にエスケープされる。

## PreToolUse（tag-task-start）

`claude-task` の subagent が Bash を実行する直前に発火する。コマンドが `task-control.py start` の場合、入力の `agent_id`（呼び出し元の subagent の ID）と `session_id`（セッションの ID）を `--caller-agent-id` / `--caller-session-id` としてコマンドに加える（`updatedInput`）。`start` はこれらを run に記録する。

## SubagentStop / PostToolUse / SessionEnd（stop-task-runs）

`claude-task` の subagent が終了した時点（SubagentStop）、TaskStop ツールで subagent を停止した直後（PostToolUse）、セッションが終了した時点（SessionEnd）に発火する。run に記録された呼び出し元の ID と、入力の次の値を照合し、一致する run のうち実行中のものの supervisor に作業の中断を要求する。このプラグインの run が 1 つも無い場合は、Python を起動せずに終了する。

- SubagentStop: `agent_id` と、呼び出し元の subagent の ID を照合する
- PostToolUse（TaskStop）: `tool_response.task_id` と、呼び出し元の subagent の ID を照合する
- SessionEnd: `session_id` と、呼び出し元のセッションの ID を照合する

## PreToolUse（claude-pairing）

`claude-pairing` agent によるペアリング実行後に有効になる。

`claude-ask` / `claude-review` の Agent 呼び出し時に発火し、プロンプトにペアリング済みの Claude セッション ID が含まれているかを検証する。含まれていない場合は呼び出しをブロックし、正しい Session ID を通知する。

ペアリングファイル（`$CLAUDE_PLUGIN_DATA/claude-pairing.txt`）が存在しない、または現在の `CLAUDE_SESSION_ID` に対応するエントリがない場合はブロックしない。

## Stop（auto-continue）

エージェントが応答を終えてユーザの入力待ちに戻るときに発火する。ユーザが依頼または承認した作業を、エージェントが完了させずに停止している場合、停止をブロックして処理を続行させる。

| 停止 | 扱いの方針 | 代表例 |
|---|---|---|
| 自分で進められる作業を残した停止 | 続行させる | 未対応・未確認・原因不明の事項を残した報告、作業の宣言だけの発話、自分の成果物の不備を修正せずに「直すなら」と方針だけを示す報告 |
| 不要な指示待ち | 続行させる | 調べれば分かることについて調査の指示を待つ、指示に反して、または指示なしに加えた変更を戻すかどうか尋ねる |
| 完了後の停止 | 許可する | 依頼された作業の完了報告、求められた計画・調査・レビューの結果報告（必須対応に分類した指摘が残っている場合を含む） |
| 質問への回答や相談の途中での停止 | 許可する | 質問への回答、レビューの指摘への対応方針を相談している途中での実装の指示待ち |
| ユーザや外部の結果が必要な停止 | 許可する | 方針の変更についての承認待ち、実行中の処理の結果待ち |

判定条件の全文は、`bin/auto-continue.py` の `JUDGE_PROMPT` に定義する。

判定は `bin/auto-continue.py` が行い、次の順に処理する。

| ステップ | 内容 |
|---|---|
| 1 | `stop_hook_active` が真で、最後の block の後にエージェントがツールを使用していなければ何もしない |
| 2 | 実行中のバックグラウンドタスクがあれば何もしない |
| 3 | transcript からユーザの入力を取得できなければ何もしない |
| 4 | 直近の会話を Haiku に渡し、当てはまる手順の番号、理由、`continue` / `stop` の判定を出力させる |
| 5 | 判定の内容を記録する |
| 6 | 判定が `continue` の場合のみ block を返す |

block 時は、次の形式で出力する。`reason` は固定の文言で、`bin/auto-continue.py` の `CONTINUE_REASON` に定義する。

```json
{"decision": "block", "reason": "<CONTINUE_REASON>"}
```

### 判定に渡す会話

transcript から直近 6 ターンの会話を抽出する。ターンは、ユーザの入力から次のユーザの入力の直前までとする。

会話の巻き戻しで取り消された入力も transcript に残るため、最後のレコードから `parentUuid` をたどり、現在の会話に属するレコードだけを対象とする。会話の圧縮の境界では `parentUuid` が空になるため、`logicalParentUuid` をたどる。

| 事象 | transcript 上の記録 | 扱い |
|---|---|---|
| ユーザの入力 | `origin.kind` が `human` の `user` レコード | 新しいターンを開始する |
| 作業中に送信された追加指示 | `commandMode` が `prompt`、`origin.kind` が `human` の attachment | 進行中のターンに含める |
| `AskUserQuestion` への回答 | `toolUseResult.answers` を持つ `user` レコード | 質問、回答、回答への補足（`annotations` の `notes`）を進行中のターンに含める |
| ユーザによる中断 | 本文が `[Request interrupted` で始まる `user` レコード | 中断されたことを進行中のターンに含める |
| 停止の block | `isMeta` が真で、本文が `Stop hook feedback:` で始まる `user` レコード | block されたことを進行中のターンに含める |

エージェントの発話は、上記の各事象の直前のものと、最後の発話を含める。ユーザの入力の直前の発話は、その入力と同じターンに含める。最後の発話は payload の `last_assistant_message` から取得する。

transcript のうち JSON として解釈できない行（NUL バイトのみの行、途中で途切れた行など）は読み飛ばす。

### バックグラウンドタスクの検出

payload の `background_tasks` が空かどうかで判定する。この配列には実行中のタスクだけが列挙される。subagent は、起動したものも `SendMessage` で再開したものも含まれる。

```json
[{"id": "bs3ojygq9", "type": "shell", "status": "running",
  "description": "sleep 120", "command": "sleep 120"},
 {"id": "a826a6e05264d2fa2", "type": "subagent", "status": "running",
  "description": "sleep 25", "agent_type": "general-purpose"}]
```

### 判定の委譲

判定は `claude -p --safe-mode --model haiku --effort medium --max-turns 1 --tools "" --no-session-persistence` を別プロセスとして起動して行う。`--safe-mode` は子プロセス側のプラグインとフックを無効化するため、このフック自身が再帰的に起動することはない。判定に不要なツールの使用とセッションの保存は無効にする。

`claude` が PATH に無い場合、および判定の出力を解釈できない場合は何も出力せず、エージェントはそのまま停止する。

### 判定の記録

判定のたびに、`${CLAUDE_PLUGIN_DATA}/auto-continue/<YYYY-MM-DD>.jsonl` に 1 行を追記する。`stop` と判定した場合も記録する。30 日より古いファイルは、記録時に削除する。

| 項目 | 内容 |
|---|---|
| `timestamp` | 判定した日時 |
| `session_id` | 停止したセッションの ID |
| `plugin_version` | プラグインのバージョン |
| `verdict` | `continue` または `stop`。判定の出力を解釈できない場合は空文字 |
| `step` | 判定を確定した `JUDGE_PROMPT` の手順の番号 |
| `reason` | Haiku が出力した判定の理由。判定の出力を解釈できない場合は出力の全文 |
| `conversation` | 判定に渡した会話 |

次のコマンドで、続行させた判定の理由を一覧できる。

```bash
jq -r 'select(.verdict == "continue") | [.timestamp, .session_id, .step, .reason] | @tsv' \
  ~/.claude/plugins/data/cecropia-claude-forest/auto-continue/*.jsonl
```

### 無効化

環境変数 `CLAUDEFOREST_DISABLE_AUTO_CONTINUE` に空文字以外を設定すると、判定を行わず何も出力せず終了する。

### block 後の再停止

block の後に再び停止したとき、payload の `stop_hook_active` は真になる。この場合は、transcript のうち最後の block より後の記録から扱いを決める。

| block の後の行動 | 扱い |
|---|---|
| 文章だけを返して停止した | エージェントが停止を選択したものとして、判定せずに停止を許可する |
| ツールを使用してから停止した | 残作業や新たな問題がありうるため、通常の停止と同じく判定する |
