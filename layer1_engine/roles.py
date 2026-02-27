"""
人狼ゲームの役職定義。
ワンナイト(4人): 人狼, 狂人, 占い師, 村人
通常(8人): 村人x2, 占い師, 霊媒師, 狩人, 人狼x2, 狂人
"""

from enum import Enum


class Role(str, Enum):
    WEREWOLF = "人狼"   # 黒
    MADMAN = "狂人"     # 白、人狼陣営
    SEER = "占い師"     # 白、村人陣営
    VILLAGER = "村人"   # 白、村人陣営
    MEDIUM = "霊媒師"   # 白、村人陣営。処刑者の黒白を知る
    HUNTER = "狩人"     # 白、村人陣営。一人を守護


def is_village_side(role: Role) -> bool:
    """村人陣営かどうか。人狼・狂人は人狼陣営（狂人は白だが人狼の勝利で勝ち）。"""
    return role not in (Role.WEREWOLF, Role.MADMAN)


def faction_name(role: Role) -> str:
    """役職が属する陣営の名前。"""
    return "村人陣営" if is_village_side(role) else "人狼陣営"


def role_display_name(role: Role) -> str:
    return role.value


def role_from_string(s: str) -> Role | None:
    """役職名の文字列から Role を返す。該当しなければ None。"""
    s = s.strip()
    for r in Role:
        if r.value in s or r.value == s:
            return r
    return None


# ワンナイト人狼 4人用（OneNight/ 参照）
ONE_NIGHT_ROLES = [Role.WEREWOLF, Role.MADMAN, Role.SEER, Role.VILLAGER]

# 通常人狼 8人用（Normal/RULES_ja.md 参照: 村人2, 占い師1, 霊媒師1, 狩人1, 人狼2, 狂人1）
NORMAL_8_ROLES = [
    Role.VILLAGER, Role.VILLAGER,
    Role.SEER, Role.MEDIUM, Role.HUNTER,
    Role.WEREWOLF, Role.WEREWOLF,
    Role.MADMAN,
]
