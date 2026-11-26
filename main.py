
from flask import Flask, request, jsonify
import os
import re

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200

@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    data = request.get_json(silent=True) or {}
    params = request.values

    raw_message = (
        data.get("msg")
        or (data.get("payload") or {}).get("message")
        or params.get("msg")
        or params.get("text")
        or params.get("message")
        or ""
    )

    sender = ""
    message = raw_message

    match = re.search(
        r'From\s*:\s*([+0-9][0-9\s-]{6,})',
        raw_message,
        re.IGNORECASE
    )

    if match:
        sender = match.group(1).strip()
        message = raw_message[match.end():].strip()

    print("========== NEW SMS ==========", flush=True)
    print("SENDER:", sender, flush=True)
    print("MESSAGE:", message, flush=True)
    print("RAW:", dict(params), flush=True)
    print("=============================", flush=True)

    return jsonify({
        "status": "success",
        "phone": sender,
        "text": message
    }), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
