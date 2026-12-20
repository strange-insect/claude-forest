# python-wrapper

Python スクリプトを実行するための共通エントリポイント。agent・内部スクリプトからの Python 実行はすべてこの wrapper を経由する。

## 基本情報

| 項目 | 値 |
|---|---|
| 実装 | `bin/python-wrapper.sh` |
| ターゲット Python バージョン | 3.12 |
| 最低動作バージョン | 3.10 |

## 呼び出し形式

```bash
"${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" <script.py> [args...]
"${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" -c '<inline code>'
"${CLAUDE_PLUGIN_ROOT}/bin/python-wrapper.sh" -m <package> [args...]
```

Windows の conda モードでは、改行を含む引数を渡せない（`conda run` が受け付けないため）。

## Python 実行環境の解決順序

起動時に以下の 2 フェーズで有効な Python 環境を探す。

### Fast path（設定済み環境の再利用）

`TREEHOPPER_CONDA_ENV` / `TREEHOPPER_PYTHON` が設定されていて有効な場合はそのまま利用し、full resolution をスキップする。

| ステップ | 条件 |
|---|---|
| 1 | `TREEHOPPER_CONDA_ENV` が有効なら conda モードで即時実行 |
| 2 | `TREEHOPPER_PYTHON` が有効なら venv モードで即時実行。設定されていて無効な場合は WARN を出力して full resolution へ進む |

※ wrapper が環境を確定すると `TREEHOPPER_CONDA_ENV` または `TREEHOPPER_PYTHON` を export するため、wrapper から起動された Python がさらに wrapper を呼ぶ場合はここで確定し、full resolution は走らない。

### Full resolution（環境の新規解決）

fast path に当てはまらない場合に実行する。

| ステップ | 条件 |
|---|---|
| 3 | `${CLAUDE_PLUGIN_DATA}/venv` が存在して有効なら `TREEHOPPER_PYTHON` に設定 |
| 4 | plugin 固有の conda 環境が存在して有効なら `TREEHOPPER_CONDA_ENV` に設定 |
| 5 | `pyenv` → `conda` → `python3` / `python` の順で新規 venv/conda env を作成（成功したら `TREEHOPPER_PYTHON` または `TREEHOPPER_CONDA_ENV` に設定） |
| 6 | いずれも失敗した場合は固定メッセージを出力して終了 |

環境が確定すると、その結果を `TREEHOPPER_PYTHON` または `TREEHOPPER_CONDA_ENV` として環境変数に export する。

ステップ 3・4 で既存の venv / conda 環境が有効でないと判定された場合は、自動再作成せず、後続のステップへも進まずに固定メッセージを出力して終了する。`TREEHOPPER_PYTHON` に有効な Python を指定すると、この状態から復旧できる。

ステップ 5 で作成に失敗した venv / conda 環境は削除してから次の候補へ進む。

※ **「有効」の判定条件**
- `TREEHOPPER_CONDA_ENV`：
    - 変数が非空 かつ `conda` が PATH 上にある
    - 環境名に対応する conda prefix と、その配下の Python 実行ファイルを特定できる
    - Python 3.10 以上で、`sys.prefix` と `sys.executable` が特定した環境と一致する
- `TREEHOPPER_PYTHON`：
    - 実行ファイルとして存在する
    - Python 3.10 以上 かつ `venv` モジュールが利用可能
    - venv 以外の Python（システムの Python など）も指定できる
- `${CLAUDE_PLUGIN_DATA}/venv`：
    - `TREEHOPPER_PYTHON` の条件を満たす
    - venv の `pyvenv.cfg` が存在する

## 実行モード

| モード | 実行方法 |
|---|---|
| venv モード | `TREEHOPPER_PYTHON` の値で `exec <python> <args>` |
| conda モード | `exec conda run --no-capture-output -p <prefix> <absolute-python> <args>` |

## 依存パッケージのインストール

exec 直前に requirements 本文と使用する interpreter の識別情報を比較し、依存パッケージのインストール成功時に以下へ記録する。

| ファイル | 内容 |
|---|---|
| `${CLAUDE_PLUGIN_DATA}/requirements.txt` | `${CLAUDE_PLUGIN_ROOT}/requirements.txt` の内容 |
| `${CLAUDE_PLUGIN_DATA}/requirements.interpreter.json` | `sys.executable`、`sys.prefix`、Python バージョン、実行ファイル情報 |

| 状態 | 動作 |
|---|---|
| `requirements.txt` が存在しない | 何もしない |
| requirements 本文と interpreter の識別情報が一致 | インストールを省略 |
| いずれかが一致しない | 選択済み interpreter で `pip install -r requirements.txt` を実行して記録を更新 |
| `pip install` が失敗 | `ERROR` を stderr に出力して異常終了 |

依存パッケージのインストールに成功した場合だけ記録を更新する。インストールに失敗した場合、指定された Python 処理は開始しない。

## 環境変数

| 変数 | 用途 |
|---|---|
| `CLAUDE_PLUGIN_ROOT` | 必須。wrapper 自身の位置の基準（未設定時は即終了） |
| `CLAUDE_PLUGIN_DATA` | プラグイン固有データディレクトリ。python実行環境(venv等)の管理に使用 |

## エラーメッセージ

| 状況 | メッセージ |
|---|---|
| `CLAUDE_PLUGIN_DATA` が設定されていない | `Python runtime for this plugin could not be prepared. CLAUDE_PLUGIN_DATA is not set. Ensure the plugin data directory is available (e.g. export CLAUDE_PLUGIN_DATA in the agent prompt).` |
| 有効な Python が PATH 上に見つからない | `Python runtime for this plugin could not be prepared. Install pyenv, conda, python3, or python and make it available on PATH.` |
| 環境作成に失敗した | `Python runtime for this plugin could not be prepared. Failed to create the plugin Python environment.` |
| conda 環境の Python を検証できなかった | `WARN: conda environment validation failed: <python>` に続けて `conda run` の出力 |
| 依存パッケージのインストール記録を保存できなかった | `ERROR: Failed to record installed Python dependencies.` |
| 必須依存パッケージのインストールに失敗した | `ERROR: Required Python dependencies for this plugin could not be installed. The requested Python process was not started.` |
