"""
人狼ゲーム: 基本ルールはnormal。人数・役職はプリセットで指定。
  --preset ID     プリセット（例: onenight=ワンナイト4人, normal=normal）。省略時は onenight。
  --human ID      複数日プリセット（normal）でプレイヤーIDを人間が操作（0〜7）。
  --with-mcp      MCP サーバーをサブプロセスで起動してからゲームを実行。

ログ: 実行内容を logs/ に保存。--log-dir / --no-log。LLM: LLM_BACKEND, OLLAMA_MODEL, OPENAI_API_KEY。MCP: MCP_SERVER_URL。
"""

import argparse
import os
import random
import subprocess
import sys
import time
from datetime import datetime
from urllib.parse import urlparse

import layer2_control.agent as agent_module
import layer2_control.human_player as human_player_module
from layer1_engine import (
    GameContext,
    get_preset,
    list_preset_ids,
    shuffle_roles,
    resolve_vote,
    judge_winner,
    check_game_over_normal,
    player_won,
    player_name,
    Role,
    role_display_name,
    is_village_side,
)
from layer4_visualizer.replay_log import write_replay_json, load_replay_json, replay_to_text

MAX_DISCUSSION_TURNS = 12  # 議論ターン上限

# MCP サーバー既定ポート（mcp_log_client.DEFAULT_MCP_URL と一致させる）
_DEFAULT_MCP_PORT = 8001


def _mcp_port_from_env() -> int:
    """環境変数 MCP_SERVER_URL からポートを取得。未設定・パース失敗時は既定値。"""
    url = os.environ.get("MCP_SERVER_URL", "")
    if not url:
        return _DEFAULT_MCP_PORT
    try:
        parsed = urlparse(url)
        if parsed.port is not None:
            return parsed.port
        return _DEFAULT_MCP_PORT
    except Exception:
        return _DEFAULT_MCP_PORT


def _start_mcp_server_subprocess(port: int):
    """MCP サーバーをサブプロセスで起動し、プロセスを返す。"""
    cmd = [sys.executable, "-m", "layer3_cognition.mcp_server", "http", str(port)]
    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        cwd=os.path.dirname(os.path.abspath(__file__)),
        env=os.environ.copy(),
    )


def _ev(replay_events: list | None, **payload: object) -> None:
    """再生用イベントを1件追加。payload のキーは type 必須。"""
    if replay_events is not None and payload:
        replay_events.append(payload)


def _run_pseudo_vote(
    day: int,
    turn: int,
    alive_list: list[int],
    ctx: GameContext,
    claiming: dict[int, Role],
    persona_seer_result_by_player: dict[int, str],
    human_player_id: int | None,
    player_roles: dict[int, Role],
    replay_events: list | None,
) -> None:
    """毎ターン終了後の疑似投票。投票先と獲得票数をシステムログにのみ出力し、replay に記録する。"""
    if len(alive_list) < 2:
        return
    votes: dict[int, int] = {}
    for i in alive_list:
        cr = claiming.get(i)
        psr = persona_seer_result_by_player.get(i) if cr == Role.SEER else None
        if i == human_player_id:
            vote_target = human_player_module.get_vote(
                i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx,
                claimed_role=cr, persona_seer_result=psr, allowed_vote_targets=alive_list,
                current_day=day, alive_list=alive_list,
            )
        else:
            vote_target = agent_module.get_vote(
                i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx,
                claimed_role=cr, persona_seer_result=psr, allowed_vote_targets=alive_list,
                current_day=day, alive_list=alive_list,
            )
        votes[i] = vote_target
    counts = {tid: sum(1 for v in votes.values() if v == tid) for tid in alive_list}
    ctx.add_pseudo_vote(day, turn, votes, counts)
    print("  [システム] 疑似投票 第{}日 ターン{}:".format(day, turn))
    for i in alive_list:
        print("    {} → {}".format(player_name(i), player_name(votes[i])))
    print("    獲得票: " + ", ".join("{} {}票".format(player_name(tid), counts[tid]) for tid in sorted(alive_list)))
    _ev(replay_events, type="pseudo_vote", day=day, turn=turn, votes={str(k): v for k, v in votes.items()}, counts={str(k): c for k, c in counts.items()})


def _run_day_phase(
    day: int,
    alive_list: list[int],
    ctx: GameContext,
    human_player_id: int | None,
    player_ids: list[int],
    player_roles: dict[int, Role],
    replay_events: list | None,
    claiming: dict[int, Role | None],
    persona_seer_result_by_player: dict[int, str],
    do_pseudo_vote: bool,
) -> tuple[dict[int, int], dict[int, str]]:
    """1日分の議論（入札・発言）と投票を行い、(votes, reasons) を返す。"""
    used_bids_by_player = {i: set() for i in player_ids}
    TURN_SEP = "  " + "-" * 40
    last_speaker = None
    for turn in range(MAX_DISCUSSION_TURNS):
        if turn >= 1:
            print(TURN_SEP)
        bids = {}
        for i in alive_list:
            if i == last_speaker:
                bids[i] = -1
            else:
                allowed = [b for b in range(5) if b not in used_bids_by_player[i]]
                if not allowed:
                    bids[i] = -1
                else:
                    if i == human_player_id:
                        bids[i] = human_player_module.get_bid(
                            i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx,
                            allowed_bids=allowed, current_day=day, alive_list=alive_list,
                        )
                    else:
                        bids[i] = agent_module.get_bid(
                            i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx,
                            allowed_bids=allowed, current_day=day, alive_list=alive_list,
                        )
        max_bid = max((b for b in bids.values() if b >= 0), default=-1)
        if max_bid < 0:
            break
        if max_bid == 0:
            if len(ctx.discussion) == 0:
                candidates = [i for i in alive_list if i != last_speaker]
                if candidates:
                    speaker = random.choice(candidates)
                    last_speaker = speaker
                    if bids.get(speaker, -1) >= 0:
                        used_bids_by_player[speaker].add(bids[speaker])
                    ctx.add_bid_result(day, turn + 1, bids, speaker)
                    bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in alive_list)
                    print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権: {player_name(speaker)}（全員0のため抽選）")
                    claim = (
                        human_player_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day, alive_list=alive_list)
                        if speaker == human_player_id
                        else agent_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day, alive_list=alive_list)
                    )
                    if claim is not None:
                        claiming[speaker] = claim
                        if claim == Role.SEER:
                            persona_seer_result_by_player[speaker] = (
                                human_player_module.get_persona_seer_result_for_claim(player_ids, speaker)
                                if speaker == human_player_id
                                else agent_module.fabricate_persona_seer_result(player_ids, speaker)
                            )
                    cr = claiming.get(speaker)
                    psr = persona_seer_result_by_player.get(speaker) if cr == Role.SEER else None
                    if speaker == human_player_id:
                        thinking, speech = human_player_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day)
                    else:
                        thinking, speech = agent_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day)
                    speech = speech.replace("投票：{}", "").strip() or "（発言なし）"
                    ctx.add_speech(day, turn + 1, speaker, speech)
                    _update_conversation_log(ctx)
                    _ev(replay_events, type="discussion_turn", day=day, turn=turn + 1, speaker=speaker, speech=speech, speaker_role=role_display_name(player_roles[speaker]), claimed_role=role_display_name(cr) if cr is not None else None, thinking=thinking if thinking else None)
                    if human_player_id is not None:
                        print(f"  ターン{turn + 1} {player_name(speaker)}: {speech}")
                    else:
                        print(f"  ターン{turn + 1} {player_name(speaker)}（{role_display_name(player_roles[speaker])}）: {speech}")
                    if do_pseudo_vote:
                        _run_pseudo_vote(day, turn + 1, alive_list, ctx, claiming, persona_seer_result_by_player, human_player_id, player_roles, replay_events)
                    continue
            break
        speakers = [i for i in alive_list if bids[i] == max_bid]
        candidates = [i for i in speakers if i != last_speaker]
        if not candidates:
            ctx.add_bid_result(day, turn + 1, bids, -1)
            bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in alive_list)
            print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権なし")
            continue
        speaker = random.choice(candidates)
        last_speaker = speaker
        used_bids_by_player[speaker].add(bids[speaker])
        ctx.add_bid_result(day, turn + 1, bids, speaker)
        bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in alive_list)
        print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権: {player_name(speaker)}")
        claim = (
            human_player_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day, alive_list=alive_list)
            if speaker == human_player_id
            else agent_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day, alive_list=alive_list)
        )
        if claim is not None:
            claiming[speaker] = claim
            if claim == Role.SEER:
                persona_seer_result_by_player[speaker] = (
                    human_player_module.get_persona_seer_result_for_claim(player_ids, speaker)
                    if speaker == human_player_id
                    else agent_module.fabricate_persona_seer_result(player_ids, speaker)
                )
        cr = claiming.get(speaker)
        psr = persona_seer_result_by_player.get(speaker) if cr == Role.SEER else None
        if speaker == human_player_id:
            thinking, speech = human_player_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day)
        else:
            thinking, speech = agent_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day)
        speech = speech.replace("投票：{}", "").strip() or "（発言なし）"
        ctx.add_speech(day, turn + 1, speaker, speech)
        _update_conversation_log(ctx)
        _ev(replay_events, type="discussion_turn", day=day, turn=turn + 1, speaker=speaker, speech=speech, speaker_role=role_display_name(player_roles[speaker]), claimed_role=role_display_name(cr) if cr is not None else None, thinking=thinking if thinking else None)
        if human_player_id is not None:
            print(f"  ターン{turn + 1} {player_name(speaker)}: {speech}")
        else:
            print(f"  ターン{turn + 1} {player_name(speaker)}（{role_display_name(player_roles[speaker])}）: {speech}")
        if do_pseudo_vote:
            _run_pseudo_vote(day, turn + 1, alive_list, ctx, claiming, persona_seer_result_by_player, human_player_id, player_roles, replay_events)

    # 投票
    votes: dict[int, int] = {}
    reasons: dict[int, str] = {}
    for i in alive_list:
        cr = claiming.get(i)
        psr = persona_seer_result_by_player.get(i) if cr == Role.SEER else None
        if i == human_player_id:
            vote_target = human_player_module.get_vote(i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx, claimed_role=cr, persona_seer_result=psr, allowed_vote_targets=alive_list, current_day=day, alive_list=alive_list)
            reason = human_player_module.get_vote_reason(i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx, vote_target, claimed_role=cr, persona_seer_result=psr)
        else:
            vote_target = agent_module.get_vote(i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx, claimed_role=cr, persona_seer_result=psr, allowed_vote_targets=alive_list, current_day=day, alive_list=alive_list)
            reason = agent_module.get_vote_reason(i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx, vote_target, claimed_role=cr, persona_seer_result=psr)
        votes[i] = vote_target
        reasons[i] = reason
    return votes, reasons


class Tee:
    """標準出力を複数のストリームに同時に書き出す（コンソール＋ログファイル用）。"""
    def __init__(self, *targets):
        self.targets = targets

    def write(self, data: str) -> None:
        for t in self.targets:
            t.write(data)
            if hasattr(t, "flush"):
                t.flush()

    def flush(self) -> None:
        for t in self.targets:
            if hasattr(t, "flush"):
                t.flush()


def run_game(replay_events: list | None = None, human_player_id: int | None = None, preset=None):
    """共通ゲームロジック。プリセットで人数・役職・単日/複数日を指定。"""
    if preset is None:
        preset = get_preset("onenight")
    player_ids = list(range(preset.num_players))
    roles = shuffle_roles(roles=preset.roles)
    player_roles = {i: roles[i] for i in player_ids}

<<<<<<< HEAD
    _ev(replay_events, type="game_start", mode="onenight", player_roles={str(i): role_display_name(player_roles[i]) for i in player_ids})

    print("=== ワンナイト人狼（4人・役職は非公開） ===\n")
    for i in player_ids:
        print(f"  {player_name(i)}: {role_display_name(player_roles[i])}")

    # --- 夜: 占い師が1人占う ---
    seer_result_by_player: dict[int, str] = {}
    for i in player_ids:
        if player_roles[i] == Role.SEER:
            other_ids = [j for j in player_ids if j != i]
            target = agent_module.get_seer_target(i, other_ids)
            target_role = player_roles[target]
            result = "人狼" if target_role == Role.WEREWOLF else "人狼ではない"
            seer_result_by_player[i] = f"{player_name(target)}は{result}"
            _ev(replay_events, type="seer_initial", seer_id=i, target=target, result=result)
            print(f"\n[夜] 占い師({player_name(i)})が{player_name(target)}を占いました → {result}（結果は占い師のみ知る）")

    # コンテキスト（議論は構造化ログで保持。入札値はログに含めない）
    ctx = GameContext(
        player_ids=player_ids,
        player_roles=player_roles,
        seer_result_by_player=seer_result_by_player,
    )

    # --- 昼: 議論（手札制。騙りを行うプレイヤーはその役職のLLMインスタンスで発言・投票）---
    print("\n--- 議論（手札制・ターン入札）---")
    surv = "、".join(f"{player_name(i)}（{role_display_name(player_roles[i])}）" for i in player_ids)
    print(f"  生存者: {surv}")
    last_speaker: int | None = None
    used_bids_by_player: dict[int, set[int]] = {i: set() for i in player_ids}
    claiming: dict[int, Role | None] = {}  # 騙り中ならその役職
    persona_seer_result_by_player: dict[int, str] = {}  # 騙りで占い師のときの偽占い結果
    TURN_SEP = "  " + "-" * 40
    for turn in range(MAX_DISCUSSION_TURNS):
        if turn >= 1:
            print(TURN_SEP)
        bids: dict[int, int] = {}
        for i in player_ids:
            if i == last_speaker:
                bids[i] = -1  # 前回発言したプレイヤーは入札を行わない
            else:
                allowed = [b for b in range(5) if b not in used_bids_by_player[i]]
                if not allowed:
                    bids[i] = -1  # 手札切れ
                else:
                    seer_result = ctx.seer_result_by_player.get(i)
                    bids[i] = agent_module.get_bid(i, ctx.player_roles[i], seer_result, ctx, allowed_bids=allowed)
        max_bid = max(b for b in bids.values() if b >= 0) if any(b >= 0 for b in bids.values()) else -1
        if max_bid < 0:
            print(f"  ターン{turn + 1}: 有効な入札がなく議論終了")
            break
        # 全員0のとき: まだ誰も発言していなければランダムで1人発言させる（議論が始まらないのをルールで回避）
        if max_bid == 0:
            if len(ctx.discussion) == 0:
                candidates = [i for i in player_ids if i != last_speaker]
                if candidates:
                    speaker = random.choice(candidates)
                    last_speaker = speaker
                    if bids.get(speaker, -1) >= 0:
                        used_bids_by_player[speaker].add(bids[speaker])  # 発言権を得たのでその数字は使用済み
                    ctx.add_bid_result(1, turn + 1, bids, speaker)
                    bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in player_ids)
                    print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権: {player_name(speaker)}（全員0のため抽選）")
                    # 騙り判定: 名乗る役職があればその役職のLLMインスタンスで発言
                    claim = agent_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx)
                    if claim is not None:
                        claiming[speaker] = claim
                        if claim == Role.SEER:
                            persona_seer_result_by_player[speaker] = agent_module.fabricate_persona_seer_result(player_ids, speaker)
                    cr = claiming.get(speaker)
                    psr = persona_seer_result_by_player.get(speaker) if cr == Role.SEER else None
                    thinking, speech = agent_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=player_ids)
                    speech = speech.replace("投票：{}", "").strip()
                    if not speech:
                        speech = "（発言なし）"
                    ctx.add_speech(1, turn + 1, speaker, speech)
                    _ev(replay_events, type="discussion_turn", turn=turn + 1, speaker=speaker, speech=speech, speaker_role=role_display_name(player_roles[speaker]), claimed_role=role_display_name(cr) if cr is not None else None, thinking=thinking if thinking else None)
                    print(f"  ターン{turn + 1} {player_name(speaker)}（{role_display_name(player_roles[speaker])}）: {speech}")
                    continue
            print(f"  ターン{turn + 1}: 全員入札0のため議論終了")
            break
        speakers = [i for i in player_ids if bids[i] == max_bid]
        # 2ターン連続発言禁止: 前ターンの発言者はこのターン発言権を得られない
        candidates = [i for i in speakers if i != last_speaker]
        if not candidates:
            # 最高入札が前ターン発言者のみ → このターンは誰も発言しない
            ctx.add_bid_result(1, turn + 1, bids, -1)  # 発言権なし
            bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in player_ids)
            print(f"  ターン{turn + 1} 入札結果: {bid_str} → 2ターン連続発言禁止のため発言権なし")
            continue
        speaker = random.choice(candidates)
        last_speaker = speaker
        used_bids_by_player[speaker].add(bids[speaker])  # 発言権を得たのでその数字は使用済み
        # RULES: 入札結果はターンごとに公表される
        ctx.add_bid_result(1, turn + 1, bids, speaker)
        bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in player_ids)
        print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権: {player_name(speaker)}")
        # 騙り判定: 名乗る役職があればその役職のLLMインスタンスで発言
        claim = agent_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx)
        if claim is not None:
            claiming[speaker] = claim
            if claim == Role.SEER:
                persona_seer_result_by_player[speaker] = agent_module.fabricate_persona_seer_result(player_ids, speaker)
        cr = claiming.get(speaker)
        psr = persona_seer_result_by_player.get(speaker) if cr == Role.SEER else None
        thinking, speech = agent_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=player_ids)
        # LLMが出力しがちなプレースホルダ「投票：{}」を除去
        speech = speech.replace("投票：{}", "").strip()
        if not speech:
            speech = "（発言なし）"
        ctx.add_speech(1, turn + 1, speaker, speech)
        _ev(replay_events, type="discussion_turn", turn=turn + 1, speaker=speaker, speech=speech, speaker_role=role_display_name(player_roles[speaker]), claimed_role=role_display_name(cr) if cr is not None else None, thinking=thinking if thinking else None)
        print(f"  ターン{turn + 1} {player_name(speaker)}（{role_display_name(player_roles[speaker])}）: {speech}")

    # --- 投票（結果公開時に投票理由も添える）---
    print("\n--- 投票 ---")
    votes: dict[int, int] = {}
    reasons: dict[int, str] = {}
    for i in player_ids:
        seer_result = ctx.seer_result_by_player.get(i)
        cr = claiming.get(i)
        psr = persona_seer_result_by_player.get(i) if cr == Role.SEER else None
        vote_target = agent_module.get_vote(i, ctx.player_roles[i], seer_result, ctx, claimed_role=cr, persona_seer_result=psr)
        votes[i] = vote_target
        reason = agent_module.get_vote_reason(i, ctx.player_roles[i], seer_result, ctx, vote_target, claimed_role=cr, persona_seer_result=psr)
        reasons[i] = reason
    for i in player_ids:
        print(f"  {player_name(i)} → {player_name(votes[i])}に投票（理由: {reasons[i]}）")

    executed_id = resolve_vote(votes, tie_random=False)
    _ev(replay_events, type="vote", votes={str(k): v for k, v in votes.items()}, reasons={str(k): v for k, v in reasons.items()}, executed=executed_id)
    if executed_id is None:
        print("\n最多得票が同点のため、処刑者は決まらず村人陣営の敗北です。")
    else:
        print(f"\n処刑: {player_name(executed_id)}（{role_display_name(player_roles[executed_id])}）")

    winner_side = judge_winner(executed_id, player_roles)
    print(f"\n=== 結果: {winner_side}陣営の勝利 ===")

    results = [{"player_id": i, "role": role_display_name(player_roles[i]), "result": "勝ち" if player_won(i, player_roles, winner_side) else "負け"} for i in player_ids]
    _ev(replay_events, type="game_end", winner=winner_side, results=results)
    print("\n--- ゲーム終了（役職・勝敗の公開）---")
    for i in player_ids:
        won = player_won(i, player_roles, winner_side)
        result = "勝ち" if won else "負け"
        print(f"  {player_name(i)}: {role_display_name(player_roles[i])} … {result}")


def run_normal(replay_events: list | None = None, human_player_id: int | None = None):
    """通常人狼 8人。Normal/RULES_ja.md。昼→処刑→夜(襲撃)を終了条件まで繰り返す。replay_events に渡すと再生用イベントを記録。human_player_id 指定時はその番号を人間が操作。"""
    player_ids = list(range(8))
    roles = shuffle_roles(mode="normal")
    player_roles = {i: roles[i] for i in player_ids}

    _ev(replay_events, type="game_start", mode="normal", player_roles={str(i): role_display_name(player_roles[i]) for i in player_ids})

    print("=== 通常人狼（8人・役職は非公開） ===\n")
=======
    _ev(replay_events, type="game_start", preset=preset.id, mode=preset.id, player_roles={str(i): role_display_name(player_roles[i]) for i in player_ids})
    _clear_conversation_log()

    print("=== {}（{}人・役職は非公開） ===\n".format(preset.name, preset.num_players))
>>>>>>> 4dcd4d0 (onenightモードを削除)
    if human_player_id is not None:
        print(f"  あなたは{player_name(human_player_id)}です。役職は「{role_display_name(player_roles[human_player_id])}」です。")
        print("  他{}名の役職は非公開です。\n".format(preset.num_players - 1))
    else:
        for i in player_ids:
            print(f"  {player_name(i)}: {role_display_name(player_roles[i])}")

    seer_result_by_player: dict[int, str] = {}
    if preset.single_day:
        for i in player_ids:
            if player_roles[i] == Role.SEER:
                other_ids = [j for j in player_ids if j != i]
                target = agent_module.get_seer_target(i, other_ids)
                target_role = player_roles[target]
                result = "人狼" if target_role == Role.WEREWOLF else "人狼ではない"
                seer_result_by_player[i] = f"{player_name(target)}は{result}"
                _ev(replay_events, type="seer_initial", seer_id=i, target=target, result=result)
                print(f"\n[夜] 占い師({player_name(i)})が{player_name(target)}を占いました → {result}（結果は占い師のみ知る）")
                break
    else:
        for i in player_ids:
            if player_roles[i] == Role.SEER:
                white_others = [j for j in player_ids if j != i and is_village_side(player_roles[j])]
                if white_others:
                    told = random.choice(white_others)
                    seer_result_by_player[i] = f"{player_name(told)}は白（村人側）です。"
                    _ev(replay_events, type="seer_initial_normal", seer_id=i, message=f"{player_name(told)}は白")
                    if human_player_id is None or i == human_player_id:
                        print(f"  [ゲーム開始] 占い師({player_name(i)})に「{player_name(told)}は白」を告げました。\n")
                break

    rules_text: str | None = None
    if not preset.single_day:
        _rules_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Normal", "RULES.md")
        if os.path.isfile(_rules_path):
            with open(_rules_path, encoding="utf-8") as f:
                rules_text = f.read()
    ctx = GameContext(
        player_ids=player_ids,
        player_roles=player_roles,
        seer_result_by_player=seer_result_by_player,
        rules_text=rules_text,
    )
    claiming: dict[int, Role | None] = {}
    persona_seer_result_by_player: dict[int, str] = {}

    if preset.single_day:
        print("\n--- 議論（手札制・ターン入札）---")
        surv = "、".join(f"{player_name(i)}（{role_display_name(player_roles[i])}）" for i in player_ids)
        print(f"  生存者: {surv}")
        votes, reasons = _run_day_phase(1, player_ids, ctx, human_player_id, player_ids, player_roles, replay_events, claiming, persona_seer_result_by_player, do_pseudo_vote=False)
        print("\n--- 投票 ---")
        for i in player_ids:
            print(f"  {player_name(i)} → {player_name(votes[i])}に投票（理由: {reasons[i]}）")
        executed_id = resolve_vote(votes, tie_random=False)
        _ev(replay_events, type="vote", votes={str(k): v for k, v in votes.items()}, reasons={str(k): v for k, v in reasons.items()}, executed=executed_id)
        if executed_id is None:
            print("\n最多得票が同点のため、処刑者は決まらず村人陣営の敗北です。")
        else:
            print(f"\n処刑: {player_name(executed_id)}（{role_display_name(player_roles[executed_id])}）")
        winner_side = judge_winner(executed_id, player_roles)
        print(f"\n=== 結果: {winner_side}陣営の勝利 ===")
        results = [{"player_id": i, "role": role_display_name(player_roles[i]), "result": "勝ち" if player_won(i, player_roles, winner_side) else "負け"} for i in player_ids]
        _ev(replay_events, type="game_end", winner=winner_side, results=results)
        print("\n--- ゲーム終了（役職・勝敗の公開）---")
        for i in player_ids:
            won = player_won(i, player_roles, winner_side)
            print(f"  {player_name(i)}: {role_display_name(player_roles[i])} … {'勝ち' if won else '負け'}")
        return

    # 複数日
    alive = set(player_ids)
    winner_side: str | None = None
    day_phase = 1
    while True:
        if len(alive) < 2:
            winner_side = check_game_over_normal(alive, player_roles)
            if winner_side is not None:
                break
        alive_list = sorted(alive)
        _ev(replay_events, type="day_start", day=day_phase, alive=alive_list)
        print(f"\n========== 第{day_phase}日 昼 ==========")
        surv = ("、".join(player_name(i) for i in alive_list) if human_player_id is not None
                else "、".join(f"{player_name(i)}（{role_display_name(player_roles[i])}）" for i in alive_list))
        print(f"  生存者: {surv}")
        print("--- 議論（手札制・ターン入札）---")
<<<<<<< HEAD
        last_speaker = None
        used_bids_by_player = {i: set() for i in player_ids}
        TURN_SEP = "  " + "-" * 40
        for turn in range(MAX_DISCUSSION_TURNS):
            if turn >= 1:
                print(TURN_SEP)
            bids = {}
            for i in alive_list:
                if i == last_speaker:
                    bids[i] = -1
                else:
                    allowed = [b for b in range(5) if b not in used_bids_by_player[i]]
                    if not allowed:
                        bids[i] = -1
                    else:
                        if i == human_player_id:
                            bids[i] = human_player_module.get_bid(i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx, allowed_bids=allowed, current_day=day_phase, alive_list=alive_list)
                        else:
                            bids[i] = agent_module.get_bid(i, ctx.player_roles[i], ctx.seer_result_by_player.get(i), ctx, allowed_bids=allowed, current_day=day_phase, alive_list=alive_list)
            max_bid = max((b for b in bids.values() if b >= 0), default=-1)
            if max_bid < 0:
                break
            if max_bid == 0:
                if len(ctx.discussion) == 0:
                    candidates = [i for i in alive_list if i != last_speaker]
                    if candidates:
                        speaker = random.choice(candidates)
                        last_speaker = speaker
                        if bids.get(speaker, -1) >= 0:
                            used_bids_by_player[speaker].add(bids[speaker])
                        ctx.add_bid_result(day_phase, turn + 1, bids, speaker)
                        bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in alive_list)
                        print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権: {player_name(speaker)}（全員0のため抽選）")
                        claim = (human_player_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day_phase, alive_list=alive_list)
                                 if speaker == human_player_id else agent_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day_phase, alive_list=alive_list))
                        if claim is not None:
                            claiming[speaker] = claim
                            if claim == Role.SEER:
                                persona_seer_result_by_player[speaker] = (human_player_module.get_persona_seer_result_for_claim(player_ids, speaker)
                                                                          if speaker == human_player_id else agent_module.fabricate_persona_seer_result(player_ids, speaker))
                        cr = claiming.get(speaker)
                        psr = persona_seer_result_by_player.get(speaker) if cr == Role.SEER else None
                        if speaker == human_player_id:
                            thinking, speech = human_player_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day_phase)
                        else:
                            thinking, speech = agent_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day_phase)
                        speech = speech.replace("投票：{}", "").strip() or "（発言なし）"
                        ctx.add_speech(day_phase, turn + 1, speaker, speech)
                        _ev(replay_events, type="discussion_turn", day=day_phase, turn=turn + 1, speaker=speaker, speech=speech, speaker_role=role_display_name(player_roles[speaker]), claimed_role=role_display_name(cr) if cr is not None else None, thinking=thinking if thinking else None)
                        if human_player_id is not None:
                            print(f"  ターン{turn + 1} {player_name(speaker)}: {speech}")
                        else:
                            print(f"  ターン{turn + 1} {player_name(speaker)}（{role_display_name(player_roles[speaker])}）: {speech}")
                        _run_pseudo_vote(day_phase, turn + 1, alive_list, ctx, claiming, persona_seer_result_by_player, human_player_id, player_roles, replay_events)
                    continue
                break
            speakers = [i for i in alive_list if bids[i] == max_bid]
            candidates = [i for i in speakers if i != last_speaker]
            if not candidates:
                ctx.add_bid_result(day_phase, turn + 1, bids, -1)
                bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in alive_list)
                print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権なし")
                continue
            speaker = random.choice(candidates)
            last_speaker = speaker
            used_bids_by_player[speaker].add(bids[speaker])
            ctx.add_bid_result(day_phase, turn + 1, bids, speaker)
            bid_str = ", ".join(f"{player_name(i)}: {'入札なし' if bids[i] < 0 else bids[i]}" for i in alive_list)
            print(f"  ターン{turn + 1} 入札結果: {bid_str} → 発言権: {player_name(speaker)}")
            claim = (human_player_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day_phase, alive_list=alive_list)
                     if speaker == human_player_id else agent_module.get_claim_decision(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, current_day=day_phase, alive_list=alive_list))
            if claim is not None:
                claiming[speaker] = claim
                if claim == Role.SEER:
                    persona_seer_result_by_player[speaker] = (human_player_module.get_persona_seer_result_for_claim(player_ids, speaker)
                                                              if speaker == human_player_id else agent_module.fabricate_persona_seer_result(player_ids, speaker))
            cr = claiming.get(speaker)
            psr = persona_seer_result_by_player.get(speaker) if cr == Role.SEER else None
            if speaker == human_player_id:
                thinking, speech = human_player_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day_phase)
            else:
                thinking, speech = agent_module.get_speech(speaker, ctx.player_roles[speaker], ctx.seer_result_by_player.get(speaker), ctx, claimed_role=cr, persona_seer_result=psr, alive_ids=alive_list, current_day=day_phase)
            speech = speech.replace("投票：{}", "").strip() or "（発言なし）"
            ctx.add_speech(day_phase, turn + 1, speaker, speech)
            _ev(replay_events, type="discussion_turn", day=day_phase, turn=turn + 1, speaker=speaker, speech=speech, speaker_role=role_display_name(player_roles[speaker]), claimed_role=role_display_name(cr) if cr is not None else None, thinking=thinking if thinking else None)
            if human_player_id is not None:
                print(f"  ターン{turn + 1} {player_name(speaker)}: {speech}")
            else:
                print(f"  ターン{turn + 1} {player_name(speaker)}（{role_display_name(player_roles[speaker])}）: {speech}")
            _run_pseudo_vote(day_phase, turn + 1, alive_list, ctx, claiming, persona_seer_result_by_player, human_player_id, player_roles, replay_events)

        # --- 投票（生存者のみ・対象も生存者のみ）---
=======
        votes, reasons = _run_day_phase(day_phase, alive_list, ctx, human_player_id, player_ids, player_roles, replay_events, claiming, persona_seer_result_by_player, do_pseudo_vote=True)
>>>>>>> 4dcd4d0 (onenightモードを削除)
        if len(alive_list) < 2:
            winner_side = check_game_over_normal(alive, player_roles)
            break
        print("\n--- 投票 ---")
        for i in alive_list:
            print(f"  {player_name(i)} → {player_name(votes[i])}に投票（理由: {reasons[i]}）")
        executed_id = resolve_vote(votes, tie_random=True)
        _ev(replay_events, type="vote", day=day_phase, votes={str(k): v for k, v in votes.items()}, reasons={str(k): reasons[k] for k in votes}, executed=executed_id)
        if executed_id is None:
            break
        if human_player_id is not None:
            print(f"\n処刑: {player_name(executed_id)}")
        else:
            print(f"\n処刑: {player_name(executed_id)}（{role_display_name(player_roles[executed_id])}）")
        alive.discard(executed_id)
        ctx.add_executed(day_phase, executed_id)
        exec_black = player_roles[executed_id] == Role.WEREWOLF
        exec_result = "黒" if exec_black else "白"
        for i in alive:
            if player_roles[i] == Role.MEDIUM:
                prev = ctx.medium_result_by_player.get(i, "")
                ctx.medium_result_by_player[i] = prev + f"\n処刑者{player_name(executed_id)}は{exec_result}です"
                _ev(replay_events, type="medium", day=day_phase, executed=executed_id, result=exec_result, recipient=i)
                if human_player_id is None or i == human_player_id:
                    print(f"  [霊媒] {player_name(i)}に「処刑者{player_name(executed_id)}は{exec_result}」を伝えました。")
        winner_side = check_game_over_normal(alive, player_roles)
        if winner_side is not None:
            break

        print(f"\n========== 第{day_phase}日 夜 ==========")
        alive_after_day = sorted(alive)
        hunter_guard_target: int | None = None
        for i in alive_after_day:
            if player_roles[i] == Role.SEER:
                others = [j for j in alive_after_day if j != i]
                if not others:
                    continue
                target = (human_player_module.get_seer_target(i, others, ctx)
                          if i == human_player_id else agent_module.get_seer_target(i, others, ctx))
                result = "黒" if player_roles[target] == Role.WEREWOLF else "白"
                prev = ctx.seer_result_by_player.get(i, "")
                ctx.seer_result_by_player[i] = prev + f"\n昨夜の占い: {player_name(target)}は{result}"
                _ev(replay_events, type="night_seer", day=day_phase, seer_id=i, target=target, result=result)
                if human_player_id is None or i == human_player_id:
                    print(f"  [占い] {player_name(i)}が{player_name(target)}を占う → {result}")
                break
        for i in alive_after_day:
            if player_roles[i] == Role.HUNTER:
                others = [j for j in alive_after_day if j != i]
                if others:
                    hunter_guard_target = (human_player_module.get_hunter_guard_target(i, alive_after_day, ctx)
                                           if i == human_player_id else agent_module.get_hunter_guard_target(i, alive_after_day, ctx))
                    _ev(replay_events, type="night_hunter", day=day_phase, hunter_id=i, target=hunter_guard_target)
                    prev = ctx.hunter_guard_by_player.get(i, "")
                    ctx.hunter_guard_by_player[i] = (prev + f"\n第{day_phase}日: {player_name(hunter_guard_target)}を守護").lstrip("\n")
                    if human_player_id is None or i == human_player_id:
                        print(f"  [狩人] {player_name(i)}が{player_name(hunter_guard_target)}を守護しました。")
                break
        werewolves = [i for i in alive_after_day if player_roles[i] == Role.WEREWOLF]
        night_kill_id = None
        if werewolves:
            killer = werewolves[0]
            night_kill_id = (human_player_module.get_werewolf_kill_target(killer, alive_after_day, ctx)
                             if killer == human_player_id else agent_module.get_werewolf_kill_target(killer, alive_after_day, ctx))
            if night_kill_id is not None:
                guarded = night_kill_id == hunter_guard_target
                _ev(replay_events, type="night_werewolf", day=day_phase, target=night_kill_id, guarded=guarded)
                ctx.add_night_kill(day_phase, night_kill_id, guarded)
                if guarded:
                    print(f"  [夜] 人狼の襲撃は狩人の守護により防がれました。")
                else:
                    print(f"  [夜] 人狼の襲撃: {player_name(night_kill_id)}が襲撃されました。")
                    alive.discard(night_kill_id)

        alive_after_night = sorted(alive)
        for i in alive_after_night:
            if i == human_player_id:
                continue
            analysis = agent_module.get_self_analysis(
                i, ctx.player_roles[i], ctx.seer_result_by_player.get(i, ""), ctx, day_phase, alive_after_night
            )
            ctx.set_self_analysis(i, day_phase, analysis)
            print(f"  [システム] 第{day_phase}日夜 個人要約 {player_name(i)}: {analysis[:200]}{'…' if len(analysis) > 200 else ''}")
            _ev(replay_events, type="self_analysis", day=day_phase, player_id=i, text=analysis)

        winner_side = check_game_over_normal(alive, player_roles)
        if winner_side is not None:
            break
        day_phase += 1

    if winner_side is None:
        winner_side = "村人"
    results = [{"player_id": i, "role": role_display_name(player_roles[i]), "result": "勝ち" if player_won(i, player_roles, winner_side, alive=alive) else "負け"} for i in player_ids]
    _ev(replay_events, type="game_end", winner=winner_side, results=results)
    print(f"\n=== 結果: {winner_side}陣営の勝利 ===")
    print("\n--- ゲーム終了（役職・勝敗の公開）---")
    for i in player_ids:
        won = player_won(i, player_roles, winner_side, alive=alive)
        print(f"  {player_name(i)}: {role_display_name(player_roles[i])} … {'勝ち' if won else '負け'}")


def run_onenight(replay_events: list | None = None, preset=None):
    """1日のみのゲーム。run_game の単日分岐。"""
    if preset is None:
        preset = get_preset("onenight")
    run_game(replay_events=replay_events, human_player_id=None, preset=preset)


def run_normal(replay_events: list | None = None, human_player_id: int | None = None, preset=None):
    """複数日のゲーム。run_game の複数日分岐。preset で人数・役職を指定。"""
    if preset is None:
        preset = get_preset("normal")
    run_game(replay_events=replay_events, human_player_id=human_player_id, preset=preset)


def main():
    parser = argparse.ArgumentParser(description="人狼ゲーム（基本ルール: normal。プリセットで人数・役職を指定）")
    parser.add_argument("--preset", choices=list_preset_ids(), default="onenight", metavar="ID", help="プリセット: onenight=ワンナイト4人, normal=normal。既定: onenight")
    parser.add_argument("--human", type=int, default=None, metavar="ID", help="複数日プリセット（normal）でプレイヤーIDを人間が操作（例: --human 0）")
    parser.add_argument("--log-dir", default=None, help="ログ保存先ディレクトリ（省略時はプロジェクト直下の logs/）")
    parser.add_argument("--no-log", action="store_true", help="ログをファイルに保存しない")
<<<<<<< HEAD
    args = parser.parse_args()
    if args.human is not None and (args.human < 0 or args.human > 7):
        parser.error("--human は 0〜7 のプレイヤーIDを指定してください")
    if args.human is not None and args.mode != "normal":
        parser.error("--human は --mode normal と併用してください")
=======
    parser.add_argument("--ollama-model", default=None, metavar="MODEL", help="Ollama 使用時のモデル（例: qwen2.5:7b, qwen3.5:4b）。省略時は環境変数 OLLAMA_MODEL または qwen2.5:7b")
    parser.add_argument("--with-mcp", action="store_true", help="MCP サーバーをサブプロセスで起動してからゲームを実行する（別ターミナルで起動不要）")
    args = parser.parse_args()
    if args.ollama_model:
        os.environ["OLLAMA_MODEL"] = args.ollama_model
        import importlib
        importlib.reload(agent_module)
    preset = get_preset(args.preset)
    if args.human is not None:
        if args.human < 0 or args.human >= preset.num_players:
            parser.error("--human は 0〜{} のプレイヤーIDを指定してください".format(preset.num_players - 1))
        if preset.single_day:
            parser.error("--human は複数日プリセット（normalなど）で利用してください")
>>>>>>> 4dcd4d0 (onenightモードを削除)

    log_path: str | None = None
    json_path: str | None = None
    replay_events: list | None = [] if not args.no_log else None
    mcp_proc = None
    if not args.no_log:
        log_dir = args.log_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
        os.makedirs(log_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = os.path.join(log_dir, f"{timestamp}.txt")
        json_path = os.path.join(log_dir, f"{timestamp}.json")
        log_file = open(log_path, "w", encoding="utf-8")
        sys.stdout = Tee(sys.__stdout__, log_file)

    try:
        if args.with_mcp:
            port = _mcp_port_from_env()
            if not os.environ.get("MCP_SERVER_URL"):
                os.environ["MCP_SERVER_URL"] = "http://127.0.0.1:{}/mcp".format(port)
            mcp_proc = _start_mcp_server_subprocess(port)
            for _ in range(10):
                time.sleep(0.5)
                if mcp_log_client.check_mcp_connection():
                    break
            else:
                print("警告: MCPサーバーへの接続を確認できませんでした。ゲームはゲーム内コンテキストで続行します。")
            print("MCPサーバーを起動しました (port={})".format(port))

        print("今回使用するAPI: {}".format(agent_module.LLM_BACKEND_NAME))
        print("今回使用するモデル: {}".format(agent_module.MODEL))
        print("プリセット: {} ({}人)".format(preset.name, preset.num_players))
        if args.human is not None:
            print("人間プレイヤー: {}".format(player_name(args.human)))
        print()

        if preset.single_day:
            run_onenight(replay_events=replay_events, preset=preset)
        else:
            run_normal(replay_events=replay_events, human_player_id=args.human, preset=preset)
    finally:
        if mcp_proc is not None:
            mcp_proc.terminate()
            try:
                mcp_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                mcp_proc.kill()
        if log_path is not None:
            sys.stdout = sys.__stdout__
            log_file.close()
            print("ログを保存しました: {}".format(log_path))
        if json_path is not None and replay_events:
            roles_from_ev = replay_events[0].get("player_roles", {}) if replay_events and replay_events[0].get("type") == "game_start" else {}
            player_roles_for_json = {int(k): v for k, v in roles_from_ev.items()}
            write_replay_json(json_path, args.preset, player_roles_for_json, replay_events)
            print("構造化ログを保存しました: {}".format(json_path))


if __name__ == "__main__":
    main()
