/** 役職名（ログ） → sprites/ のファイル名 */
export const ROLE_TO_SPRITE: Record<string, string> = {
  村人: "villager",
  人狼: "werewolf",
  占い師: "seer",
  狩人: "hunter",
  狂人: "madman",
  霊媒師: "medium",
};

import villagerUrl from "./villager.png";
import werewolfUrl from "./werewolf.png";
import seerUrl from "./seer.png";
import hunterUrl from "./hunter.png";
import madmanUrl from "./madman.png";
import mediumUrl from "./medium.png";

const SPRITE_URLS: Record<string, string> = {
  villager: villagerUrl,
  werewolf: werewolfUrl,
  seer: seerUrl,
  hunter: hunterUrl,
  madman: madmanUrl,
  medium: mediumUrl,
};

export function getSpriteUrl(role: string): string | undefined {
  const key = ROLE_TO_SPRITE[role];
  return key ? SPRITE_URLS[key] : undefined;
}
