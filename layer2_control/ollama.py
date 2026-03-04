import ollama


def chat(model, messages):
    kwargs = {"model": model, "messages": messages}
    if model and "qwen3.5" in model.lower():
        kwargs["think"] = False
    response = ollama.chat(**kwargs)
    return response["message"]["content"]
