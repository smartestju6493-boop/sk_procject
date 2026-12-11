import requests
import json

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5vl:7b"

payload = {
    "model": MODEL_NAME,
    "prompt": "안녕?",
    "stream": False
}

print(f"Testing {MODEL_NAME} on {OLLAMA_URL}...")
try:
    resp = requests.post(OLLAMA_URL, json=payload, timeout=60)
    print("Status:", resp.status_code)
    try:
        print("Response:", resp.json())
    except:
        print("Raw text:", resp.text)
except Exception as e:
    print("Error:", e)
