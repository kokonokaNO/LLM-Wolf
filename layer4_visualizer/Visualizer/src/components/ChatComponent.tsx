import { useRef, useEffect } from "react";
import type { GameEvent } from "../types/log";

type MessageItem =
  | { key: string; text: string }
  | { key: string; thinking?: string; speech: string };

function playerDisplayName(names: string[] | undefined, id: number): string {
  return names && names[id] != null ? names[id] : `プレイヤー${id}`;
}

type DisplayOptions = {
  showSpeakerRole?: boolean;
  showClaimedRole?: boolean;
  showVoteReasons?: boolean;
};

function eventToMessage(
  e: GameEvent,
  getName: (id: number) => string,
  options: DisplayOptions = {}
): MessageItem {
  const { showSpeakerRole = true, showClaimedRole = true, showVoteReasons = false } = options;
  const i = (e as { type: string }).type;
  if (i === "game_start") {
    return { key: "game_start", text: "ゲーム開始" };
  }
  if (i === "seer_initial_normal") {
    const ev = e as { seer_id: number; message: string };
    return { key: `seer-${ev.seer_id}`, text: `【占い】${ev.message}` };
  }
  if (i === "day_start") {
    const ev = e as { day: number };
    return { key: `day-${ev.day}`, text: `——— 昼 ${ev.day} 日目 ———` };
  }
  if (i === "discussion_turn") {
    const ev = e as {
      day?: number;
      turn: number;
      speaker: number;
      speech: string;
      speaker_role: string;
      claimed_role?: string | null;
      thinking?: string | null;
    };
    const role = showSpeakerRole && ev.speaker_role ? ` (${ev.speaker_role})` : "";
    const claimed = showClaimedRole && ev.claimed_role ? ` (CO: ${ev.claimed_role})` : "";
    const speech = `${getName(ev.speaker)}${role}${claimed}: ${ev.speech.replace(/\n/g, " ")}`;
    const thinking =
      ev.thinking && ev.thinking.trim()
        ? ev.thinking.trim().replace(/\n/g, " ")
        : undefined;
    return {
      key: `d${ev.day ?? 0}-t${ev.turn}`,
      thinking,
      speech,
    };
  }
  if (i === "vote") {
    const ev = e as { day: number; executed: number; reasons?: Record<string, string> };
    let text = `【投票結果】${getName(ev.executed)}が処刑されました。`;
    if (showVoteReasons && ev.reasons && Object.keys(ev.reasons).length > 0) {
      const reasonLines = Object.entries(ev.reasons).map(
        ([id, r]) => `${getName(Number(id))}: ${(r || "").replace(/\n/g, " ")}`
      );
      text += "\n投票理由: " + reasonLines.join("；");
    }
    return { key: `vote-${ev.day}`, text };
  }
  if (i === "self_analysis") {
    const ev = e as { day: number; player_id: number; text: string };
    const short = ev.text.length > 150 ? ev.text.slice(0, 150) + "…" : ev.text;
    return {
      key: `self_analysis-${ev.day}-${ev.player_id}`,
      text: `【個人要約】${getName(ev.player_id)}: ${short.replace(/\n/g, " ")}`,
    };
  }
  if (i === "pseudo_vote") {
    const ev = e as {
      day: number;
      turn: number;
      votes: Record<string, number>;
      counts: Record<string, number>;
    };
    const voteLines = Object.entries(ev.votes).map(
      ([fromId, toId]) => `${getName(Number(fromId))}→${getName(toId)}`
    );
    const countLines = Object.entries(ev.counts)
      .filter(([, c]) => c > 0)
      .map(([pid, c]) => `${getName(Number(pid))} ${c}票`)
      .join("、");
    return {
      key: `pseudo-${ev.day}-${ev.turn}`,
      text: `【疑似投票】第${ev.day}日 ターン${ev.turn}: ${voteLines.join("、")} | 獲得票: ${countLines || "なし"}`,
    };
  }
  if (i === "medium") {
    const ev = e as { executed: number; result: string; recipient: number };
    return {
      key: `medium-${ev.executed}`,
      text: `【霊媒】処刑者${getName(ev.executed)}は${ev.result}。結果は${getName(ev.recipient)}に伝えられた。`,
    };
  }
  if (i === "night_seer") {
    const ev = e as { day: number; seer_id: number; target: number; result: string };
    return {
      key: `night_seer-${ev.day}-${ev.seer_id}`,
      text: `【占い】${getName(ev.seer_id)}が${getName(ev.target)}を占う → ${ev.result}`,
    };
  }
  if (i === "night_hunter") {
    const ev = e as { hunter_id: number; target: number };
    return {
      key: `hunter-${ev.hunter_id}`,
      text: `【狩人】${getName(ev.hunter_id)}が${getName(ev.target)}を護衛。`,
    };
  }
  if (i === "night_werewolf") {
    const ev = e as { target: number; guarded: boolean };
    if (ev.guarded) {
      return { key: "werewolf-guarded", text: "【人狼】襲撃は狩人の守護により防がれた。" };
    }
    return {
      key: `werewolf-${ev.target}`,
      text: `【人狼】${getName(ev.target)}が襲撃された。`,
    };
  }
  if (i === "game_end") {
    const ev = e as { winner: string };
    return { key: "game_end", text: `【ゲーム終了】勝者: ${ev.winner}` };
  }
  return { key: "unknown", text: JSON.stringify(e) };
}

type Props = {
  events: GameEvent[];
  showThinking: boolean;
  showSpeakerRole?: boolean;
  showClaimedRole?: boolean;
  showPseudoVote?: boolean;
  showPersonalSummary?: boolean;
  showVoteReasons?: boolean;
  playerNames?: string[];
};

export function ChatComponent({
  events,
  showThinking,
  showSpeakerRole = true,
  showClaimedRole = true,
  showPseudoVote = true,
  showPersonalSummary = false,
  showVoteReasons = false,
  playerNames,
}: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const getName = (id: number) => playerDisplayName(playerNames, id);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events.length]);

  const filteredEvents = events.filter((e) => {
    const t = (e as { type: string }).type;
    if (t === "pseudo_vote" && !showPseudoVote) return false;
    if (t === "self_analysis" && !showPersonalSummary) return false;
    return true;
  });
  const messages = filteredEvents.map((e) =>
    eventToMessage(e, getName, { showSpeakerRole, showClaimedRole, showVoteReasons })
  );

  return (
    <div className="chat-component">
      <div className="chat-messages">
        {messages.length === 0 ? (
          <div className="chat-placeholder">ログを選択して「次へ」で再生してください。</div>
        ) : (
          messages.map((m) => (
            <div key={m.key} className="chat-message">
              {"text" in m ? (
                m.text
              ) : (
                <>
                  {showThinking && m.thinking && (
                    <div className="chat-thinking">【思考】 {m.thinking}</div>
                  )}
                  <div className="chat-speech">{m.speech}</div>
                </>
              )}
            </div>
          ))
        )}
        <div ref={endRef} />
      </div>
    </div>
  );
}
