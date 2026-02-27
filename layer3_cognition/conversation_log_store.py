"""
会話ログの永続化。ゲーム中の発言を SQLite DB に保存し、MCP サーバーが読み取れるようにする。
"""

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

_DB_PATH: Path | None = None


def _default_db_path() -> Path:
    """DB ファイルのデフォルトパス。環境変数 WEREWOLF_DISCUSSION_DB で上書き可能。"""
    path = os.environ.get("WEREWOLF_DISCUSSION_DB")
    if path:
        return Path(path)
    root = Path(__file__).resolve().parent.parent
    return root / ".werewolf_discussion.db"


def get_log_path() -> Path:
    """現在のログ（DB）パスを返す。"""
    global _DB_PATH
    if _DB_PATH is None:
        _DB_PATH = _default_db_path()
    return _DB_PATH


def _get_connection() -> sqlite3.Connection:
    """DB 接続を返す。必要ならスキーマを作成する。"""
    path = get_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS game_meta (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            player_names_json TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS discussion (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day INTEGER NOT NULL,
            turn INTEGER NOT NULL,
            speaker_id INTEGER NOT NULL,
            content TEXT NOT NULL
        )
        """
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_discussion_order ON discussion (day, turn)"
    )
    conn.commit()
    return conn


def update_log(
    player_names: list[str],
    entries: list[dict[str, Any]],
) -> None:
    """
    会話ログを DB に書き出す。
    entries の各要素は {"day": int, "turn": int, "speaker_id": int, "content": str} を持つ。
    現在の1ゲーム分を置き換える。
    """
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO game_meta (id, player_names_json, updated_at)
            VALUES (1, ?, datetime('now', 'localtime'))
            """,
            (json.dumps(player_names, ensure_ascii=False),),
        )
        cur.execute("DELETE FROM discussion")
        for e in entries:
            cur.execute(
                """
                INSERT INTO discussion (day, turn, speaker_id, content)
                VALUES (?, ?, ?, ?)
                """,
                (
                    e.get("day", 0),
                    e.get("turn", 0),
                    e.get("speaker_id", -1),
                    e.get("content", ""),
                ),
            )
        conn.commit()
    finally:
        conn.close()


def load_log() -> tuple[list[str], list[dict[str, Any]]]:
    """
    会話ログを DB から読み込む。
    戻り値: (player_names, entries)。DB が無いか空の場合は ([], [])。
    """
    path = get_log_path()
    if not path.exists():
        return ([], [])
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute("SELECT player_names_json FROM game_meta WHERE id = 1")
        row = cur.fetchone()
        names = json.loads(row["player_names_json"]) if row else []
        cur.execute(
            "SELECT day, turn, speaker_id, content FROM discussion ORDER BY day, turn"
        )
        entries = [
            {
                "day": r["day"],
                "turn": r["turn"],
                "speaker_id": r["speaker_id"],
                "content": r["content"],
            }
            for r in cur.fetchall()
        ]
        return (names, entries)
    finally:
        conn.close()


def format_log_as_text(
    player_names: list[str],
    entries: list[dict[str, Any]],
    max_entries: int | None = None,
) -> str:
    """
    会話ログをプロンプト用のテキストにフォーマットする。
    """
    def name(pid: int) -> str:
        if 0 <= pid < len(player_names):
            return player_names[pid]
        return f"プレイヤー{pid}"

    if not entries:
        return "（まだ発言なし）"
    sorted_entries = sorted(entries, key=lambda e: (e.get("day", 0), e.get("turn", 0)))
    if max_entries is not None and len(sorted_entries) > max_entries:
        sorted_entries = sorted_entries[-max_entries:]
    lines = [
        "第{}日 ターン{} {}: {}".format(
            e.get("day", 0),
            e.get("turn", 0),
            name(e.get("speaker_id", -1)),
            e.get("content", ""),
        )
        for e in sorted_entries
    ]
    return "\n".join(lines)
