

from flask import Flask, request, jsonify
import os

app = Flask(__name__)


@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200


# فحص متغيرات Railway دون إظهار قيمها السرية
@app.route("/check-config", methods=["GET"])
def check_config():

    partner_key = (
        os.environ.get("GRIZZLY_PARTNER_KEY") or ""
    ).strip()

    receiving_phone = (
        os.environ.get("DEFAULT_RECEIVING_PHONE") or ""
    ).strip()

    print("CHECK PARTNER KEY:", bool(partner_key), flush=True)
    print("CHECK RECEIVING PHONE:", bool(receiving_phone), flush=True)

    return jsonify({
        "partner_key_exists": bool(partner_key),
        "receiving_phone_exists": bool(receiving_phone),
        "configuration_ready": bool(partner_key and receiving_phone)
    }), 200


# استقبال الرسائل - وضع الفحص المؤقت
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

    if not sender and not message:
        print("EMPTY REQUEST - IGNORED", flush=True)
        return jsonify({"status": "ignored"}), 200

    print("========== NEW SMS ==========", flush=True)
    print("SENDER:", sender, flush=True)
    print("SIM:", sim, flush=True)
    print("MESSAGE:", message, flush=True)
    print("DIAGNOSTIC MODE - NOT SENT TO GRIZZLY", flush=True)
    print("=============================", flush=True)

    return jsonify({
        "status": "diagnostic_only",
        "message": "Not sent to Grizzly during configuration check"
    }), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
