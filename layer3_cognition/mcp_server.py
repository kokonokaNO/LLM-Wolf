"""
会話ログをエージェントに渡すための MCP サーバー。
Resource と Tool でゲーム中の議論ログを公開する。
"""

try:
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError:
    import sys
    print("エラー: mcp がインストールされていません。", file=sys.stderr)
    print("  現在の環境（例: venv_llama）で次を実行してください:", file=sys.stderr)
    print('  pip install "mcp[cli]"', file=sys.stderr)
    sys.exit(1)

from .conversation_log_store import load_log, format_log_as_text

mcp = FastMCP(
    "werewolf-conversation",
    json_response=True,
)


@mcp.resource("werewolf://discussion")
def get_discussion_resource() -> str:
    """
    現在の会話ログを取得する（Resource）。
    ゲーム実行中に main が conversation_log_store へ書き出した内容を返す。
    """
    player_names, entries = load_log()
    return format_log_as_text(player_names, entries)


@mcp.tool()
def get_discussion_log(max_entries: int | None = None) -> str:
    """
    人狼ゲームの会話ログを取得する。
    ゲーム中の発言（第○日 ターン○ 名前: 発言）が時系列で返る。

    Args:
        max_entries: 取得する最大発言数。省略時は全て。指定時は直近 N 件。
    """
    player_names, entries = load_log()
    return format_log_as_text(player_names, entries, max_entries=max_entries)


@mcp.tool()
def get_discussion_log_for_day(day: int) -> str:
    """
    指定した日の会話ログのみを取得する。

    Args:
        day: 日付（第○日）。
    """
    player_names, entries = load_log()
    day_entries = [e for e in entries if e.get("day") == day]
    return format_log_as_text(player_names, day_entries)


def run_stdio() -> None:
    """stdio トランスポートでサーバーを起動（Claude Desktop 等で利用）。"""
    mcp.run(transport="stdio")


def run_http(host: str = "127.0.0.1", port: int = 8001) -> None:
    """Streamable HTTP でサーバーを起動（開発・検証用）。"""
    try:
        mcp.run(transport="streamable-http", host=host, port=port)
    except TypeError:
        # 古い mcp では host/port を run() に渡せない場合がある
        mcp.settings.host = host
        mcp.settings.port = port
        mcp.run(transport="streamable-http")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "http":
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8001
        run_http(port=port)
    else:
        run_stdio()
