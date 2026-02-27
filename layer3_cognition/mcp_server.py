"""
会話ログをエージェントに渡すための MCP サーバー。
Resource と Tool でゲーム中の議論ログを公開する。
"""

from mcp.server.fastmcp import FastMCP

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


def run_stdio() -> None:
    """stdio トランスポートでサーバーを起動（Claude Desktop 等で利用）。"""
    mcp.run(transport="stdio")


def run_http(host: str = "127.0.0.1", port: int = 8001) -> None:
    """Streamable HTTP でサーバーを起動（開発・検証用）。"""
    mcp.run(transport="streamable-http", host=host, port=port)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "http":
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8001
        run_http(port=port)
    else:
        run_stdio()
