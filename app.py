import json, os, time, secrets
from pathlib import Path
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

BASE = Path(__file__).parent
USERS_FILE = BASE / "users.json"
HISTORY_FILE = BASE / "history.json"
TOKENS_FILE = BASE / "tokens.json"

LLM_BASE = os.environ.get("LLM_BASE", "https://bansos.gratis/v1")
LLM_KEY = os.environ.get("LLM_KEY", "sk-qlM38HzYmQ8wGRr49s41YI2bedHPdXi1jESoc5gXX1xp1K1W")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-v4.1-flash-1017")

def load(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return default
    return default

def save(path, data):
    path.write_text(json.dumps(data, indent=2))

def users(): return load(USERS_FILE, {})
def history(): return load(HISTORY_FILE, {})
def tokens(): return load(TOKENS_FILE, {})

def auth(token):
    t = tokens()
    if token in t:
        return t[token]["username"]
    return None

@app.route("/")
def root():
    return {"ok": True, "service": "Rohansh AI", "status": "online"}

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    u = data.get("username", "").strip().lower()
    p = str(data.get("pin", "")).strip()
    us = users()
    if u in us and str(us[u]) == p:
        tok = secrets.token_hex(24)
        t = tokens()
        t[tok] = {"username": u, "created": time.time()}
        save(TOKENS_FILE, t)
        return {"ok": True, "token": tok, "username": u}
    return jsonify({"ok": False, "error": "Invalid username or PIN"}), 401

@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    token = data.get("token")
    message = data.get("message", "").strip()
    if not message:
        return jsonify({"ok": False, "error": "Empty message"}), 400
    user = auth(token)
    if not user:
        return jsonify({"ok": False, "error": "Not logged in"}), 401

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": "You are Rohansh AI, a helpful assistant for the Rohansh family. Be friendly, clear, and concise."},
            {"role": "user", "content": message},
        ],
        "max_tokens": 1500,
        "temperature": 0.7,
    }
    try:
        r = requests.post(
            f"{LLM_BASE.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {LLM_KEY}", "Content-Type": "application/json"},
            json=payload,
            timeout=90,
        )
        if r.status_code != 200:
            return jsonify({"ok": False, "error": f"AI error: HTTP {r.status_code}"}), 502
        reply = r.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        return jsonify({"ok": False, "error": f"AI unreachable: {e}"}), 502

    h = history()
    h.setdefault(user, []).append({"role": "user", "content": message, "ts": time.time()})
    h[user].append({"role": "assistant", "content": reply, "ts": time.time()})
    save(HISTORY_FILE, h)
    return {"ok": True, "reply": reply}

@app.route("/history", methods=["GET"])
def get_history():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    user = auth(token)
    if not user:
        return jsonify({"ok": False, "error": "Not logged in"}), 401
    h = history().get(user, [])
    return {"ok": True, "messages": h}

@app.route("/clear", methods=["POST"])
def clear():
    data = request.get_json(force=True)
    user = auth(data.get("token"))
    if not user:
        return jsonify({"ok": False, "error": "Not logged in"}), 401
    h = history()
    h[user] = []
    save(HISTORY_FILE, h)
    return {"ok": True}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
