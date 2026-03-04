#!/usr/bin/env python3
"""
qwen3.5:4b と簡単な会話を行うテスト用スクリプト。
Ollama が起動している状態で実行してください。
終了するには 'quit' または 'exit' と入力してください。
"""

import sys
from pathlib import Path

# プロジェクトルートをパスに追加
sys.path.insert(0, str(Path(__file__).resolve().parent))

from layer2_control import ollama as ollama_module

MODEL = "qwen3.5:4b"


def main():
    messages = []
    print(f"モデル: {MODEL} で会話を開始します。'quit' または 'exit' で終了。\n")

    while True:
        try:
            user_input = input("あなた: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n終了します。")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q"):
            print("終了します。")
            break

        messages.append({"role": "user", "content": user_input})

        try:
            reply = ollama_module.chat(MODEL, messages)
            messages.append({"role": "assistant", "content": reply})
            print(f"\n{MODEL}: {reply}\n")
        except Exception as e:
            print(f"\nエラー: {e}\n")
            messages.pop()  # 失敗したユーザー入力を戻す


if __name__ == "__main__":
    main()
