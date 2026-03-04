#!/usr/bin/env python3
"""
特定のゲームログをLLM（qwen3.5:4bなど）に分析させるスクリプト。

使い方:
  python analyze_log.py logs/20260303_215540.txt
  python analyze_log.py logs/20260303_215540.json
  python analyze_log.py logs/20260303_215540.txt --model qwen2.5:7b

  .txt … そのまま読み込み
  .json … 再生用JSONをテキストに変換してから分析

Ollama が起動している状態で実行してください。
"""

import argparse
import sys
from pathlib import Path

# プロジェクトルートをパスに追加
sys.path.insert(0, str(Path(__file__).resolve().parent))

from layer2_control import ollama as ollama_module
from layer4_visualizer.replay_log import load_replay_json, replay_to_text

DEFAULT_MODEL = "qwen3.5:4b"

ANALYSIS_PROMPT = """以下は人狼ゲームの実行ログです。このログを分析し、以下の観点で簡潔にまとめてください。

1. ゲームの概要（役職構成・モード・結果）
2. 重要な転換点（占いCO・霊媒結果・処刑・襲撃など）
3. プレイヤー（エージェント）の議論や投票の傾向で気づいた点
4. 村陣営・人狼陣営の勝因・敗因の考察（任意）

日本語で回答してください。

---
ログ:
"""
# トークン制限を考慮し、長いログは末尾を優先して送る
MAX_LOG_CHARS = 120000


def load_log_text(path: Path) -> str:
    """ログファイルをテキストとして読み込む。.json の場合は再生テキストに変換。"""
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(f"ログファイルが見つかりません: {path}")

    suffix = path.suffix.lower()
    if suffix == ".json":
        data = load_replay_json(str(path))
        return replay_to_text(data)
    if suffix == ".txt":
        return path.read_text(encoding="utf-8")
    # 拡張子がなくてもテキストとして試す
    return path.read_text(encoding="utf-8")


def analyze(log_path: Path, model: str) -> str:
    """ログを読み込み、LLMに分析させる。"""
    raw = load_log_text(log_path)
    if len(raw) > MAX_LOG_CHARS:
        raw = "... (先頭を省略)\n\n" + raw[-MAX_LOG_CHARS:]
    prompt = ANALYSIS_PROMPT + raw
    messages = [{"role": "user", "content": prompt}]
    return ollama_module.chat(model, messages)


def main():
    parser = argparse.ArgumentParser(
        description="ゲームログをLLMで分析する",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "log_path",
        type=Path,
        help="分析するログファイル（.txt または .json）",
    )
    parser.add_argument(
        "--model",
        "-m",
        default=DEFAULT_MODEL,
        help=f"使用するOllamaモデル（既定: {DEFAULT_MODEL}）",
    )
    args = parser.parse_args()

    try:
        result = analyze(args.log_path, args.model)
        print("\n=== 分析結果 ===\n")
        print(result)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
