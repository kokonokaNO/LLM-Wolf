"""
ゲームコンテキストの構造化。
議論ログ・入札結果を保持し、プロンプト用の文字列を生成する。
RULES: 入札結果はターンごとに公表される。
"""

import random
from dataclasses import dataclass, field
from typing import Optional

from .player_names import player_name
from .roles import Role


@dataclass
class SpeechEntry:
    """1発言分の記録。day は通常モードの日付（ワンナイトは1で統一）。"""
    day: int
    turn: int
    speaker_id: int
    content: str


@dataclass
class GameContext:
    """
    ゲーム中のコンテキスト。
    役職・占い結果・入札結果・議論ログを保持し、エージェント用のプロンプト文字列を生成する。
    """
    player_ids: list[int]
    player_roles: dict[int, Role]
    seer_result_by_player: dict[int, str]  # 占い師のプレイヤーID -> 結果文（複数行可）
    medium_result_by_player: dict[int, str] = field(default_factory=dict)  # 霊媒師のプレイヤーID -> 知った結果（複数行可）
    hunter_guard_by_player: dict[int, str] = field(default_factory=dict)  # 狩人のプレイヤーID -> 守護履歴（複数行可）
    discussion: list[SpeechEntry] = field(default_factory=list)
    # ターンごとの入札結果 (day, turn, bids, speaker_id)。日→ターン順でソートするため day を含む。
    bid_results: list[tuple[int, int, dict[int, int], int]] = field(default_factory=list)
    # 参照用ルール文（例: Normal/RULES.md の内容）。指定時はエージェントのシステムプロンプトに含める。
    rules_text: str | None = None
    # 通常モード用: 日ごとの処刑者・襲撃者と、毎晩の自己分析。
    executed_by_day: list[tuple[int, int]] = field(default_factory=list)  # (day, player_id)
    night_kill_by_day: list[tuple[int, int, bool]] = field(default_factory=list)  # (day, player_id, guarded)
    self_analysis_by_player: dict[int, dict[int, str]] = field(default_factory=dict)  # agent_id -> day -> text
    # 疑似投票の履歴。コンテキストには自身の結果のみ渡す。(day, turn, votes, counts) のリスト。
    _pseudo_vote_history: list[tuple[int, int, dict[int, int], dict[int, int]]] = field(default_factory=list)

    def add_bid_result(self, day: int, turn: int, bids: dict[int, int], speaker_id: int) -> None:
        """入札結果を1ターン分追加（公表用）。day は通常モードの日（ワンナイトは1）。"""
        self.bid_results.append((day, turn, dict(bids), speaker_id))

    def add_speech(self, day: int, turn: int, speaker_id: int, content: str) -> None:
        """発言を1件追加。day は通常モードの日（ワンナイトは1）。"""
        self.discussion.append(SpeechEntry(day=day, turn=turn, speaker_id=speaker_id, content=content))

    def format_discussion(self, max_entries: Optional[int] = None) -> str:
        """
        議論ログをプロンプト用の文字列にフォーマット（発言のみ。入札結果は含めない）。
        第X日・ターンY の順でソートし、発言だけを出力。
        max_entries は発言数で制限。
        """
        if not self.discussion:
            return "（まだ発言なし）"
        sorted_entries = sorted(self.discussion, key=lambda e: (e.day, e.turn))
        if max_entries is not None and len(sorted_entries) > max_entries:
            sorted_entries = sorted_entries[-max_entries:]
        lines = [f"第{e.day}日 ターン{e.turn} {player_name(e.speaker_id)}: {e.content}" for e in sorted_entries]
        return "\n".join(lines)

    def get_my_speeches(self, agent_id: int, day: int | None = None) -> list[str]:
        """指定エージェントが過去に発言した内容のリスト。day 指定時はその日の発言のみ。"""
        if day is not None:
            return [e.content for e in self.discussion if e.speaker_id == agent_id and e.day == day]
        return [e.content for e in self.discussion if e.speaker_id == agent_id]

    def add_executed(self, day: int, player_id: int) -> None:
        """その日の処刑者を記録（通常モード用）。"""
        self.executed_by_day.append((day, player_id))

    def add_night_kill(self, day: int, player_id: int, guarded: bool) -> None:
        """その夜の襲撃対象を記録。guarded は護衛で防げたか（通常モード用）。"""
        self.night_kill_by_day.append((day, player_id, guarded))

    def set_self_analysis(self, agent_id: int, day: int, text: str) -> None:
        """その夜の自己分析結果を保存（翌日参照用）。"""
        if agent_id not in self.self_analysis_by_player:
            self.self_analysis_by_player[agent_id] = {}
        self.self_analysis_by_player[agent_id][day] = text

    def get_self_analysis(self, agent_id: int, day: int) -> str:
        """前夜の自己分析結果。なければ空文字。"""
        by_day = self.self_analysis_by_player.get(agent_id, {})
        return by_day.get(day, "").strip()

    def add_pseudo_vote(self, day: int, turn: int, votes: dict[int, int], counts: dict[int, int]) -> None:
        """疑似投票結果を記録。コンテキストには自身の結果のみ渡すため、他プレイヤー分は参照しない。"""
        self._pseudo_vote_history.append((day, turn, dict(votes), dict(counts)))

    def get_my_pseudo_vote_summary(self, agent_id: int) -> str:
        """直近の疑似投票における自分の投票先のみの要約。得票数はシステムのみの情報のため含めない。"""
        if not self._pseudo_vote_history:
            return ""
        _day, _turn, votes, _counts = self._pseudo_vote_history[-1]
        target = votes.get(agent_id)
        if target is None:
            return ""
        return f"あなたは{player_name(target)}に投票した。"

    def format_facts_for_day(self, day: int, alive_list: list[int]) -> str:
        """その日朝時点の明らかな事実（生存者・これまでの処刑者・襲撃犠牲者）。"""
        lines: list[str] = []
        lines.append("【現在の生存者】" + "、".join(player_name(i) for i in random.sample(alive_list, len(alive_list))))
        if self.executed_by_day:
            parts = [f"第{d}日: {player_name(pid)}が処刑" for d, pid in self.executed_by_day if d < day]
            if parts:
                lines.append("【処刑された人】" + "。".join(parts))
        if self.night_kill_by_day:
            parts = []
            for d, pid, guarded in self.night_kill_by_day:
                if d < day:
                    if guarded:
                        parts.append(f"第{d}日: 襲撃は護衛で防がれた")
                    else:
                        parts.append(f"第{d}日: {player_name(pid)}が襲撃された")
            if parts:
                lines.append("【夜の襲撃】" + "。".join(parts))
        return "\n".join(lines) if lines else ""

    def format_discussion_for_day(self, day: int) -> str:
        """指定した日の会話のみ（発言のみ。入札結果は含めない）。"""
        entries = [e for e in self.discussion if e.day == day]
        if not entries:
            return "（その日の議論はまだありません）"
        sorted_entries = sorted(entries, key=lambda e: (e.day, e.turn))
        return "\n".join(f"第{e.day}日 ターン{e.turn} {player_name(e.speaker_id)}: {e.content}" for e in sorted_entries)
