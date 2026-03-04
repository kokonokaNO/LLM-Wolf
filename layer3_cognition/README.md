# layer3_cognition

個別エージェントの**記憶（Memory）**と **MCP サーバー**を担当する層です。

## 役割

- **Memory**: エージェントごとの発言履歴・自己分析・ゲーム内で得た情報の保持と参照
- **MCP サーバー**: 会話ログをエージェントに渡すための MCP サーバー（実装済み）

## 会話ログ MCP サーバー

ゲーム中の発言をファイルに書き出し、MCP の Resource / Tool で取得できるようにしています。

### 構成

- **conversation_log_store**: 会話ログの永続化（SQLite）。`main.py` が発言ごとに `update_log()` で DB に書き出し、MCP サーバーが同じ DB を読み取る。
- **mcp_server**: FastMCP サーバー。
  - **Resource** `werewolf://discussion` … 現在の会話ログ全文（第○日 ターン○ 名前: 発言）
  - **Tool** `get_discussion_log(max_entries?: number)` … 会話ログを取得。`max_entries` で直近 N 件に制限可能。
  - **Tool** `get_discussion_log_for_day(day: number)` … 指定した日の会話ログのみ取得。

### データベース

- SQLite を使用。デフォルト: プロジェクトルートの `.werewolf_discussion.db`
- 環境変数 `WEREWOLF_DISCUSSION_DB` で DB パスを変更可能
- テーブル: `game_meta`（プレイヤー名など）、`discussion`（発言）

### 起動方法

**stdio（Claude Desktop 等の子プロセス用）**

```bash
# プロジェクトルートから
python -m layer3_cognition.mcp_server
```

**Streamable HTTP（開発・検証用）**

```bash
python -m layer3_cognition.mcp_server http [port]
# 例: ポート 8001 で起動
python -m layer3_cognition.mcp_server http 8001
```

クライアントは `http://localhost:8001/mcp` に接続（ポート省略時は 8001）。

### 利用フロー

1. **MCP サーバーを先に起動**（例: `python -m layer3_cognition.mcp_server http 8001`）。
2. ゲーム実行: `python main.py --preset normal` など。発言のたびに `.werewolf_discussion.db` が更新される。
3. **L2 エージェント**は会話ログを MCP 経由で取得する。サーバーが動いていれば `get_discussion_log` / `get_discussion_log_for_day` を呼び、未起動時は従来どおり `GameContext` にフォールバックする。
4. その他の MCP クライアント（Claude Desktop など）で Resource `werewolf://discussion` を読むか、Tool `get_discussion_log` を呼んでも同じログを取得できる。

接続先は環境変数 **MCP_SERVER_URL**（デフォルト `http://127.0.0.1:8001/mcp`）で指定。

## 依存

- `mcp[cli]>=1.0.0`（requirements.txt に記載）
