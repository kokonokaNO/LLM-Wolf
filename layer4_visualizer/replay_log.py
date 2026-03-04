"""
再生用の構造化ログ。イベント列をJSONで保存し、後から再生できる形式にする。
"""

import json
from typing import Any

from layer1_engine import PLAYER_NAMES

REPLAY_VERSION = 1


def write_replay_json(path: str, preset: str, player_roles: dict[int, str], events: list[dict[str, Any]]) -> None:
    """構造化ログをJSONで保存。preset はプリセットID（例: onenight, normal）。player_roles は player_id -> 役職名。"""
    roles_serializable = {str(k): v for k, v in player_roles.items()}
    data = {
        "version": REPLAY_VERSION,
        "preset": preset,
        "player_roles": roles_serializable,
        "player_names": PLAYER_NAMES,
        "events": events,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_replay_json(path: str) -> dict[str, Any]:
    """保存した構造化ログを読み込む。"""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _name_for_id(data: dict[str, Any], player_id: int) -> str:
    """ログの player_names から名前を返す。なければプレイヤー{id}。"""
    names = data.get("player_names", [])
    if isinstance(player_id, str):
        player_id = int(player_id)
    if 0 <= player_id < len(names):
        return names[player_id]
    return f"プレイヤー{player_id}"


_PRESET_LABELS = {"onenight": "ワンナイト（4人）", "normal": "normal"}


def replay_to_text(data: dict[str, Any]) -> str:
    """構造化ログをテキストに再生する。"""
    lines: list[str] = []
    preset = data.get("preset") or data.get("mode", "?")
    label = _PRESET_LABELS.get(preset, preset)
    roles = data.get("player_roles", {})
    events = data.get("events", [])

    def nm(pid: int) -> str:
        return _name_for_id(data, pid)

    lines.append("=== 再生（{}） ===\n".format(label))
    if roles:
        lines.append("役職: " + "、".join(f"{nm(int(k))}({v})" for k, v in sorted(roles.items(), key=lambda x: int(x[0]))))
        lines.append("")

    for ev in events:
        t = ev.get("type", "")
        if t == "game_start":
            continue
        if t == "seer_initial":
            lines.append("[ゲーム開始] 占い師({})が{}を占う → {}".format(
                nm(ev.get("seer_id")), nm(ev.get("target")), ev.get("result")))
        elif t == "seer_initial_normal":
            lines.append("[ゲーム開始] 占い師({})に「{}」を告げました。".format(nm(ev.get("seer_id")), ev.get("message", "")))
        elif t == "day_start":
            alive = ev.get("alive", [])
            surv = "、".join(f"{nm(i)}({roles.get(str(i), '?')})" for i in alive)
            lines.append("\n========== 第{}日 昼 ==========".format(ev.get("day", "?")))
            lines.append("  生存者: {}".format(surv))
        elif t == "discussion_turn":
            turn = ev.get("turn", 0)
            speaker = ev.get("speaker", -1)
            speech = ev.get("speech", "")
            role = ev.get("speaker_role", "?")
            thinking = ev.get("thinking") or ""
            if thinking.strip():
                lines.append("  ターン{} {}（{}）[思考]: {}".format(turn, nm(speaker), role, thinking.strip()))
            lines.append("  ターン{} {}（{}）: {}".format(turn, nm(speaker), role, speech))
        elif t == "vote":
            votes = ev.get("votes", {})
            reasons = ev.get("reasons", {})
            for pid, target in sorted(votes.items(), key=lambda x: int(x[0])):
                r = reasons.get(pid, "")
                lines.append("  {} → {}に投票（理由: {}）".format(nm(int(pid)), nm(target), r))
            ex = ev.get("executed")
            if ex is not None:
                lines.append("\n処刑: {}（{}）".format(nm(ex), roles.get(str(ex), "?")))
        elif t == "pseudo_vote":
            day = ev.get("day", "?")
            turn = ev.get("turn", "?")
            votes = ev.get("votes", {})
            counts = ev.get("counts", {})
            lines.append("  [システム] 疑似投票 第{}日 ターン{}:".format(day, turn))
            for pid, target in sorted(votes.items(), key=lambda x: int(x[0])):
                lines.append("    {} → {}".format(nm(int(pid)), nm(target)))
            count_str = "、".join("{} {}票".format(nm(int(pid)), counts.get(pid, 0)) for pid in sorted(counts.keys(), key=int))
            lines.append("    獲得票: {}".format(count_str))
        elif t == "medium":
            lines.append("  [霊媒] {}に「処刑者{}は{}」を伝えました。".format(
                nm(ev.get("recipient")), nm(ev.get("executed")), ev.get("result")))
        elif t == "night_seer":
            lines.append("  [占い] {}が{}を占う → {}".format(
                nm(ev.get("seer_id")), nm(ev.get("target")), ev.get("result")))
        elif t == "night_hunter":
            lines.append("  [狩人] {}が{}を守護しました。".format(nm(ev.get("hunter_id")), nm(ev.get("target"))))
        elif t == "night_werewolf":
            if ev.get("guarded"):
                lines.append("  [夜] 人狼の襲撃は狩人の守護により防がれました。")
            else:
                lines.append("  [夜] 人狼の襲撃: {}が襲撃されました。".format(nm(ev.get("target"))))
        elif t == "game_end":
            lines.append("\n=== 結果: {}陣営の勝利 ===".format(ev.get("winner", "?")))
            for pr in ev.get("results", []):
                lines.append("  {}: {} … {}".format(nm(pr.get("player_id")), pr.get("role", "?"), pr.get("result", "?")))

    return "\n".join(lines)
