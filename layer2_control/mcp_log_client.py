"""
MCP を介して会話ログを取得するクライアント。
layer3 の MCP サーバー（werewolf-conversation）に接続し、get_discussion_log / get_discussion_log_for_day を呼ぶ。
"""

import asyncio
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

# 環境変数 MCP_SERVER_URL で接続先を指定。未設定時は http://127.0.0.1:8001/mcp
DEFAULT_MCP_URL = "http://127.0.0.1:8001/mcp"


def _get_mcp_url() -> str:
    return os.environ.get("MCP_SERVER_URL", DEFAULT_MCP_URL)


async def _fetch_discussion_async(
    max_entries: int | None = None,
    day: int | None = None,
) -> str | None:
    """MCP サーバーから会話ログを取得。失敗時は None。"""
    try:
        from mcp import ClientSession, types
        from mcp.client.streamable_http import streamable_http_client
    except ImportError:
        return None
    url = _get_mcp_url()
    try:
        async with streamable_http_client(url) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                if day is not None:
                    result = await session.call_tool("get_discussion_log_for_day", {"day": day})
                else:
                    result = await session.call_tool(
                        "get_discussion_log",
                        {"max_entries": max_entries} if max_entries is not None else {},
                    )
                if result.is_error or not result.content:
                    return None
                for content in result.content:
                    if isinstance(content, types.TextContent):
                        return content.text
                return None
    except Exception:
        return None


def check_mcp_connection() -> bool:
    """
    MCP サーバーへ接続できるか確認する。
    接続先は環境変数 MCP_SERVER_URL（デフォルト http://127.0.0.1:8001/mcp）。
    戻り値: 接続できれば True、失敗時は False。
    """
    async def _check() -> bool:
        try:
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client
        except ImportError:
            return False
        url = _get_mcp_url()
        try:
            async with streamable_http_client(url) as (read_stream, write_stream, _):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
            return True
        except Exception:
            return False

    try:
        return asyncio.run(_check())
    except Exception:
        return False


def get_mcp_url() -> str:
    """接続先 URL を返す（表示・ログ用）。"""
    return _get_mcp_url()


def get_discussion_log_via_mcp(
    max_entries: int | None = None,
    day: int | None = None,
) -> str | None:
    """
    MCP を介して会話ログを取得する（同期）。
    接続先は環境変数 MCP_SERVER_URL（デフォルト http://127.0.0.1:8001/mcp）。
    失敗時は None を返す（呼び出し側で ctx にフォールバックすること）。
    """
    try:
        return asyncio.run(_fetch_discussion_async(max_entries=max_entries, day=day))
    except Exception:
        return None
