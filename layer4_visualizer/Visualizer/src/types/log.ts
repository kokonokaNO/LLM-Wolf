/** main.py が出力する構造化JSONログの型 */

export type PlayerRoles = Record<string, string>;

export type GameStartEvent = {
  type: "game_start";
  mode: string;
  player_roles: PlayerRoles;
};

export type SeerInitialEvent = {
  type: "seer_initial_normal";
  seer_id: number;
  message: string;
};

export type DayStartEvent = {
  type: "day_start";
  day: number;
  alive: number[];
};

export type DiscussionTurnEvent = {
  type: "discussion_turn";
  day?: number;
  turn: number;
  speaker: number;
  speech: string;
  speaker_role: string;
  /** 発言で主張した役職（CO）。未設定または null のときはCOしていない */
  claimed_role?: string | null;
  /** 発言前の思考内容（ログ用）。未設定のときはなし */
  thinking?: string | null;
};

export type VoteEvent = {
  type: "vote";
  day: number;
  votes: Record<string, number>;
  reasons?: Record<string, string>;
  executed: number;
};

/** 毎晩の個人要約（自己分析）。システムログ・ビジュアライザ用。 */
export type SelfAnalysisEvent = {
  type: "self_analysis";
  day: number;
  player_id: number;
  text: string;
};

/** 毎ターン終了後の疑似投票（システムログ・ビジュアライザ用） */
export type PseudoVoteEvent = {
  type: "pseudo_vote";
  day: number;
  turn: number;
  votes: Record<string, number>;
  counts: Record<string, number>;
};

export type MediumEvent = {
  type: "medium";
  day: number;
  executed: number;
  result: string;
  recipient: number;
};

export type NightSeerEvent = {
  type: "night_seer";
  day: number;
  seer_id: number;
  target: number;
  result: string;
};

export type NightHunterEvent = {
  type: "night_hunter";
  day: number;
  hunter_id: number;
  target: number;
};

export type NightWerewolfEvent = {
  type: "night_werewolf";
  day: number;
  target: number;
  guarded: boolean;
};

export type GameEndResult = {
  player_id: number;
  role: string;
  result: string;
};

export type GameEndEvent = {
  type: "game_end";
  winner: string;
  results: GameEndResult[];
};

export type GameEvent =
  | GameStartEvent
  | SeerInitialEvent
  | DayStartEvent
  | DiscussionTurnEvent
  | VoteEvent
  | PseudoVoteEvent
  | SelfAnalysisEvent
  | MediumEvent
  | NightSeerEvent
  | NightHunterEvent
  | NightWerewolfEvent
  | GameEndEvent;

/** プレイヤーID → 表示名。0=アーサー, 1=ケイト, ... 旧ログにはない場合あり */
export type PlayerNames = string[];

export type GameLog = {
  version: number;
  mode: string;
  player_roles: PlayerRoles;
  /** 表示用名前（0-indexed）。省略時は「プレイヤー0」等にフォールバック */
  player_names?: PlayerNames;
  events: GameEvent[];
};
