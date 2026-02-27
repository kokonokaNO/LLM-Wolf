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
モジュールはmodules配下  
modules/ollama.pyに基本的なLLM呼び出しが記してある。  

2. 8人人狼の実装  
実装済み  


3. ビジュアライザの実装
logs/{}.jsonを再生するためのビジュアライザを作成する。
Visualizer/README.mdを参照。