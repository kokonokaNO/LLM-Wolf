"""
OpenAI API クライアント。
環境変数 OPENAI_API_KEY でAPIキーを取得する。
"""

import os

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


def chat(model: str, messages: list[dict]) -> str:
    """
    OpenAI Chat API を呼び出す。
    messages: [{"role": "system"|"user"|"assistant", "content": str}, ...]
    戻り値: 助手の返答テキスト
    """
    if OpenAI is None:
        raise RuntimeError(
            "openai パッケージがインストールされていません。pip install openai でインストールしてください。"
        )
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("環境変数 OPENAI_API_KEY が設定されていません。")
    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(model=model, messages=messages)
    return (response.choices[0].message.content or "").strip()
