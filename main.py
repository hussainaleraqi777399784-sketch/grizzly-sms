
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
    payload = data.get("payload") or {}
    params = request.values

    raw = (
        payload.get("message")
        or data.get("msg")
        or params.get("msg")
        or params.get("text")
        or params.get("message")
        or ""
    )

    lines = [line.strip() for line in raw.splitlines() if line.strip()]

    sender = ""
    sim = ""
    message = ""

    if lines:
        match = re.search(
            r'From\s*:\s*([+0-9][0-9\s-]*)',
            lines[0],
            re.IGNORECASE
        )

        if match:
            sender = re.sub(r'[\s-]', '', match.group(1))

            remaining = lines[0][match.end():].strip()
            if remaining:
                lines[0] = remaining
            else:
                lines = lines[1:]

    if lines:
        parts = lines[0].split(maxsplit=1)

        if parts[0].isdigit() and len(parts[0]) >= 10:
            sim = parts[0]
            message = parts[1] if len(parts) > 1 else ""
            message = " ".join([message] + lines[1:]).strip()
        else:
            message = " ".join(lines).strip()

    print("========== NEW SMS ==========", flush=True)
    print("SENDER:", sender, flush=True)
    print("SIM:", sim, flush=True)
    print("MESSAGE:", message, flush=True)
    print("=============================", flush=True)

    return jsonify({
        "status": "success",
        "sender": sender,
        "sim": sim,
        "message": message
    }), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
