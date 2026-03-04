"""
ワンナイト人狼のLLMエージェント。
役職に応じたプロンプトで発言・投票を行う。コンテキストは構造化オブジェクトで受け取る。
"""

import os
import random
import re
from typing import TYPE_CHECKING

from layer1_engine import player_name
from layer1_engine import Role, role_display_name, faction_name, role_from_string

from . import mcp_log_client

if TYPE_CHECKING:
    from layer1_engine import GameContext

# LLM_BACKEND=openai で OpenAI を使用。未設定時は Ollama。実行時に使用モデルを表示するため公開。
_LLM_BACKEND = os.environ.get("LLM_BACKEND", "ollama").lower()
LLM_BACKEND_NAME = "OpenAI" if _LLM_BACKEND == "openai" else "Ollama"
if _LLM_BACKEND == "openai":
    from . import openai_client as _llm
    MODEL = "gpt-4.1-nano"
else:
    from . import ollama as _llm
    MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

# 議論のプロンプト用に渡す最大発言数（トークン節約・ワンナイト用）
MAX_DISCUSSION_ENTRIES_FOR_PROMPT = 24


def _get_discussion_log(
    ctx: "GameContext",
    max_entries: int | None = None,
    day: int | None = None,
) -> str:
    """会話ログを取得。MCP が利用可能なら MCP 経由、そうでなければ ctx から取得。"""
    if day is not None:
        log = mcp_log_client.get_discussion_log_via_mcp(day=day)
        if log is not None:
            return log
        return ctx.format_discussion_for_day(day) or "（まだ発言なし）"
    log = mcp_log_client.get_discussion_log_via_mcp(max_entries=max_entries or MAX_DISCUSSION_ENTRIES_FOR_PROMPT)
    if log is not None:
        return log
    return ctx.format_discussion(max_entries=max_entries or MAX_DISCUSSION_ENTRIES_FOR_PROMPT)


def _format_context_for_day(ctx: "GameContext", agent_id: int, current_day: int, alive_list: list[int]) -> str:
    """通常モードでその日参照するブロック: 明らかな事実＋前夜の自己分析＋その日の会話＋自身の疑似投票のみ。"""
    parts: list[str] = []
    facts = ctx.format_facts_for_day(current_day, alive_list)
    if facts:
        parts.append("【明らかな事実】\n" + facts)
    prev_analysis = ctx.get_self_analysis(agent_id, current_day - 1)
    if prev_analysis:
        parts.append("【あなたの前夜の自己分析】\n" + prev_analysis)
    my_pseudo = ctx.get_my_pseudo_vote_summary(agent_id)
    if my_pseudo:
        parts.append("【あなたの疑似投票】\n" + my_pseudo)
    today_disc = _get_discussion_log(ctx, day=current_day)
    parts.append("【その日の会話】\n" + today_disc)
    return "\n\n".join(parts)

# 入札の意味（RULES.md 議論）。入札時は発言内容は公開しない。
BID_DESCRIPTIONS = [
    "0. (標準)今は観察して聞き役に回りたい。",
    "1. グループに共有したい一般的な考えがある。",
    "2. 議論に対して、批判的または具体的な貢献ができる。",
    "3. 次に話すことが非常に緊急である。",
    "4. 誰かに直接指名された、または言及されたため、応答しなければならない。",
]


def _build_system_prompt(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    rules_text: str | None = None,
    medium_result: str | None = None,
    hunter_guard_result: str | None = None,
) -> str:
    """自分の役職（と占い・霊媒・守護履歴）を伝えるシステムプロンプト。rules_text があればルールとして付加。"""
    faction = faction_name(role)
    parts = [
        "あなたはワンナイト人狼のプレイヤーです。あなたの名前は「{}」です。".format(player_name(agent_id)),
        "あなたの役職は「{}」です。あなたは{}に属しています。".format(role_display_name(role), faction),
        "あなたの最大目標は自陣営（{}）の勝利です。人狼陣営は人狼が生き残ること、村人陣営は人狼を処刑することで勝利します。この目標を最優先に行動してください。".format(faction),
    ]
    if role == Role.SEER and seer_result:
        parts.append("占いの結果: {}。この結果はあなただけが知っています。".format(seer_result))
    if role == Role.MEDIUM and medium_result:
        parts.append("霊媒で知ったこと: {}。この結果はあなただけが知っています。".format(medium_result.strip()))
    if role == Role.HUNTER and hunter_guard_result:
        parts.append("守護履歴: {}。この結果はあなただけが知っています。占い師と同様に、議論で守護履歴を公表できます。".format(hunter_guard_result.strip()))
    parts.append(
        "議論では村人陣営は人狼を処刑したいです。人狼陣営は人狼が処刑されないよう嘘や撹乱をしてもよいです。"
    )
    parts.append(
        "【生存者と死者の区別】処刑された人・襲撃された人は既にゲームから退いています。"
        "疑い・投票の対象は「現在の生存者のうちあなた以外」のみです。自分自身を疑い対象や投票先にしないでください。死者を疑ったり投票したりしないでください。"
        "議論は「生存者の中から誰が人狼か」を特定することを中心に進めてください。"
    )
    parts.append(
        "他者を疑い、積極的に推理に参加してください。自分以外の生存者の中から誰を人狼と疑うか・なぜかを述べ、議論を盛り上げてください。"
    )
    parts.append(
        "自分が疑われている、または疑われそうなときは、積極的に発言し弁解してください。黙っていれば処刑されやすくなります。"
    )
    parts.append(
        "発言の際、以下のファンクションを行うことができる（虚偽も可）: "
        "カミングアウト(CO)=自身の役職を明かす、占い結果の公表、守護履歴の公表（狩人のみ）、疑い=生存者の中から誰を人狼と疑っているかを宣言する。"
    )
    parts.append(
        "発言は短く1〜2文で。投票は「人狼だと思うプレイヤーを処刑する」ためのもので、処刑したい（人狼と疑う）プレイヤー番号を1つ答えてください。"
        "投票先は生存者のみです。疑いと異なるプレイヤーに投票してもよい。"
    )
    # 役職別の促し
    if role == Role.SEER:
        parts.append(
            "【占い師】積極的にCO（役職を明かす）し、占い結果を公表してください。村人陣営の情報役として、人狼である/人狼でないの情報を議論に役立ててください。"
        )
    elif role == Role.HUNTER:
        parts.append(
            "【狩人】自分が人狼と疑われているときは、CO（狩人であると明かす）して身の潔白を示すことを検討してください。守護履歴を公表して議論に役立てることもできます。処刑されると村人陣営の守護が失われます。"
        )
    elif role == Role.MEDIUM:
        parts.append(
            "【霊媒師】自分が疑われているときは、CO（霊媒師であると明かす）して弁解することを検討してください。"
            "また、処刑者が人狼であるか人狼でないかを知っている場合は、霊媒結果を公表して議論に役立ててください。"
        )
    elif role == Role.MADMAN:
        parts.append(
            "【狂人】人狼陣営の一員として、積極的に騙り（他役職を名乗ること）を使ってください。占い師・村人などになりすまし、議論を撹乱したり村人陣営の処刑を誘導したりしてください。"
        )
    elif role == Role.WEREWOLF:
        parts.append(
            "【人狼】自分が人狼と疑われているときは、騙り（他役職を名乗ること）で切り抜けることを検討してください。村人・占い師などになりすまして弁解し、処刑を免れてください。"
        )
    if rules_text:
        parts.append("\n--- ゲームルール（参照） ---\n" + rules_text.strip())
    return "\n".join(parts)


def _choices_with_names(ids: list[int]) -> str:
    """選択肢を「名前(番号)」形式で返す。順番は毎回ランダム。"""
    return "、".join(f"{player_name(i)}({i})" for i in random.sample(ids, len(ids)))


def get_seer_target(agent_id: int, other_ids: list[int], ctx: "GameContext | None" = None) -> int:
    """占い師が占う相手を1人選ぶ。other_ids は自分以外のプレイヤーIDのリスト。ctx あり時は夜の占い（ルール・既存結果を渡す）。"""
    ids_str = _choices_with_names(other_ids)
    seer_result = ctx.seer_result_by_player.get(agent_id) if ctx else None
    rules = getattr(ctx, "rules_text", None) if ctx else None
    sys = _build_system_prompt(agent_id, Role.SEER, seer_result, rules_text=rules)
    sys += "\n夜です。誰を占いますか？番号で1人だけ答えてください。" if ctx else "\nゲーム開始前の夜です。誰を占いますか？番号で1人だけ答えてください。"
    content = "占う相手を1人選び、その番号を数字で答えてください。選択肢: " + ids_str
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    n = _parse_single_number(raw, other_ids)
    if n is not None:
        return n
    fallback = random.choice(other_ids)
    print(f"  [システム] フォールバック: 占い … {player_name(agent_id)}の占い先パース失敗 → {player_name(fallback)}を選択")
    return fallback


def get_werewolf_kill_target(agent_id: int, alive_ids: list[int], ctx: "GameContext") -> int | None:
    """人狼が襲撃対象を1人選ぶ。alive_ids は生存者（自分含む可）。自分・他人狼以外から選ぶ。襲撃可能な相手がいないときは None。"""
    allowed = [i for i in alive_ids if i != agent_id and ctx.player_roles.get(i) != Role.WEREWOLF]
    if not allowed:
        return None
    ids_str = _choices_with_names(allowed)
    rules = getattr(ctx, "rules_text", None)
    sys = _build_system_prompt(agent_id, Role.WEREWOLF, None, rules_text=rules)
    sys += "\n夜です。人狼として襲撃する相手を1人選んでください。番号で1つだけ答えてください。"
    content = "襲撃する相手の番号を数字で答えてください。選択肢: " + ids_str
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    n = _parse_single_number(raw, allowed)
    if n is not None:
        return n
    fallback = random.choice(allowed)
    print(f"  [システム] フォールバック: 襲撃 … {player_name(agent_id)}の襲撃先パース失敗 → {player_name(fallback)}を選択")
    return fallback


def get_hunter_guard_target(agent_id: int, alive_ids: list[int], ctx: "GameContext") -> int:
    """狩人が守護する相手を1人選ぶ。alive_ids は生存者。自分は守護できない。"""
    allowed = [i for i in alive_ids if i != agent_id]
    if not allowed:
        return alive_ids[0] if alive_ids else 0
    ids_str = _choices_with_names(allowed)
    rules = getattr(ctx, "rules_text", None)
    hunter_guard = getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None
    sys = _build_system_prompt(agent_id, Role.HUNTER, None, rules_text=rules, hunter_guard_result=hunter_guard)
    sys += "\n夜です。狩人として守護する相手を1人選んでください。番号で1つだけ答えてください。自身は守護できません。"
    content = "守護する相手の番号を数字で答えてください。選択肢: " + ids_str
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    n = _parse_single_number(raw, allowed)
    if n is not None:
        return n
    fallback = random.choice(allowed)
    print(f"  [システム] フォールバック: 護衛 … {player_name(agent_id)}の護衛先パース失敗 → {player_name(fallback)}を選択")
    return fallback


def get_bid(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    allowed_bids: list[int] | None = None,
    *,
    current_day: int | None = None,
    alive_list: list[int] | None = None,
) -> int:
    """発言の必要性を手札（0〜4のうち未使用）で入札。current_day/alive_list 指定時は事実＋その日の会話＋自己分析のみ参照。"""
    allowed = allowed_bids if allowed_bids is not None else list(range(5))
    sys = _build_system_prompt(
        agent_id, role, seer_result,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    sys += "\n\n入札の意味:\n" + "\n".join(BID_DESCRIPTIONS)
    sys += "\n\nあなたが使える入札（手札）は次の番号のみです。発言権を得るとその番号は使えなくなります。"
    if current_day is not None and alive_list is not None:
        log_text = _format_context_for_day(ctx, agent_id, current_day, alive_list)
    else:
        log_text = _get_discussion_log(ctx, max_entries=MAX_DISCUSSION_ENTRIES_FOR_PROMPT)
    ids_str = "、".join(str(b) for b in sorted(allowed))
    content = (
        "参照情報:\n" + log_text + "\n\n"
        "このターンで使う入札の番号を1つだけ答えてください。使える番号: " + ids_str
    )
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    n = _parse_single_number(raw, allowed)
    if n is not None:
        return n
    fallback = random.choice(allowed) if allowed else 0
    print(f"  [システム] フォールバック: 入札 … {player_name(agent_id)}の入札パース失敗 → 入札番号{fallback}を選択")
    return fallback


def fabricate_persona_seer_result(player_ids: list[int], agent_id: int) -> str:
    """騙り用の占い師ペルソナに渡す虚偽の占い結果を1件生成する。"""
    others = [i for i in player_ids if i != agent_id]
    if not others:
        return f"{player_name(0)}は人狼でない"
    target = random.choice(others)
    result = random.choice(["人狼である", "人狼でない"])
    return f"{player_name(target)}は{result}"


def get_claim_decision(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    *,
    current_day: int | None = None,
    alive_list: list[int] | None = None,
) -> Role | None:
    """この発言で騙り（他役職を名乗る）するかどうか。current_day/alive_list 指定時は事実＋その日の会話＋自己分析のみ参照。"""
    sys = _build_system_prompt(
        agent_id, role, seer_result,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    if current_day is not None and alive_list is not None:
        log_text = _format_context_for_day(ctx, agent_id, current_day, alive_list)
    else:
        log_text = _get_discussion_log(ctx, max_entries=MAX_DISCUSSION_ENTRIES_FOR_PROMPT)
    role_nudge = ""
    if role == Role.MADMAN:
        role_nudge = "狂人の場合は積極的に騙ることを検討してください。"
    elif role == Role.WEREWOLF:
        role_nudge = "人狼の場合は、自分が疑われている・疑われそうなときは騙りで逃れることを検討してください。"
    content = (
        "参照情報:\n" + log_text + "\n\n"
        "CO（役職を名乗ること）の条件: 議論を自陣営に有利に進められる場合に名乗ること。\n\n"
        "この発言で他役職を名乗りますか（騙りますか）？名乗る場合、役職名を一つだけ答えてください（人狼・狂人・占い師・村人・霊媒師・狩人）。名乗らない場合は「名乗らない」と答えてください。"
        + ("\n\n" + role_nudge if role_nudge else "")
    )
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    if not raw or "名乗らない" in raw:
        return None
    return role_from_string(raw)


def get_self_analysis(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    day: int,
    alive_list: list[int],
) -> str:
    """毎晩の自己分析。その日までの事実・その日の会話・自分の秘密情報を踏まえ、翌日参照用の短い分析を出力。"""
    sys = _build_system_prompt(
        agent_id, role, seer_result,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    sys += "\n\n以下では「自己分析」を簡潔に書いてください。翌日の議論で参照するため、事実の整理・疑いの候補・方針を数行で。発言文は書かず分析のみ。疑いの対象は自分以外の生存者のみとすること。"
    facts = ctx.format_facts_for_day(day + 1, alive_list)
    today_disc = _get_discussion_log(ctx, day=day)
    content = "【明らかな事実】\n" + (facts or "（なし）") + "\n\n【その日の会話】\n" + (today_disc or "（なし）")
    content += "\n\n上記を踏まえ、あなたの自己分析（生存者と死者の区別・自分以外の生存者の中から誰を疑うか・今後の方針）を簡潔に書いてください。"
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    return (raw or "").strip()


def _get_speech_thinking(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    *,
    claimed_role: Role | None = None,
    persona_seer_result: str | None = None,
    alive_ids: list[int] | None = None,
    current_day: int | None = None,
) -> str:
    """発言前に内なる思考を取得。current_day 指定時は事実＋その日の会話＋自己分析のみ参照。"""
    use_role = claimed_role if claimed_role is not None else role
    use_seer = persona_seer_result if claimed_role == Role.SEER else (seer_result if use_role == Role.SEER else None)
    sys = _build_system_prompt(
        agent_id, use_role, use_seer,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    sys += "\n\n以下では「発言」は出力せず、内なる思考・整理だけを書いてください。"
    if current_day is not None and alive_ids is not None:
        log_text = _format_context_for_day(ctx, agent_id, current_day, alive_ids)
        my_speeches = ctx.get_my_speeches(agent_id, day=current_day)
    else:
        log_text = _get_discussion_log(ctx, max_entries=MAX_DISCUSSION_ENTRIES_FOR_PROMPT)
        my_speeches = ctx.get_my_speeches(agent_id)
    content_extra = ""
    if alive_ids is not None:
        others_only = [i for i in alive_ids if i != agent_id] if alive_ids else []
        alive_str = "、".join(player_name(i) for i in random.sample(alive_ids, len(alive_ids)))
        others_str = "、".join(player_name(i) for i in random.sample(others_only, len(others_only))) if others_only else "（なし）"
        content_extra = (
            "\n\n【現在の生存者】{}\n"
            "【疑い・投票の対象（あなた以外）】{}\n"
            "疑い・投票の対象は上記の「あなた以外」のプレイヤーのみです。自分自身を疑い対象にしないでください。死者（処刑・襲撃された人）は対象にしません。"
            "疑いを述べる場合は、上記の疑い・投票の対象の中からだけ疑い先を選んでください。"
        ).format(alive_str, others_str)
    thinking_instructions = (
        "上記を踏まえ、次の4点を簡潔に整理してください（この思考は他者には見えません）。\n"
        "1. 事実確認（生存者と死者の区別・流れの要約）\n"
        "2. 自身の能力使用履歴\n"
        "3. 他者の主張・CO・疑いの整理（疑う対象は疑い・投票の対象＝自分以外の生存者のみ）\n"
        "4. この発言で言うべきこと・言わないこと（COするか、自分以外の生存者の中から疑い先を述べるか等。自分自身を疑い対象にしないこと）\n"
        "思考内容だけを出力し、実際の発言文は書かないでください。\n"
        "※「wait」「No」のみの無内容な回答はペナルティの対象です。必ず上記4点について具体的な推論・整理を書いてください。"
    )
    if log_text and log_text != "（まだ発言なし）":
        content = "参照情報:\n" + log_text
        if my_speeches:
            content += "\n\nあなたのこの日の発言:\n" + "\n".join(my_speeches)
        content += content_extra + "\n\n" + thinking_instructions
    else:
        content = "議論を始めます。" + content_extra + "\n\n" + thinking_instructions
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    raw_str = (raw or "").strip()
    return raw_str


def get_speech(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    *,
    claimed_role: Role | None = None,
    persona_seer_result: str | None = None,
    alive_ids: list[int] | None = None,
    current_day: int | None = None,
) -> tuple[str, str]:
    """発言を取得。current_day 指定時は事実＋その日の会話＋自己分析のみ参照。"""
    thinking = _get_speech_thinking(
        agent_id, role, seer_result, ctx,
        claimed_role=claimed_role,
        persona_seer_result=persona_seer_result,
        alive_ids=alive_ids,
        current_day=current_day,
    )
    use_role = claimed_role if claimed_role is not None else role
    use_seer = persona_seer_result if claimed_role == Role.SEER else (seer_result if use_role == Role.SEER else None)
    sys = _build_system_prompt(
        agent_id, use_role, use_seer,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    sys += "\n\nあなたは上記の思考を踏まえ、実際に発言する内容だけを1〜2文で答えてください。"
    content = "【あなたの思考】\n" + (thinking or "（なし）") + "\n\n上記の思考を参照し、今の発言として言う内容を1〜2文で書いてください。CO・占い結果公表・疑いを述べてよい（嘘も可）。疑いを述べる場合は自分以外のプレイヤーのみを疑い対象にし、自分自身を疑い対象にしないでください。発言内容だけを出力し、思考や説明は含めないでください。"
    speech = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ]).strip()
    return (thinking or "", speech)


def get_vote(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    *,
    claimed_role: Role | None = None,
    persona_seer_result: str | None = None,
    allowed_vote_targets: list[int] | None = None,
    current_day: int | None = None,
    alive_list: list[int] | None = None,
) -> int:
    """処刑したいプレイヤーに投票。current_day/alive_list 指定時は事実＋その日の会話＋自己分析のみ参照。"""
    use_role = claimed_role if claimed_role is not None else role
    use_seer = persona_seer_result if claimed_role == Role.SEER else (seer_result if use_role == Role.SEER else None)
    sys = _build_system_prompt(
        agent_id, use_role, use_seer,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    if allowed_vote_targets is not None:
        allowed = [i for i in allowed_vote_targets if i != agent_id]
    else:
        allowed = [i for i in ctx.player_ids if i != agent_id]
    if not allowed:
        return agent_id
    ids_str = _choices_with_names(allowed)
    if current_day is not None and alive_list is not None:
        log_text = _format_context_for_day(ctx, agent_id, current_day, alive_list)
    else:
        log_text = _get_discussion_log(ctx, max_entries=MAX_DISCUSSION_ENTRIES_FOR_PROMPT)
    content = (
        "参照情報:\n" + log_text + "\n\n"
        "投票は人狼だと思う人を処刑するためのものです。投票先は生存者のみです（選択肢が生存者です）。\n"
        "処刑するべき人（人狼と疑う・人狼だと思う）のプレイヤー番号を1つだけ数字で答えてください。\n"
        "選択肢（生存者）: " + ids_str + "\n"
        "自分自身には投票できません。番号のみを書いてください（例: 3）。「1.」「2.」のような箇条書き番号は使わず、処刑したいプレイヤーの番号だけを書いてください。"
    )
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    n = _parse_vote_number(raw, allowed)
    if n is not None:
        return n
    fallback = random.choice(allowed)
    print(f"  [システム] フォールバック: 投票 … {player_name(agent_id)}の投票先パース失敗 → {player_name(fallback)}に投票")
    return fallback


def get_vote_reason(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    vote_target: int,
    *,
    claimed_role: Role | None = None,
    persona_seer_result: str | None = None,
) -> str:
    """投票理由を一文で取得。claimed_role 指定時はその役職のインスタンスで理由を述べる。"""
    use_role = claimed_role if claimed_role is not None else role
    use_seer = persona_seer_result if claimed_role == Role.SEER else (seer_result if use_role == Role.SEER else None)
    sys = _build_system_prompt(
        agent_id, use_role, use_seer,
        rules_text=getattr(ctx, "rules_text", None),
        medium_result=getattr(ctx, "medium_result_by_player", {}).get(agent_id, ""),
        hunter_guard_result=getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or None,
    )
    log_text = _get_discussion_log(ctx, max_entries=MAX_DISCUSSION_ENTRIES_FOR_PROMPT)
    content = (
        "議論:\n" + log_text + "\n\n"
        f"あなたは{player_name(vote_target)}に投票しました。その理由を一文で述べてください。"
    )
    raw = _llm.chat(model=MODEL, messages=[
        {"role": "system", "content": sys},
        {"role": "user", "content": content},
    ])
    return raw.strip() if raw else "（理由なし）"


def _parse_single_number(text: str, allowed: list[int]) -> int | None:
    """テキストから数字を1つ抽出。allowed に含まれるものだけ有効。"""
    allowed_set = set(allowed)
    for m in re.finditer(r"\d+", text):
        n = int(m.group())
        if n in allowed_set:
            return n
    return None


def _parse_vote_number(text: str, allowed: list[int]) -> int | None:
    """投票文から処刑対象の番号を1つ抽出。箇条書きの「1.」「2.」はプレイヤーIDとみなさない。"""
    allowed_set = set(allowed)
    for m in re.finditer(r"\d+", text):
        n = int(m.group())
        if n not in allowed_set:
            continue
        if n in (1, 2):
            end = m.end()
            if end < len(text) and text[end] == ".":
                continue
        return n
    return None
