"""
人狼ゲームのリアルタイムビジュアライズ用サーバー。
WebSocket でクライアントにイベントを配信し、POST /api/start でゲームを開始する。

使い方:
  1. pip install fastapi uvicorn
  2. ビジュアライザをビルド: cd layer4_visualizer/Visualizer && npm run build
  3. プロジェクトルートで: python -m layer4_visualizer.server  （デフォルト http://localhost:8000）
  4. ブラウザで http://localhost:8000 を開く
  5. 「リアルタイム」→ 接続 → ゲーム開始

開発時は Visualizer を npm run dev で別ポートで起動し、
接続先を http://localhost:8000 にするとリアルタイム表示できる。
"""

import asyncio
import os
import sys
import threading
from pathlib import Path

# プロジェクトルートを path に追加（layer4_visualizer/server.py から実行する場合）
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from layer1_engine import PLAYER_NAMES


class BroadcastingList(list):
    """append 時にコールバックを呼ぶリスト。ゲームの _ev() で使う。"""

    def __init__(self, on_append=None):
        super().__init__()
        self._on_append = on_append or (lambda _: None)

    def append(self, item):
        super().append(item)
        self._on_append(item)


<<<<<<< HEAD
def run_game_thread(mode: str, human: int | None, llm_backend: str, on_event):
    """別スレッドでゲームを実行し、各イベントを on_event(ev) で渡す。llm_backend は 'ollama' または 'openai'。"""
=======
def run_game_thread(preset_id: str, human: int | None, llm_backend: str, ollama_model: str, on_event):
    """別スレッドでゲームを実行し、各イベントを on_event(ev) で渡す。preset_id はプリセットID（onenight, normal 等）。"""
>>>>>>> 4dcd4d0 (onenightモードを削除)
    import importlib
    from layer1_engine import get_preset
    os.environ["LLM_BACKEND"] = (llm_backend or "ollama").lower()
    import layer2_control.agent as agent_module
<<<<<<< HEAD
    importlib.reload(agent_module)  # スレッドごとの llm_backend を反映
=======
    importlib.reload(agent_module)
>>>>>>> 4dcd4d0 (onenightモードを削除)
    import main as main_module
    preset = get_preset(preset_id)
    replay_events = BroadcastingList(on_append=on_event)
    try:
        if preset.single_day:
            main_module.run_onenight(replay_events=replay_events, preset=preset)
        else:
            main_module.run_normal(replay_events=replay_events, human_player_id=human, preset=preset)
    except Exception as e:
        on_event({"type": "error", "message": str(e)})
<<<<<<< HEAD
=======
    finally:
        # リアルタイム実行でも logs/ に JSON を保存する
        if replay_events and len(replay_events) > 0:
            first_ev = replay_events[0]
            if first_ev.get("type") == "game_start":
                log_dir = LOG_DIR
                log_dir.mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                json_filename = f"{timestamp}.json"
                txt_filename = f"{timestamp}.txt"
                json_path = log_dir / json_filename
                roles_from_ev = first_ev.get("player_roles", {})
                player_roles_for_json = {int(k): v for k, v in roles_from_ev.items()}
                try:
                    write_replay_json(str(json_path), preset_id, player_roles_for_json, list(replay_events))
                    txt_path = log_dir / txt_filename
                    data = {
                        "preset": preset_id,
                        "player_roles": {str(k): v for k, v in player_roles_for_json.items()},
                        "player_names": list(PLAYER_NAMES),
                        "events": list(replay_events),
                    }
                    txt_path.write_text(replay_to_text(data), encoding="utf-8")
                    # クライアントが参照できる URL を渡す（存在するログを参照）
                    on_event({
                        "type": "log_saved",
                        "json_url": f"/api/logs/{json_filename}",
                        "txt_url": f"/api/logs/{txt_filename}",
                    })
                except Exception as write_err:
                    on_event({"type": "log_save_error", "message": str(write_err)})
>>>>>>> 4dcd4d0 (onenightモードを削除)


app = FastAPI(title="人狼ゲーム リアルタイムサーバー")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

connections: set[WebSocket] = set()
main_loop: asyncio.AbstractEventLoop | None = None


@app.on_event("startup")
async def startup():
    global main_loop
    main_loop = asyncio.get_running_loop()


async def broadcast_event(ev: dict):
    """1件のイベントを全接続に送信。game_start には player_names を付与。"""
    if ev.get("type") == "game_start":
        ev = {**ev, "player_names": PLAYER_NAMES}
    dead = set()
    for ws in connections:
        try:
            await ws.send_json(ev)
        except Exception:
            dead.add(ws)
    for ws in dead:
        connections.discard(ws)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connections.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connections.discard(websocket)


class StartBody(BaseModel):
    preset: str | None = None  # プリセットID（onenight, normal）。未指定時は mode で互換
    mode: str = "normal"       # 互換用。preset 未指定時: normal→normal, onenight→onenight
    human: int | None = None
    llm_backend: str = "ollama"


@app.post("/api/start")
async def api_start(body: StartBody):
<<<<<<< HEAD
    """ゲームを開始する。body: { "mode": "normal"|"onenight", "human": null|0-7, "llm_backend": "ollama"|"openai" }"""
    mode = body.mode or "normal"
    human = body.human
    llm_backend = (body.llm_backend or "ollama").lower()
    if mode not in ("onenight", "normal"):
        return {"ok": False, "error": "mode must be onenight or normal"}
    if human is not None and (human < 0 or human > 7):
        return {"ok": False, "error": "human must be null or 0-7"}
=======
    """ゲームを開始する。body: { "preset": "onenight"|"normal", "human": null|0-7, "llm_backend", "ollama_model" }"""
    from layer1_engine import get_preset, list_preset_ids
    preset_id = body.preset or ("normal" if (body.mode or "normal") == "normal" else "onenight")
    human = body.human
    llm_backend = (body.llm_backend or "ollama").lower()
    ollama_model = (body.ollama_model or "qwen2.5:7b").strip()
    if preset_id not in list_preset_ids():
        return {"ok": False, "error": "preset must be one of: " + ", ".join(list_preset_ids())}
    preset = get_preset(preset_id)
    if human is not None and (human < 0 or human >= preset.num_players):
        return {"ok": False, "error": "human must be null or 0-{}".format(preset.num_players - 1)}
    if human is not None and preset.single_day:
        return {"ok": False, "error": "human は複数日プリセット（normal）で利用してください"}
>>>>>>> 4dcd4d0 (onenightモードを削除)
    if llm_backend not in ("ollama", "openai"):
        return {"ok": False, "error": "llm_backend must be ollama or openai"}

    def on_event(ev: dict):
        if main_loop is None:
            return
        asyncio.run_coroutine_threadsafe(broadcast_event(ev), main_loop)

    thread = threading.Thread(
        target=run_game_thread,
<<<<<<< HEAD
        args=(mode, human, llm_backend, on_event),
=======
        args=(preset_id, human, llm_backend, ollama_model, on_event),
>>>>>>> 4dcd4d0 (onenightモードを削除)
        daemon=True,
    )
    thread.start()
    return {"ok": True, "message": "ゲームを開始しました"}


# 静的ファイル: layer4_visualizer/Visualizer をビルドした dist を配信
DIST = Path(__file__).resolve().parent / "Visualizer" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/")
    async def index():
        return FileResponse(DIST / "index.html")

    @app.get("/index.html")
    async def index_html():
        return FileResponse(DIST / "index.html")
else:
    @app.get("/")
    async def index():
        return {
            "message": "Visualizer をビルドしてください: cd layer4_visualizer/Visualizer && npm run build",
            "api": {"ws": "/ws", "start": "POST /api/start"},
        }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
