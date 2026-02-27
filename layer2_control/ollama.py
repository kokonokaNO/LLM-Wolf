import ollama


def chat(model, messages):
    response = ollama.chat(model=model, messages=messages)
    return response["message"]["content"]
