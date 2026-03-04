"""
人数・役職のプリセット。基本ルールはnormal（昼→処刑→夜のサイクル）。
single_day=True のプリセットは「1日のみ」で議論→投票→結果とする（ワンナイト系）。
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .roles import Role


@dataclass(frozen=True)
class Preset:
    """ゲームの人数と役職セットのプリセット。"""
    id: str
    name: str
    num_players: int
    roles: "list[Role]"
    single_day: bool


def get_preset(preset_id: str) -> Preset:
    """プリセットIDから Preset を返す。存在しなければ KeyError。"""
    return PRESETS[preset_id]


def list_preset_ids() -> list[str]:
    """登録済みプリセットIDのリスト。"""
    return list(PRESETS.keys())


# 遅延参照のため、presets の実体は roles 読み込み後に定義する
def _build_presets() -> dict[str, Preset]:
    from .roles import Role, ONE_NIGHT_ROLES, NORMAL_8_ROLES
    return {
        "onenight": Preset(
            id="onenight",
            name="ワンナイト（4人）",
            num_players=4,
            roles=ONE_NIGHT_ROLES,
            single_day=True,
        ),
        "normal": Preset(
            id="normal",
            name="normal",
            num_players=8,
            roles=NORMAL_8_ROLES,
            single_day=False,
        ),
    }


PRESETS: dict[str, Preset] = _build_presets()
