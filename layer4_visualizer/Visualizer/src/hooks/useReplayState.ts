import { useMemo } from "react";
import type { GameLog, GameEvent } from "../types/log";

/** 再生位置まで適用した「生存者」を計算 */
function computeAlive(events: GameEvent[], upToIndex: number): Set<number> {
  let alive = new Set<number>();
  const playerIds = new Set<number>();
  for (let i = 0; i <= upToIndex; i++) {
    const e = events[i];
    if (e.type === "game_start") {
      const ids = Object.keys(e.player_roles).map(Number);
      ids.forEach((id) => playerIds.add(id));
      alive = new Set(ids);
    } else if (e.type === "day_start") {
      alive = new Set(e.alive);
    } else if (e.type === "vote" && "executed" in e) {
      alive.delete(e.executed);
    } else if (e.type === "night_werewolf" && !e.guarded) {
      alive.delete(e.target);
    }
    /* night_hunter は護衛なので死亡扱いにしない */
  }
  if (alive.size === 0 && playerIds.size > 0) {
    return playerIds;
  }
  return alive;
}

/** 再生位置までで分かっている「カミングアウト」（発言で主張した役職のみ。claimed_role を使用） */
function computeComingOut(events: GameEvent[], upToIndex: number): Map<number, string> {
  const co = new Map<number, string>();
  for (let i = 0; i <= upToIndex; i++) {
    const e = events[i];
    if (e.type === "discussion_turn" && "claimed_role" in e) {
      const claimed = (e as { claimed_role?: string | null }).claimed_role;
      if (claimed != null && claimed !== "") {
        co.set(e.speaker, claimed);
      }
    }
  }
  return co;
}

/** 再生位置までで分かっている「投票先」（直近の投票イベントの votes） */
function computeVoteTargets(events: GameEvent[], upToIndex: number): Map<number, number> {
  const targets = new Map<number, number>();
  for (let i = 0; i <= upToIndex; i++) {
    const e = events[i];
    if (e.type === "vote" && e.votes) {
      for (const [pid, target] of Object.entries(e.votes)) {
        targets.set(Number(pid), target);
      }
    }
  }
  return targets;
}

/** 再生位置までで直近の疑似投票の投票先・得票数 */
function computePseudoVoteState(
  events: GameEvent[],
  upToIndex: number
): { voteTargets: Map<number, number>; voteCounts: Map<number, number> } {
  const voteTargets = new Map<number, number>();
  const voteCounts = new Map<number, number>();
  for (let i = 0; i <= upToIndex; i++) {
    const e = events[i];
    if (e.type === "pseudo_vote" && "votes" in e && "counts" in e) {
      voteTargets.clear();
      voteCounts.clear();
      for (const [pid, target] of Object.entries((e as { votes: Record<string, number> }).votes)) {
        voteTargets.set(Number(pid), target);
      }
      for (const [pid, count] of Object.entries((e as { counts: Record<string, number> }).counts)) {
        voteCounts.set(Number(pid), count);
      }
    }
  }
  return { voteTargets, voteCounts };
}

export function useReplayState(log: GameLog | null, currentIndex: number) {
  return useMemo(() => {
    if (!log) {
      return {
        alive: new Set<number>(),
        comingOut: new Map<number, string>(),
        voteTargets: new Map<number, number>(),
        pseudoVoteTargets: new Map<number, number>(),
        pseudoVoteCounts: new Map<number, number>(),
        visibleEvents: [] as GameEvent[],
      };
    }
    const events = log.events;
    const alive =
      currentIndex < 0
        ? new Set(Object.keys(log.player_roles).map(Number))
        : computeAlive(events, currentIndex);
    const comingOut = computeComingOut(events, currentIndex);
    const voteTargets = computeVoteTargets(events, currentIndex);
    const { voteTargets: pseudoVoteTargets, voteCounts: pseudoVoteCounts } =
      computePseudoVoteState(events, currentIndex);
    const visibleEvents = events.slice(0, currentIndex + 1);
    return {
      alive,
      comingOut,
      voteTargets,
      pseudoVoteTargets,
      pseudoVoteCounts,
      visibleEvents,
    };
  }, [log, currentIndex]);
}
