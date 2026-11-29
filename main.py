

from flask import Flask, request, jsonify
import os

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200


@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    data = request.get_json(silent=True) or {}
    payload = data.get("payload") or {}

    sender = (
        data.get("from")
        or payload.get("from")
        or data.get("sender")
        or ""
    )

    message = (
        data.get("text")
        or payload.get("text")
        or data.get("message")
        or ""
    )

    sim = (
        data.get("sim")
        or payload.get("sim")
        or ""
    )

    # تجاهل الطلبات الفارغة
    if not sender and not message:
        print("EMPTY REQUEST - IGNORED", flush=True)
        return jsonify({"status": "ignored"}), 200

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
