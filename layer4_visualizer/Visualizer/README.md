# ビジュアライザ

## 仕様
main.pyにて出力されたjsonログをもとに、ゲームを再生する。  
React(Vite)で実装  

### ファイル選択  
ブラウザを開くとファイル選択を求められる。
構造化jsonを選択。  

### 再生
ログをもとにゲームを再生。  
再生はチャット形式で行われる。  
ユーザが次にボタンを押すことで次の会話が出力される。  
スクロールでさかのぼることもできる。  

### UI
画面UIをVisualizer/UI_Image/main.pngに記す。  
キャラクタ画像は役職に応じて `Visualizer/assets/sprites/` のファイルを表示する（villager.png, werewolf.png, seer.png, hunter.png, madman.png, medium.png）。開発時は `src/assets/sprites/` にコピーして利用する。  
死んだキャラクタは灰色になる。

### 起動
```bash
cd layer4_visualizer/Visualizer && npm install && npm run dev
```
ブラウザで http://localhost:5173 を開き、logs/*.json を選択して再生する。

リアルタイム配信サーバーはプロジェクトルートで `python -m layer4_visualizer.server` で起動する。
