"""
人狼ゲームの状態と進行。
ワンナイト: 夜(占い) → 昼(議論・投票) → 結果判定。
通常(8人): 昼(議論・投票・処刑) → 夜(襲撃等) → 勝敗判定。
"""

import random
from typing import Optional

from .roles import Role, is_village_side, ONE_NIGHT_ROLES, NORMAL_8_ROLES


def shuffle_roles(roles: list[Role] | None = None, mode: str | None = None) -> list[Role]:
    """役職をシャッフルして返す。roles を渡すか、mode で onenight / normal を指定。"""
    if roles is not None:
        r = list(roles)
    elif mode == "normal":
        r = list(NORMAL_8_ROLES)
    else:
        r = list(ONE_NIGHT_ROLES)
    random.shuffle(r)
    return r


def resolve_vote(votes: dict[int, int], tie_random: bool = False) -> Optional[int]:
    """
    投票結果から処刑者を決定する。
    最多得票者が1人ならそのプレイヤーIDを返す。
    同点時: tie_random=True なら最多得票者の中からランダムに1人。False なら None（ワンナイト＝村人陣営敗北）。
    """
    if not votes:
        return None
    count: dict[int, int] = {}
    for target in votes.values():
        count[target] = count.get(target, 0) + 1
    max_votes = max(count.values())
    top = [pid for pid, c in count.items() if c == max_votes]
    if len(top) == 1:
        return top[0]
    if tie_random:
        return random.choice(top)
    return None


def judge_winner(
    executed_id: Optional[int],
    player_roles: dict[int, Role],
) -> str:
    """
    勝者陣営を判定する。
    戻り値: "人狼" | "村人" | "村人陣営敗北(同点)"
    """
    if executed_id is None:
        return "村人陣営敗北(同点)"
    executed_role = player_roles.get(executed_id)
    if executed_role == Role.WEREWOLF:
        return "村人"
    return "人狼"


def player_won(agent_id: int, player_roles: dict[int, Role], winner_side: str, alive: set[int] | None = None) -> bool:
    """
    各プレイヤーの勝敗を判定する（ゲーム終了時の公開用）。
    自身が死亡していても、自陣営が勝利条件を満たしていれば勝利とする。
    winner_side は judge_winner / check_game_over_normal の戻り値。alive は未使用（互換のため残す）。
    """
    role = player_roles.get(agent_id)
    if role is None:
        return False
    if winner_side == "村人":
        return is_village_side(role)
    if winner_side == "人狼":
        return not is_village_side(role)
    return not is_village_side(role)


def check_game_over_normal(alive: set[int], player_roles: dict[int, Role]) -> Optional[str]:
    """
    通常モードの終了判定。生存者のみで判定。
    人狼が0人 → 村人陣営の勝利。
    黒以外の人数 <= 黒の人数 → 人狼陣営の勝利。
    それ以外 → None（継続）。
    """
    if not alive:
        return None
    black_alive = sum(1 for i in alive if player_roles.get(i) == Role.WEREWOLF)
    non_black_alive = len(alive) - black_alive
    if black_alive == 0:
        return "村人"
    if non_black_alive <= black_alive:
        return "人狼"
    return None


def judge_winner_normal(
    executed_id: Optional[int],
    night_kill_id: Optional[int],
    player_roles: dict[int, Role],
    player_ids: list[int],
) -> str:
    """
    通常(8人)モードの勝敗。処刑1人・夜の襲撃1人のあとで判定。
    村人陣営の勝利: 人狼が全員いない。
    人狼陣営の勝利: 黒以外の人数 <= 黒の人数。
    """
    dead = set()
    if executed_id is not None:
        dead.add(executed_id)
    if night_kill_id is not None:
        dead.add(night_kill_id)
    alive = set(player_ids) - dead
    result = check_game_over_normal(alive, player_roles)
    if result is not None:
        return result
    # 1日のみの呼び出しで継続中の場合のフォールバック
    return "村人"
