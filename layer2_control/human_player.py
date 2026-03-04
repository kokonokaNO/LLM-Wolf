"""
人間プレイヤー用の入力インターフェース。
入札・発言・投票・役職の効果を標準入力から受け、エージェントと同じ型で返す。
"""

from typing import TYPE_CHECKING

from layer1_engine import player_name
from layer1_engine import Role, role_display_name, role_from_string

if TYPE_CHECKING:
    from layer1_engine import GameContext


def _read_int(prompt: str, allowed: list[int], default: int | None = None) -> int:
    """allowed のいずれかの整数を入力させる。不正なら再入力または default。"""
    allowed_str = "、".join(str(x) for x in sorted(allowed))
    while True:
        try:
            line = input(prompt).strip()
            if default is not None and line == "":
                return default
            n = int(line)
            if n in allowed:
                return n
        except ValueError:
            pass
        print(f"  無効です。選択肢: {allowed_str}")


def _read_choice(prompt: str, choices: list[str], default: str | None = None) -> str:
    """choices のいずれか（または空で default）を入力させる。"""
    choices_str = " / ".join(choices)
    while True:
        line = input(prompt).strip()
        if default is not None and line == "":
            return default
        if line in choices:
            return line
        print(f"  無効です。選択肢: {choices_str}")


def _print_private_info(role: Role, seer_result: str | None, medium_result: str, hunter_guard_result: str = "") -> None:
    """自分の役職と非公開情報を一行ずつ表示。"""
    print(f"（あなたの役職: {role_display_name(role)}）")
    if seer_result:
        for line in seer_result.strip().split("\n"):
            print(f"（占い・開始時情報: {line.strip()}）")
    if medium_result:
        for line in medium_result.strip().split("\n"):
            if line.strip():
                print(f"（霊媒で知ったこと: {line.strip()}）")
    if hunter_guard_result:
        for line in hunter_guard_result.strip().split("\n"):
            if line.strip():
                print(f"（守護履歴: {line.strip()}）")


def _print_context_for_day(ctx: "GameContext", agent_id: int, current_day: int, alive_list: list[int]) -> None:
    """通常モード用: 事実＋その日の会話＋自身の疑似投票のみ表示（人間には自己分析は空）。"""
    facts = ctx.format_facts_for_day(current_day, alive_list)
    if facts:
        print("【明らかな事実】")
        print(facts)
    my_pseudo = getattr(ctx, "get_my_pseudo_vote_summary", lambda _: "")(agent_id)
    if my_pseudo:
        print("\n【あなたの疑似投票】")
        print(my_pseudo)
    today_disc = ctx.format_discussion_for_day(current_day)
    if today_disc:
        print("\n【その日の会話】")
        print(today_disc)
    print()


def get_bid(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    *,
    allowed_bids: list[int] | None = None,
    current_day: int | None = None,
    alive_list: list[int] | None = None,
) -> int:
    """人間の入札を1つ受け取る。"""
    allowed = allowed_bids if allowed_bids is not None else list(range(5))
    if not allowed:
        return -1
    medium_result = getattr(ctx, "medium_result_by_player", {}).get(agent_id, "") or ""
    print("\n--- [あなたのターン] 入札 ---")
    if current_day is not None and alive_list is not None:
        _print_context_for_day(ctx, agent_id, current_day, alive_list)
    _print_private_info(role, seer_result, medium_result, getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or "")
    print("入札の意味: 0=観察して聞き役, 1=一般的な考え, 2=批判的・具体的貢献, 3=緊急, 4=指名されたので応答")
    prompt = f"使える入札番号 {sorted(allowed)} のうち1つを入力: "
    return _read_int(prompt, allowed, default=allowed[0])


def get_claim_decision(
    agent_id: int,
    role: Role,
    seer_result: str | None,
    ctx: "GameContext",
    *,
    current_day: int | None = None,
    alive_list: list[int] | None = None,
) -> Role | None:
    """この発言で騙り（他役職を名乗る）するか。名乗る場合は役職を返す。"""
    choices = ["人狼", "狂人", "占い師", "村人", "霊媒師", "狩人", "名乗らない"]
    medium_result = getattr(ctx, "medium_result_by_player", {}).get(agent_id, "") or ""
    print("\n--- [あなたのターン] 騙り ---")
    if current_day is not None and alive_list is not None:
        _print_context_for_day(ctx, agent_id, current_day, alive_list)
    _print_private_info(role, seer_result, medium_result, getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or "")
    line = _read_choice(
        "他役職を名乗りますか？ 名乗る場合は役職を1つ、名乗らない場合は「名乗らない」: ",
        choices,
        default="名乗らない",
    )
    if line == "名乗らない":
        return None
    return role_from_string(line)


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
    """人間の発言を1行受け取る。(思考, 発言) を返す。思考は空でよい。"""
    medium_result = getattr(ctx, "medium_result_by_player", {}).get(agent_id, "") or ""
    print("\n--- [あなたのターン] 発言 ---")
    if current_day is not None and alive_ids is not None:
        _print_context_for_day(ctx, agent_id, current_day, alive_ids)
    _print_private_info(role, seer_result, medium_result, getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or "")
    if claimed_role is not None:
        print(f"（あなたはこの発言で {role_display_name(claimed_role)} として名乗っています）")
    speech = input("発言内容（1〜2文）: ").strip()
    if not speech:
        speech = "（発言なし）"
    return ("", speech)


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
    """処刑したいプレイヤー番号を1つ受け取る。"""
    if allowed_vote_targets is None:
        allowed = [i for i in ctx.player_ids if i != agent_id]
    else:
        allowed = [i for i in allowed_vote_targets if i != agent_id]
    if not allowed:
        return agent_id
    medium_result = getattr(ctx, "medium_result_by_player", {}).get(agent_id, "") or ""
    print("\n--- [あなたのターン] 投票 ---")
    if current_day is not None and alive_list is not None:
        _print_context_for_day(ctx, agent_id, current_day, alive_list)
    _print_private_info(role, seer_result, medium_result, getattr(ctx, "hunter_guard_by_player", {}).get(agent_id, "") or "")
    choices_str = "、".join(f"{player_name(i)}({i})" for i in sorted(allowed))
    prompt = f"処刑したい相手の番号を1つ入力（選択肢: {choices_str}）: "
    return _read_int(prompt, allowed)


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
    """投票理由を1行受け取る（任意）。"""
    reason = input(f"{player_name(vote_target)}に投票した理由（任意・Enterで省略）: ").strip()
    return reason if reason else "（ユーザの選択）"


def get_seer_target(agent_id: int, other_ids: list[int], ctx: "GameContext | None" = None) -> int:
    """占う相手のプレイヤー番号を1つ受け取る。"""
    if not other_ids:
        return agent_id
    print("\n--- [夜・占い師] 占う相手を選んでください ---")
    choices_str = "、".join(f"{player_name(i)}({i})" for i in sorted(other_ids))
    prompt = f"占う相手の番号を1つ入力（選択肢: {choices_str}）: "
    return _read_int(prompt, other_ids)


def get_hunter_guard_target(agent_id: int, alive_ids: list[int], ctx: "GameContext") -> int:
    """守護する相手のプレイヤー番号を1つ受け取る。自分は選べない。"""
    allowed = [i for i in alive_ids if i != agent_id]
    if not allowed:
        return alive_ids[0] if alive_ids else agent_id
    print("\n--- [夜・狩人] 守護する相手を選んでください ---")
    choices_str = "、".join(f"{player_name(i)}({i})" for i in sorted(allowed))
    prompt = f"守護する相手の番号を1つ入力（選択肢: {choices_str}）: "
    return _read_int(prompt, allowed)


def get_werewolf_kill_target(agent_id: int, alive_ids: list[int], ctx: "GameContext") -> int | None:
    """襲撃する相手のプレイヤー番号を1つ受け取る。自分・他人狼は選べない。襲撃可能な相手がいないときは None。"""
    allowed = [i for i in alive_ids if i != agent_id and ctx.player_roles.get(i) != Role.WEREWOLF]
    if not allowed:
        return None
    print("\n--- [夜・人狼] 襲撃する相手を選んでください（人狼は選べません） ---")
    choices_str = "、".join(f"{player_name(i)}({i})" for i in sorted(allowed))
    prompt = f"襲撃する相手の番号を1つ入力（選択肢: {choices_str}）: "
    return _read_int(prompt, allowed)


def get_persona_seer_result_for_claim(player_ids: list[int], agent_id: int) -> str:
    """騙りで占い師を名乗るとき、公表する占い結果を人間に入力させる。"""
    others = [i for i in player_ids if i != agent_id]
    if not others:
        return f"{player_name(0)}は人狼でない"
    print("騙りで占い師を名乗る場合、公表する占い結果を入力してください（例: ダイアナは人狼である、または ダイアナは人狼でない）。")
    line = input("占い結果: ").strip()
    if line:
        return line
    import random
    target = random.choice(others)
    result = random.choice(["人狼である", "人狼でない"])
    return f"{player_name(target)}は{result}"
