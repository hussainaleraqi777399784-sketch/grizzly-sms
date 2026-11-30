
from flask import Flask, request, jsonify
import os
import time
import requests

app = Flask(__name__)

GRIZZLY_URL = "https://api.grizzlysms.com/agent/api/sms"

@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200


@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    data = request.get_json(silent=True) or {}
    payload = data.get("payload") or {}

    sender = str(
        data.get("from")
        or payload.get("from")
        or data.get("sender")
        or ""
    ).strip()

    message = str(
        data.get("text")
        or payload.get("text")
        or data.get("message")
        or ""
    ).strip()

    sim = str(
        data.get("sim")
        or payload.get("sim")
        or ""
    ).strip()

    received_stamp = (
        data.get("receivedStamp")
        or payload.get("receivedStamp")
    )

    if not sender and not message:
        print("EMPTY REQUEST - IGNORED", flush=True)
        return jsonify({"status": "ignored"}), 200

    if not sender or not message:
        print("INCOMPLETE SMS - NOT FORWARDED", flush=True)
        return jsonify({"status": "incomplete"}), 200

    partner_key = os.environ.get("GRIZZLY_PARTNER_KEY")
    receiving_phone = os.environ.get("DEFAULT_RECEIVING_PHONE")

    if not partner_key or not receiving_phone:
        print("ERROR: Missing Railway variables", flush=True)
        return jsonify({"status": "configuration_error"}), 500

    try:
        phone = int(receiving_phone.lstrip("+"))

        if received_stamp:
            sms_id = int(received_stamp)
        else:
            sms_id = int(time.time() * 1000)

        grizzly_data = {
            "action": "PUSH_SMS",
            "key": partner_key,
            "smsId": sms_id,
            "phone": phone,
            "phoneFrom": sender,
            "text": message
        }

        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "GrizzlySMS-Partner/1.0"
        }

        print("========== NEW SMS ==========", flush=True)
        print("SENDER:", sender, flush=True)
        print("SIM:", sim, flush=True)
        print("RECEIVING PHONE:", phone, flush=True)
        print("MESSAGE:", message, flush=True)

        response = requests.post(
            GRIZZLY_URL,
            json=grizzly_data,
            headers=headers,
            timeout=20
        )

        print("GRIZZLY HTTP:", response.status_code, flush=True)
        print("GRIZZLY RESPONSE:", response.text, flush=True)

        result = response.json()

        if response.ok and result.get("status") == "SUCCESS":
            print("GRIZZLY DELIVERY: SUCCESS", flush=True)
            return jsonify({"status": "success"}), 200

        print("GRIZZLY DELIVERY: FAILED", flush=True)
        return jsonify({
            "status": "grizzly_error",
            "response": result
        }), 502

    except Exception as error:
        print("ERROR:", str(error), flush=True)
        return jsonify({"status": "error"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
