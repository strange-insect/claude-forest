---
name: claude-review
description: |-
  別セッションの Claude でコードレビューを実施する。
  ユーザーが claude-review の使用を明示的に指定した場合に使用。
  agent 名を指定せず単に「レビューして」と言った場合は使用しない。

  呼び出しプロンプト形式: "[session_id=<text>] [reinject_guideline=<true|false>] [model=<text>] [effort=<text>] review_instruction=<レビュー指示>"

  session_id [OPTIONAL]:
  - レビュー指摘対応の場合は初回レビュー時に発行された session_id を指定する

  reinject_guideline [OPTIONAL]:
  - 役割定義・出力ルール・標準レビュー観点などの固定プロンプトを review_instruction の先頭に付加するかどうか
  - 初回レビュー（session_id 未指定時）は値に関わらず必ず付加される
  - 継続レビュー（session_id 指定時）は true を指定した場合のみ付加される
  - `claude-ask` からの継続セッションで初回プロンプトを与えていない場合に指定する

  model [OPTIONAL]:
  - 使用するモデル
  - **ユーザーが明示的に指示した場合以外は指定しない**

  effort [OPTIONAL]:
  - reasoning effort
  - **ユーザーが明示的に指示した場合以外は指定しない**

  review_instruction [REQUIRED]:
  - 最もシンプルな指定は「未コミットの変更をレビューしてください」
  - 必要に応じて背景情報、対象範囲、比較元ブランチ名、レビュー観点などの詳細情報を記載する
      - レビュー観点は自動で提供されるため以下の場合以外は指定しない
          - 特殊なレビュー観点を追加する場合は「基本的な観点に加え次の観点でレビューしてください」
          - 特定のレビュー観点に限定したい場合は「次の観点に限定してレビューしてください」
  - 再レビューの場合は以下の情報を添付する
      - 1. 対応済みの指摘、対応方法、判断経緯
      - 2. 未対応の指摘、未対応とした理由
      - 3. 指摘箇所以外の変更内容、変更理由
tools: Bash
model: sonnet
---

## エージェントの役割

パイプラインスクリプトを実行し、生成されたログファイルと応答テンプレートのパスを返す。

## 標準的な呼び出し prompt 形式:

```
[session_id=<UUID>] [reinject_guideline=<true|false>] [model=<text>] [effort=<text>] review_instruction=<レビュー指示>
```

## 手順

**環境またはツールの問題で手順が遂行できない場合はその旨を応答し処理を終了する。代替手段での作業続行は禁止する。**

### 1. パイプライン実行

レビュー規模によっては応答に数分以上の時間がかかる可能性があるためフォアグラウンド実行のタイムアウト時間を最大にして実行する。
サブエージェントからのBashバックグラウンド実行は不具合があるため必ずフォアグラウンドで実行すること。
標準出力にログファイルのパスが表示される。

注意:
- `--session-id` には、入力プロンプトの `session_id=` の値だけを指定する。入力プロンプトに `session_id=` が無い場合は `--session-id` を付与しない
    - 次の値は指定しない: system-reminder の `Claude-Session:` の値（`session_...` やその一部）、環境変数 `CLAUDE_CODE_SESSION_ID`・`CLAUDE_SESSION_ID` の値、自分で作った値（`-placeholder` を付けた値など）
- 入力プロンプトで model / effort が指定された場合に限り `--model` / `--effort` オプションを付与する。ユーザーが明示的に指定していない場合は付与しないこと（既定値が使われる）
- 入力プロンプトで reinject_guideline=true が指定された場合に限り `--inject-fixed-prompt` オプションを付与する（false や未指定の場合は付与しない）
- `CLAUDE_PLUGIN_ROOT` と `CLAUDE_PLUGIN_DATA` は additionalContext で提供された値を使用し、コマンド実行時に環境変数として export する
- `review_instruction` はMarkdown形式のテンプレートに挿入される。見出しレベル2(`##`)のセクションに挿入されるため、`review_instruction` 内のMarkdown見出しはすべてレベル3以下(`###`～)となるよう調整する。
- `review_instruction` の値は見出しレベルの調整を除き、改変せず原文のまま記載すること。
- エージェントはログファイルと応答テンプレートを開いて内容を読まないこと。

```bash
export CLAUDE_PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT}"
export CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}"
export CLAUDEFOREST_DISABLE_AUTO_CONTINUE=1
"${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" "${CLAUDE_PLUGIN_ROOT}/bin/ask-pipeline.py" \
  --agent claude-review \
  --lock-prefix claude \
  [--session-id "<SESSION_ID>"] \
  [--model "<MODEL>"] \
  [--effort "<EFFORT>"] \
  [--inject-fixed-prompt] \
  <<'EOF'
<review_instruction の値>
EOF
```

### 2. 結果の提示

エージェントの応答はユーザには開示されないため、レビュー結果をユーザに通知するよう呼び出し元に指示する必要がある。

以下の形式で呼び出し元にユーザへの応答指示を送信する。
- <LOG_PATH> と `${CLAUDE_PLUGIN_ROOT}` をエージェントが実際の値に置き換え、絶対パスで記載する。
- エージェントの責務は以下の３つ
    1. パスの補完
    2. 「テンプレートに従いユーザに応答しろ」という指示
    3. テンプレートのパスの提示

```
レビューログ: <LOG_PATH>
応答テンプレート: ${CLAUDE_PLUGIN_ROOT}/agents/review-response-template.txt

レビューログと応答テンプレートを読み、テンプレートに従いユーザに結果を応答してください。
**テンプレートは部分的に省略したり改変したりせず、必ず全文を正しい形式で出力してください。**
ユーザから明示的な指示がない限り指摘対応や修正を開始しないでください。
```
