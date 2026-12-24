# cecropia

よく使う機能をまとめた Claude Code の基本プラグイン。

別セッションの Claude との 1問1答・コードレビュー・ファイル書き込みを含む作業、GitHub PR の作成・取得、PlantUML 変換、セッションエクスポートなど、日常的に使うユーティリティを agent と skill として提供する。あわせて、Bash 実行環境の整備やエージェントの停止判定などをフックとして提供する。

## 動作環境

| 項目 | 要件 |
|------|------|
| OS | Linux / macOS / Windows（Git Bash MINGW64） |
| シェル | Bash 3.2 以上（macOS system bash / Git Bash でも動作） |
| Python | 3.10 以上（JSON 解析・パス処理・HTTP リクエスト等を Python stdlib で実行） |
| Git | `create-pr` / `get-pr-info` などリポジトリ操作系を使う場合に必要 |

## 依存コマンド

agent / skill ごとに使用する外部コマンドが異なる。利用するものに対応するコマンドを事前にインストールしておく。

| コマンド | 用途 |
|---------|------|
| Python 3.10+ | JSON 解析・パス処理・HTTP リクエスト等の cross-platform 実装 |
| `gh` | GitHub API・PR 操作 |
| `claude` | Claude Code CLI（`claude -p`） |
| `direnv` | `.envrc` の環境変数を Bash 実行に読み込む場合に必要（任意。未インストールでも他機能は動作する） |

※ 使用可能な python/conda/pyenv が存在する場合、自動的にplugin専用の venv/conda env を作成する

## インストール

```bash
claude plugin install cecropia@claude-forest
```

## 環境変数

| 環境変数 | 適用先 | 説明 |
|---------|-----------|------|
| `CLAUDE_ASK_DEFAULT_MODEL` | `claude-ask` | 使用するモデル。`<model>` または `<model>,<effort>` 形式（区切りはカンマ）。未設定または空文字列の場合は既定モデルを使用する |
| `CLAUDE_REVIEW_DEFAULT_MODEL` | `claude-review` | 同上 |
| `CLAUDE_TASK_DEFAULT_MODEL` | `claude-task` | 同上 |
| `CLAUDEFOREST_DISABLE_DEVELOPMENT_GUIDELINES` | `claude-task` / SessionStart フック | 空文字以外を設定すると開発ガイドラインの参照指示を付加せず、セッションへの注入も行わない |
| `CLAUDEFOREST_DISABLE_AUTO_CONTINUE` | Stop フック | 空文字以外を設定すると停止の判定を行わず、停止をブロックしない |

※ 各 agent の呼び出し時に `model=` / `effort=` を指定した場合はそちらが優先される（ユーザーが明示的に指定した場合のみ使用される）

## agent 一覧

| agent 名 | 説明 |
|---------|------|
| `claude-ask` | 別セッションの Claude と会話する |
| `claude-review` | 別セッションの Claude でコードレビューを行う |
| `claude-task` | 別セッションの Claude にファイル書き込みを含む作業を依頼する。実行中に軌道修正の指示を差し込める |
| `claude-pairing` | 現在の Claude セッションを別セッションの Claude に 1:1 でペアリングする |
| `get-pr-info` | GitHub PR の情報を取得する |
| `plant-uml` | PlantUML ソースコードと 画像(Kroki URL) の相互変換、ソースコードテキスト・Markdownのコードスニペットに対応 |
| `export-session` | Claude Code のセッション会話全文を Markdown ファイルにエクスポートする |

## スキル一覧

| スキル名 | 説明 |
|---------|------|
| `create-pr` | 現在のブランチから GitHub PR を作成する。テンプレート指定に対応 |

## フック一覧

| フック | 説明 |
|---------|------|
| `SessionStart` | `CLAUDE_SESSION_ID` を環境変数として後続プロセスに継承させる |
| `SessionStart`（direnv） | `.envrc` を direnv で評価し、得られた環境変数を後続の Bash 実行に継承させる |
| `SessionStart`（development-guidelines） | 開発ガイドラインをセッションに注入する |
| `SubagentStart` | `CLAUDE_PLUGIN_ROOT` / `CLAUDE_PLUGIN_DATA` を additionalContext 経由で subagent に伝える |
| `PreToolUse`（Bash） | `claude-task` の subagent が作業を開始するとき、呼び出し元の subagent とセッションの ID を作業に記録させる |
| `SubagentStop` | `claude-task` の subagent が開始した作業のうち、実行中のものを中断させる |
| `PostToolUse`（TaskStop） | TaskStop で停止した subagent が開始した `claude-task` の作業のうち、実行中のものを中断させる |
| `SessionEnd` | セッションの subagent が開始した `claude-task` の作業のうち、実行中のものを中断させる |
| `PreToolUse` | ペアリング済みの場合、指定外のセッション ID での `claude-ask` / `claude-review` 呼び出しをブロックする |
| `Stop` | エージェントが停止すべきでないときに停止しようとした場合、停止をブロックして処理を続行させる |

詳細は [hooks](./hooks/overview.md) を参照。
