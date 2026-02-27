# LLM の切り替え方法

ゲームで使う LLM は **環境変数** で切り替えます。

---

## Ollama（ローカル・Llama など）

**デフォルト**です。何も設定しなければ Ollama が使われます。

| 環境変数 | 説明 | 例 |
|----------|------|-----|
| `LLM_BACKEND` | 省略するか `ollama` | `ollama` |
| `OLLAMA_MODEL` | 使うモデル名（省略時: `qwen2.5:7b`） | `llama3.2:latest` / `qwen2.5:7b` |

**PowerShell の例（モデルだけ変更）**
```powershell
$env:OLLAMA_MODEL = "llama3.2:latest"
python main.py
```

**コマンドプロンプトの例**
```cmd
set OLLAMA_MODEL=llama3.2:latest
python main.py
```

---

## OpenAI

OpenAI API を使う場合は、次の 2 つを設定します。

| 環境変数 | 説明 | 必須 |
|----------|------|------|
| `LLM_BACKEND` | `openai` にする | ○ |
| `OPENAI_API_KEY` | API キー（`sk-...`） | ○ |

使用モデルは **gpt-4.1**（コード内で固定）です。

**PowerShell の例**
```powershell
$env:LLM_BACKEND = "openai"
$env:OPENAI_API_KEY = "sk-xxxxxxxx"
python main.py
```

**コマンドプロンプトの例**
```cmd
set LLM_BACKEND=openai
set OPENAI_API_KEY=sk-xxxxxxxx
python main.py
```

---

## 実行時の確認

起動時に **今回使用するモデル: Ollama / qwen2.5:7b** のように表示されます。  
ここでバックエンド名とモデル名を確認できます。
