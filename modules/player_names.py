"""
8人用プレイヤー名。表示・プロンプトではIDの代わりに名前を用いる。
"""

PLAYER_NAMES = [
    "アーサー",
    "ケイト",
    "キャスパー",
    "ダイアナ",
    "エドワード",
    "フィオナ",
    "ギルバート",
    "ヘレン",
]


def player_name(player_id: int) -> str:
    """プレイヤーIDに対応する名前を返す。範囲外は「プレイヤー{id}」にフォールバック。"""
    if 0 <= player_id < len(PLAYER_NAMES):
        return PLAYER_NAMES[player_id]
    return f"プレイヤー{player_id}"
