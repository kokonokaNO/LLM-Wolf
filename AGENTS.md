# プロジェクトの目的
人狼ゲーム研究に向けた、LLMエージェントの実装

# 段階的目標
1. ワンナイト人狼の実装
LLMエージェント4人で行うワンナイト人狼の実装

## ルール
RULES.mdを参照。
LLMエージェントにも参照させること。
RULES_ja.mdは編集者が読む用。RULES.mdと同時に更新すること。

## 実装
pythonで実装。  
メインはmain.py  

### 4層構成
- **layer1_engine/** … ゲームロジック、役職判定、状態管理、プリセット（roles, game, context, player_names, presets）
- **layer2_control/** … LLMオーケストレーター、並列実行、API通信（agent, human_player, ollama, openai_client）
- **layer3_cognition/** … 個別エージェントの記憶（Memory）、MCPサーバー（将来拡張）
- **layer4_visualizer/** … 思考プロセスと発話の可視化UI/ログ（replay_log, server, Visualizer/）

基本的なLLM呼び出しは layer2_control/ollama.py および openai_client.py。  

2. 8人人狼の実装  
実装済み  


3. ビジュアライザの実装
logs/{}.jsonを再生するためのビジュアライザを作成する。
layer4_visualizer/Visualizer/README.md を参照。