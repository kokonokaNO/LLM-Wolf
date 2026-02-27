import { useState } from "react";
import type { PlayerRoles } from "../types/log";
import { getSpriteUrl } from "../assets/sprites";

const MAX_VOTE_METER = 8; // メーターの最大スケール（8人）

type Props = {
  displayName: string;
  role: string;
  isAlive: boolean;
  comingOut: string | undefined;
  /** 直近の疑似投票でこのキャラが投票した先の名前（疑い先の領域に表示） */
  pseudoVoteTargetName: string | undefined;
  /** 直近の疑似投票でこのキャラが得た票数（その下をメーター表示） */
  pseudoVoteCount: number | undefined;
};

export function CharacterComponent({
  displayName,
  role,
  isAlive,
  comingOut,
  pseudoVoteTargetName,
  pseudoVoteCount,
}: Props) {
  const [imageReady, setImageReady] = useState(false);
  const [imageError, setImageError] = useState(false);
  const imgUrl = getSpriteUrl(role);
  const showPlaceholder = !imgUrl || !imageReady || imageError;

  return (
    <div className={`character-component ${isAlive ? "" : "character-dead"}`}>
      <div className="character-main">
        <span className="character-id">{displayName}</span>
        <div className="character-image-wrap">
          {imgUrl && (
            <img
              src={imgUrl}
              alt={`${displayName} (${role})`}
              style={{ display: showPlaceholder ? "none" : "block" }}
              onLoad={() => {
                setImageReady(true);
                setImageError(false);
              }}
              onError={() => setImageError(true)}
            />
          )}
          <div
            className="character-image-placeholder"
            aria-hidden
            style={{ display: showPlaceholder ? "flex" : "none" }}
          >
            {displayName}
          </div>
        </div>
      </div>
      <div className="character-info">
        <div className="character-co" title="カミングアウト">
          {comingOut != null ? `CO:${comingOut}` : "CO:—"}
        </div>
        <div className="character-pseudo-target" title="疑似投票の投票先">
          {pseudoVoteTargetName !== undefined ? `投票先: ${pseudoVoteTargetName}` : "—"}
        </div>
        <div className="character-vote-meter-wrap" title="得票数">
          <span className="character-vote-meter-label">得票数</span>
          <div className="character-vote-meter">
            <div
              className="character-vote-meter-fill"
              style={{
                width: pseudoVoteCount !== undefined ? `${(pseudoVoteCount / MAX_VOTE_METER) * 100}%` : "0%",
              }}
            />
          </div>
          {pseudoVoteCount !== undefined && (
            <span className="character-vote-meter-value">{pseudoVoteCount}票</span>
          )}
        </div>
      </div>
    </div>
  );
}

function playerDisplayName(names: string[] | undefined, id: number): string {
  return names && names[id] != null ? names[id] : `プレイヤー${id}`;
}

type GridProps = {
  playerRoles: PlayerRoles;
  playerNames?: string[];
  alive: Set<number>;
  comingOut: Map<number, string>;
  pseudoVoteTargets: Map<number, number>;
  pseudoVoteCounts: Map<number, number>;
};

export function CharacterGrid({
  playerRoles,
  playerNames,
  alive,
  comingOut,
  pseudoVoteTargets,
  pseudoVoteCounts,
}: GridProps) {
  const ids = Object.keys(playerRoles)
    .map(Number)
    .sort((a, b) => a - b);

  return (
    <div className="character-grid">
      {ids.map((id) => (
        <CharacterComponent
          key={id}
          displayName={playerDisplayName(playerNames, id)}
          role={playerRoles[String(id)] ?? "?"}
          isAlive={alive.has(id)}
          comingOut={comingOut.get(id)}
          pseudoVoteTargetName={
            pseudoVoteTargets.has(id)
              ? playerDisplayName(playerNames, pseudoVoteTargets.get(id)!)
              : undefined
          }
          pseudoVoteCount={pseudoVoteCounts.get(id)}
        />
      ))}
    </div>
  );
}
