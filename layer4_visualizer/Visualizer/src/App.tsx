import { useState, useCallback, useRef, useEffect } from "react";
import type { GameLog, GameEvent } from "./types/log";
import { useReplayState } from "./hooks/useReplayState";
import { CharacterGrid } from "./components/CharacterComponent";
import { ChatComponent } from "./components/ChatComponent";

const DEFAULT_NAMES = [
  "アーサー", "ケイト", "キャスパー", "ダイアナ",
  "エドワード", "フィオナ", "ギルバート", "ヘレン",
];

function parseLog(json: string): GameLog | null {
  try {
    const data = JSON.parse(json) as unknown;
    if (
      data &&
      typeof data === "object" &&
      "version" in data &&
      "player_roles" in data &&
      "events" in data &&
      Array.isArray((data as GameLog).events)
    ) {
      return data as GameLog;
    }
  } catch {
    // ignore
  }
  return null;
}

function wsUrlToHttp(wsUrl: string): string {
  return wsUrl.replace(/^ws:\/\//, "http://").replace(/^wss:\/\//, "https://");
}

type SelectSource = "none" | "file" | "live";

export default function App() {
  const [log, setLog] = useState<GameLog | null>(null);
  const [currentIndex, setCurrentIndex] = useState(-1);
  const [error, setError] = useState<string | null>(null);
  const [showThinking, setShowThinking] = useState(true);
  const [showSpeakerRole, setShowSpeakerRole] = useState(true);
  const [showClaimedRole, setShowClaimedRole] = useState(true);
  const [showPseudoVote, setShowPseudoVote] = useState(true);
  const [showPersonalSummary, setShowPersonalSummary] = useState(false);
  const [showVoteReasons, setShowVoteReasons] = useState(false);
  const [liveLlmBackend, setLiveLlmBackend] = useState<"ollama" | "openai">("ollama");
  const [liveOllamaModel, setLiveOllamaModel] = useState<string>("qwen2.5:7b");
  const [liveHuman, setLiveHuman] = useState<number | null>(null);
  const [livePreset, setLivePreset] = useState<string>("normal");
  const [livePresets, setLivePresets] = useState<{ id: string; name: string; num_players: number }[]>([]);

  const [selectSource, setSelectSource] = useState<SelectSource>("none");
  const [liveServerUrl, setLiveServerUrl] = useState(
    () => (typeof window !== "undefined" && window.location.port !== "5173" ? window.location.origin : "http://localhost:8000")
  );
  const [wsConnected, setWsConnected] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [liveSavedLogUrl, setLiveSavedLogUrl] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const { alive, comingOut, pseudoVoteTargets, pseudoVoteCounts, visibleEvents } =
    useReplayState(log, currentIndex);

  // #region agent log
  useEffect(() => {
    const hasLog = !!log;
    const onLiveScreen = selectSource === "live";
    const backendIsOllama = liveLlmBackend === "ollama";
    const modelSelectorVisible = !hasLog && onLiveScreen && backendIsOllama;
    fetch("http://127.0.0.1:7452/ingest/516061a4-1b0e-412f-ae4a-2921c3ee5c69", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Debug-Session-Id": "ecf895" },
      body: JSON.stringify({
        sessionId: "ecf895",
        location: "App.tsx:live-view-state",
        message: "Visualizer live view state",
        data: {
          hasLog,
          selectSource,
          liveLlmBackend,
          liveOllamaModel,
          onLiveScreen,
          backendIsOllama,
          modelSelectorVisible,
        },
        timestamp: Date.now(),
        hypothesisId: "H1-H5",
      }),
    }).catch(() => {});
  }, [log, selectSource, liveLlmBackend, liveOllamaModel]);
  // #endregion

  const onFileChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;
      setError(null);
      const reader = new FileReader();
      reader.onload = () => {
        const text = reader.result as string;
        const parsed = parseLog(text);
        if (parsed) {
          setLog(parsed);
          setCurrentIndex(-1);
        } else {
          setError("構造化JSONとして認識できませんでした。");
          setLog(null);
        }
      };
      reader.readAsText(file, "UTF-8");
      e.target.value = "";
    },
    []
  );

  const connectLive = useCallback(() => {
    setLiveError(null);
    const base = liveServerUrl.trim().replace(/\/+$/, "");
    const wsUrl = base.replace(/^http:\/\//, "ws://").replace(/^https:\/\//, "wss://") + "/ws";
    const ws = new WebSocket(wsUrl);
    ws.onopen = () => { setWsConnected(true); setLiveSavedLogUrl(null); };
    ws.onclose = () => {
      setWsConnected(false);
      wsRef.current = null;
    };
    ws.onerror = () => setLiveError("接続に失敗しました");
    ws.onmessage = (event) => {
      try {
        const raw = JSON.parse(event.data as string) as
          | (GameEvent & { player_names?: string[] })
          | { type: "error"; message: string }
          | { type: "log_saved"; json_url?: string; txt_url?: string }
          | { type: "log_save_error"; message: string };
        if (raw.type === "error") {
          setLiveError(raw.message);
          return;
        }
        if (raw.type === "log_save_error") {
          setLiveError(raw.message ?? "ログの保存に失敗しました");
          return;
        }
        if (raw.type === "log_saved") {
          // ゲームイベントではないので events に追加しない（存在するログは json_url で参照）
          const base = liveServerUrl.trim().replace(/\/+$/, "");
          if (raw.json_url) setLiveSavedLogUrl(base + raw.json_url);
          return;
        }
        const ev = raw;
        if (ev.type === "game_start") setLiveSavedLogUrl(null);
        setLog((prev) => {
          if (ev.type === "game_start") {
            const names = ev.player_names ?? DEFAULT_NAMES;
            return {
              version: 1,
              mode: ev.mode,
              player_roles: ev.player_roles ?? {},
              player_names: names,
              events: [ev],
            };
          }
          if (prev) {
            return { ...prev, events: [...prev.events, ev] };
          }
          return prev;
        });
        setCurrentIndex((i) => (ev.type === "game_start" ? 0 : i + 1));
      } catch {
        setLiveError("イベントの解析に失敗しました");
      }
    };
    wsRef.current = ws;
  }, [liveServerUrl]);

  const disconnectLive = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setWsConnected(false);
  }, []);

  const startGame = useCallback(async () => {
    setLiveError(null);
    const base = liveServerUrl.trim().replace(/\/+$/, "");
    const apiUrl = wsUrlToHttp(base) + "/api/start";
    try {
      const res = await fetch(apiUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preset: livePreset,
          human: liveHuman,
          llm_backend: liveLlmBackend,
          ollama_model: liveOllamaModel,
        }),
      });
      const data = await res.json();
      if (!data.ok) {
        setLiveError(data.error ?? "ゲーム開始に失敗しました");
      }
    } catch (e) {
      setLiveError((e as Error).message ?? "リクエストに失敗しました");
    }
  }, [liveServerUrl, liveHuman, liveLlmBackend, liveOllamaModel, livePreset]);

  // リアルタイム画面でプリセット一覧を取得
  useEffect(() => {
    if (selectSource !== "live" || !liveServerUrl.trim()) {
      setLivePresets([]);
      return;
    }
    const base = liveServerUrl.trim().replace(/\/+$/, "");
    const url = wsUrlToHttp(base) + "/api/presets";
    fetch(url)
      .then((res) => res.json())
      .then((data: { presets?: { id: string; name: string; num_players: number }[] }) => {
        const list = data.presets ?? [];
        setLivePresets(list);
        if (list.length > 0 && !list.some((p) => p.id === livePreset)) {
          setLivePreset(list[0].id);
        }
      })
      .catch(() => setLivePresets([]));
  }, [selectSource, liveServerUrl, livePreset]);

  useEffect(() => {
    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  const canNext = log && currentIndex < log.events.length - 1;
  const handleNext = useCallback(() => {
    if (!log) return;
    if (currentIndex < log.events.length - 1) {
      setCurrentIndex((i) => i + 1);
    }
  }, [log, currentIndex]);

  const maxIndex = log ? log.events.length - 1 : -1;

  if (!log) {
    return (
      <div className="app app-file-select">
        <div className="file-select-card">
          <h1>人狼ゲーム ビジュアライザ</h1>
          {selectSource === "none" && (
            <>
              <p>ログの取得方法を選んでください。</p>
              <div className="source-buttons">
                <button type="button" onClick={() => setSelectSource("file")}>
                  ファイルで開く
                </button>
                <button type="button" onClick={() => setSelectSource("live")}>
                  リアルタイム（サーバーに接続）
                </button>
              </div>
            </>
          )}
          {selectSource === "file" && (
            <>
              <p>main.py が出力した構造化JSON（logs/*.json）を選択してください。</p>
              <label className="file-select-label">
                <input
                  type="file"
                  accept=".json,application/json"
                  onChange={onFileChange}
                />
                ファイルを選択
              </label>
              <button type="button" className="back-link" onClick={() => setSelectSource("none")}>
                戻る
              </button>
              {error && <p className="file-select-error">{error}</p>}
            </>
          )}
          {selectSource === "live" && (
            <>
              <p>サーバーURLを入力して接続し、ゲーム開始でリアルタイム表示します。</p>
              <div className="live-connect">
                <input
                  type="text"
                  value={liveServerUrl}
                  onChange={(e) => setLiveServerUrl(e.target.value)}
                  placeholder="http://localhost:8000"
                  className="live-url-input"
                />
                <div className="live-options">
                  <label className="live-option">
                    プリセット:{" "}
                    <select
                      value={livePreset}
                      onChange={(e) => setLivePreset(e.target.value)}
                      disabled={livePresets.length === 0}
                    >
                      {livePresets.length === 0 ? (
                        <option value="normal">読み込み中…</option>
                      ) : (
                        livePresets.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}（{p.num_players}人）
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                  <label className="live-option">
                    LLM:{" "}
                    <select
                      value={liveLlmBackend}
                      onChange={(e) => setLiveLlmBackend(e.target.value as "ollama" | "openai")}
                    >
                      <option value="ollama">Ollama</option>
                      <option value="openai">OpenAI</option>
                    </select>
                  </label>
                  {liveLlmBackend === "ollama" && (
                    <label className="live-option">
                      モデル:{" "}
                      <select
                        value={liveOllamaModel}
                        onChange={(e) => setLiveOllamaModel(e.target.value)}
                      >
                        <option value="qwen2.5:7b">qwen2.5:7b</option>
                        <option value="qwen3.5:4b">qwen3.5:4b</option>
                      </select>
                    </label>
                  )}
                  <label className="live-option">
                    ヒューマン:{" "}
                    <select
                      value={liveHuman === null ? "" : liveHuman}
                      onChange={(e) => setLiveHuman(e.target.value === "" ? null : Number(e.target.value))}
                    >
                      <option value="">なし</option>
                      {(livePresets.find((p) => p.id === livePreset)?.num_players ?? 8) > 0 &&
                        Array.from(
                          { length: livePresets.find((p) => p.id === livePreset)?.num_players ?? 8 },
                          (_, i) => i
                        ).map((id) => (
                          <option key={id} value={id}>
                            プレイヤー{id}
                          </option>
                        ))}
                    </select>
                  </label>
                </div>
                {!wsConnected ? (
                  <button type="button" onClick={connectLive}>
                    接続
                  </button>
                ) : (
                  <>
                    <span className="live-status">接続中</span>
                    <button type="button" onClick={startGame}>
                      ゲーム開始
                    </button>
                    <button type="button" onClick={disconnectLive}>
                      切断
                    </button>
                  </>
                )}
              </div>
              <button type="button" className="back-link" onClick={() => { disconnectLive(); setSelectSource("none"); setLiveSavedLogUrl(null); }}>
                戻る
              </button>
              {liveError && <p className="file-select-error">{liveError}</p>}
              {liveSavedLogUrl && (
                <p className="file-select-success">
                  ログを保存しました: <a href={liveSavedLogUrl} target="_blank" rel="noopener noreferrer">JSONを開く</a>
                </p>
              )}
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="app">
      <header className="app-header">
        <span>LLM人狼</span>
        <div className="header-controls">
          <input
            type="file"
            accept=".json,application/json"
            onChange={onFileChange}
            className="header-file-input"
            id="header-file"
          />
          <label htmlFor="header-file" className="header-file-label">
            別のログを開く
          </label>
          <span className="progress">
            {Math.max(0, currentIndex + 1)} / {log.events.length}
          </span>
          {liveSavedLogUrl && (
            <span className="header-saved-log">
              ログ保存: <a href={liveSavedLogUrl} target="_blank" rel="noopener noreferrer">JSON</a>
            </span>
          )}
        </div>
      </header>
      <div className="app-body">
        <div className="panel-characters">
          <CharacterGrid
            playerRoles={log.player_roles}
            playerNames={log.player_names}
            alive={alive}
            comingOut={comingOut}
            pseudoVoteTargets={pseudoVoteTargets}
            pseudoVoteCounts={pseudoVoteCounts}
          />
        </div>
        <div className="panel-chat">
          <div className="panel-chat-inner">
            <ChatComponent
              events={visibleEvents}
              showThinking={showThinking}
              showSpeakerRole={showSpeakerRole}
              showClaimedRole={showClaimedRole}
              showPseudoVote={showPseudoVote}
              showPersonalSummary={showPersonalSummary}
              showVoteReasons={showVoteReasons}
              playerNames={log.player_names}
            />
            <div className="chat-controls">
              <label className="chat-controls-checkbox">
                <input
                  type="checkbox"
                  checked={showThinking}
                  onChange={(e) => setShowThinking(e.target.checked)}
                />
                思考を表示
              </label>
              <label className="chat-controls-checkbox">
                <input
                  type="checkbox"
                  checked={showSpeakerRole}
                  onChange={(e) => setShowSpeakerRole(e.target.checked)}
                />
                役職を表示
              </label>
              <label className="chat-controls-checkbox">
                <input
                  type="checkbox"
                  checked={showClaimedRole}
                  onChange={(e) => setShowClaimedRole(e.target.checked)}
                />
                COを表示
              </label>
              <label className="chat-controls-checkbox">
                <input
                  type="checkbox"
                  checked={showPseudoVote}
                  onChange={(e) => setShowPseudoVote(e.target.checked)}
                />
                疑似投票を表示
              </label>
              <label className="chat-controls-checkbox">
                <input
                  type="checkbox"
                  checked={showPersonalSummary}
                  onChange={(e) => setShowPersonalSummary(e.target.checked)}
                />
                個人の要約を表示
              </label>
              <label className="chat-controls-checkbox">
                <input
                  type="checkbox"
                  checked={showVoteReasons}
                  onChange={(e) => setShowVoteReasons(e.target.checked)}
                />
                投票理由を表示
              </label>
              <button
                type="button"
                className="btn-next"
                onClick={handleNext}
                disabled={!canNext}
              >
                次へ
              </button>
              <input
                type="range"
                min={-1}
                max={maxIndex}
                value={currentIndex}
                onChange={(e) => setCurrentIndex(Number(e.target.value))}
                className="progress-slider"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
