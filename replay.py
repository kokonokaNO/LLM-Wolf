#!/usr/bin/env python3
"""
構造化ログ（JSON）を読み、テキストで再生する。
使い方: python replay.py logs/20260224_153045.json
"""

import argparse
import os
import sys

# プロジェクト直下から layer を import できるようにする
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from layer4_visualizer.replay_log import load_replay_json, replay_to_text


def main():
    parser = argparse.ArgumentParser(description="構造化ログ（JSON）をテキストで再生")
    parser.add_argument("json_path", help="再生するログのJSONファイルパス")
    args = parser.parse_args()

    if not os.path.isfile(args.json_path):
        print("ファイルが見つかりません: {}".format(args.json_path), file=sys.stderr)
        sys.exit(1)

    data = load_replay_json(args.json_path)
    text = replay_to_text(data)
    print(text)


if __name__ == "__main__":
    main()
