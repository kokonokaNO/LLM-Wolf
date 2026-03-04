# 人狼ゲーム（LLMエージェント）

人狼ゲーム研究向けの LLM エージェント実装。基本ルールはnormal。人数・役職はプリセット（ワンナイト4人・normalなど）で指定。

---

## 必要環境

- Python 3.10+
- （Ollama 利用時）[Ollama](https://ollama.com/) とモデル
- （OpenAI 利用時）環境変数 `OPENAI_API_KEY`

## インストール

```bash
# プロジェクトルートで
pip install -r requirements.txt
```

MCP サーバーを使う場合は `mcp[cli]` が入る。ビジュアライザのフロントは `layer4_visualizer/Visualizer/` で `npm install` を別途実行。

---

## 実行方法

### ゲーム（通常の実行）

```bash
python main.py
```

| コマンド | 説明 |
|----------|------|
| `python main.py` | プリセット onenight（ワンナイト4人・既定） |
| `python main.py --preset onenight` | 同上 |
| `python main.py --preset normal` | normal（複数日・昼→処刑→夜） |
| `python main.py --preset normal --human 0` | normalでプレイヤー0を人間が操作 |
| `python main.py --no-log` | ログを保存しない |
| `python main.py --log-dir パス` | ログ保存先を指定（既定は `logs/`） |

実行結果は標準出力に出し、`--no-log` を付けない限り `logs/` にタイムスタンプ付きの `.txt` と `.json` を保存する。

### ログのテキスト再生

保存した構造化ログ（JSON）をテキストで再生する。

```bash
python replay.py logs/YYYYMMDD_HHMMSS.json
```

### MCP サーバー（会話ログ取得）

エージェントが会話ログを MCP 経由で参照する場合は、**ゲームの前に** MCP サーバーを起動する。

```bash
# HTTP で起動（既定ポート 8001）
python -m layer3_cognition.mcp_server http 8001
```

別ターミナルで `python main.py` を実行すると、エージェントは MCP から会話ログを取得する。MCP を起動していない場合は従来どおりゲーム内のコンテキストにフォールバックする。

- 接続先: 環境変数 `MCP_SERVER_URL`（未設定時は `http://127.0.0.1:8001/mcp`）
- stdio のみで使う場合: `python -m layer3_cognition.mcp_server`

### ビジュアライザ

**1. ログ再生（保存した JSON をブラウザで再生）**

```bash
cd layer4_visualizer/Visualizer && npm install && npm run dev
```

ブラウザで http://localhost:5173 を開き、`logs/*.json` を選択して再生。

**2. リアルタイム配信**

```bash
# 事前にビルド
cd layer4_visualizer/Visualizer && npm run build

# プロジェクトルートでサーバー起動（既定 http://localhost:8000）
python -m layer4_visualizer.server
```

ブラウザで http://localhost:8000 を開き、「リアルタイム」で接続してゲーム開始。ゲーム終了後、`logs/` にタイムスタンプ付きの `.json` と `.txt` が自動で保存される。

---

## LLM の切り替え

| 環境変数 | 説明 |
|----------|------|
| `LLM_BACKEND` | `ollama`（既定）または `openai` |
| `OLLAMA_MODEL` | Ollama のモデル名（既定: `qwen2.5:7b`） |
| `OPENAI_API_KEY` | OpenAI 利用時に必須 |

例:

```bash
set LLM_BACKEND=openai
set OPENAI_API_KEY=sk-...
python main.py
```

---

## プロジェクト構成（4層）

| 層 | 役割 |
|----|------|
| **layer1_engine** | ゲームロジック・役職判定・状態管理 |
| **layer2_control** | LLM オーケストレーター・API 通信・人間プレイヤー入力 |
| **layer3_cognition** | 会話ログの永続化（SQLite）と MCP サーバー |
| **layer4_visualizer** | ログ保存・再生・リアルタイム配信サーバー・React UI |

ルールは `RULES.md` / `RULES_ja.md`、詳細は `AGENTS.md` を参照。
