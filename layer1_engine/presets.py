"""
人数・役職のプリセット。昼→処刑→夜のサイクルで進行（人数に応じて自然に終了）。
プリセットは presets.csv（プロジェクトルート）で上書き・追加できる。
"""

import csv
import sys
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


def get_preset(preset_id: str) -> Preset:
    """プリセットIDから Preset を返す。存在しなければ KeyError。"""
    return PRESETS[preset_id]


def list_preset_ids() -> list[str]:
    """登録済みプリセットIDのリスト。"""
    return list(PRESETS.keys())


def _presets_csv_path() -> Path:
    """presets.csv のパス（プロジェクトルート）。"""
    return Path(__file__).resolve().parent.parent / "presets.csv"


def _warn_presets(msg: str) -> None:
    """presets.csv の警告を stderr に出力。"""
    print("presets.csv: " + msg, file=sys.stderr)


def _load_presets_from_csv() -> "dict[str, Preset]":
    """presets.csv からプリセットを読み込む。不正行はスキップし、理由を stderr に出力。"""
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
                roles_str = (row.get("roles") or "").strip()
            except (ValueError, TypeError):
                _warn_presets("プリセット '{}': num_players のパースに失敗しました。スキップしました。".format((row.get("id") or "?").strip() or "?"))
                continue
            if not pid or num_players < 1:
                _warn_presets("プリセット '{}': id が空または num_players が 1 未満です。スキップしました。".format(pid or "?"))
                continue
            role_names = [s.strip() for s in roles_str.split(",") if s.strip()]
            if len(role_names) != num_players:
                _warn_presets("プリセット '{}': 役職数({}) が num_players({}) と一致しません。スキップしました。".format(pid, len(role_names), num_players))
                continue
            roles: list[Role] = []
            for rn in role_names:
                r = role_from_string(rn)
                if r is None:
                    _warn_presets("プリセット '{}': 不明な役職名 '{}'。スキップしました。".format(pid, rn))
                    roles.clear()
                    break
                roles.append(r)
            if len(roles) != num_players:
                continue
            out[pid] = Preset(id=pid, name=name, num_players=num_players, roles=roles)
    return out


# 遅延参照のため、presets の実体は roles 読み込み後に定義する
def _build_presets() -> dict[str, Preset]:
    from .roles import NORMAL_8_ROLES
    base = {
        "normal": Preset(
            id="normal",
            name="normal",
            num_players=8,
            roles=NORMAL_8_ROLES,
        ),
    }
    csv_presets = _load_presets_from_csv()
    base.update(csv_presets)
    return base


PRESETS: dict[str, Preset] = _build_presets()
