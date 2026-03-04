"""
layer1_engine: ゲームロジック、役職判定、状態管理
"""

from .roles import (
    Role,
    role_display_name,
    role_from_string,
    is_village_side,
    faction_name,
    ONE_NIGHT_ROLES,
    NORMAL_8_ROLES,
)
from .game import (
    shuffle_roles,
    resolve_vote,
    judge_winner,
    judge_winner_normal,
    check_game_over_normal,
    player_won,
)
from .context import GameContext, SpeechEntry
from .player_names import player_name, PLAYER_NAMES
from .presets import Preset, PRESETS, get_preset, list_preset_ids

__all__ = [
    "Role",
    "role_display_name",
    "role_from_string",
    "is_village_side",
    "faction_name",
    "ONE_NIGHT_ROLES",
    "NORMAL_8_ROLES",
    "shuffle_roles",
    "resolve_vote",
    "judge_winner",
    "judge_winner_normal",
    "check_game_over_normal",
    "player_won",
    "GameContext",
    "SpeechEntry",
    "player_name",
    "PLAYER_NAMES",
    "Preset",
    "PRESETS",
    "get_preset",
    "list_preset_ids",
]
