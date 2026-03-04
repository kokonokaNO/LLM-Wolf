"""
人数・役職のプリセット。基本ルールはnormal（昼→処刑→夜のサイクル）。
single_day=True のプリセットは「1日のみ」で議論→投票→結果とする（ワンナイト系）。
プリセットは presets.csv（プロジェクトルート）で上書き・追加できる。
"""

import csv
import os
from dataclasses import dataclass
from pathlib import Path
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


def _presets_csv_path() -> Path:
    """presets.csv のパス（プロジェクトルート）。"""
    return Path(__file__).resolve().parent.parent / "presets.csv"


def _parse_single_day(s: str) -> bool:
    s = (s or "").strip().lower()
    return s in ("1", "true", "yes", "on")


def _load_presets_from_csv() -> "dict[str, Preset]":
    """presets.csv からプリセットを読み込む。不正行はスキップ。"""
    from .roles import Role, role_from_string

    out: dict[str, Preset] = {}
    path = _presets_csv_path()
    if not path.is_file():
        return out
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "id" not in reader.fieldnames or "roles" not in reader.fieldnames:
            return out
        for row in reader:
            try:
                pid = (row.get("id") or "").strip()
                name = (row.get("name") or pid)
                num_players = int((row.get("num_players") or "0").strip())
                single_day = _parse_single_day(row.get("single_day") or "false")
                roles_str = (row.get("roles") or "").strip()
            except (ValueError, TypeError):
                continue
            if not pid or num_players < 1:
                continue
            role_names = [s.strip() for s in roles_str.split(",") if s.strip()]
            if len(role_names) != num_players:
                continue
            roles: list[Role] = []
            for rn in role_names:
                r = role_from_string(rn)
                if r is None:
                    roles.clear()
                    break
                roles.append(r)
            if len(roles) != num_players:
                continue
            out[pid] = Preset(id=pid, name=name, num_players=num_players, roles=roles, single_day=single_day)
    return out


# 遅延参照のため、presets の実体は roles 読み込み後に定義する
def _build_presets() -> dict[str, Preset]:
    from .roles import Role, ONE_NIGHT_ROLES, NORMAL_8_ROLES
    base = {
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
    csv_presets = _load_presets_from_csv()
    base.update(csv_presets)
    return base


PRESETS: dict[str, Preset] = _build_presets()
