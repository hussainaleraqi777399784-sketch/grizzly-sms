
from flask import Flask, request, jsonify
import os
import time
import hashlib
import threading
import requests

app = Flask(__name__)

GRIZZLY_URL = "https://api.grizzlysms.com/agent/api/sms"

# سجل مؤقت لمنع تكرار الرسائل أثناء تشغيل السيرفر
processed_messages = {}
processing_messages = set()
message_lock = threading.Lock()


@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200


# فحص متغيرات Railway
@app.route("/check-config", methods=["GET"])
def check_config():

    partner_key = (
        os.environ.get("GRIZZLY_PARTNER_KEY") or ""
    ).strip()

    receiving_phone = (
        os.environ.get("DEFAULT_RECEIVING_PHONE") or ""
    ).strip()

    return jsonify({
        "partner_key_exists": bool(partner_key),
        "receiving_phone_exists": bool(receiving_phone),
        "configuration_ready": bool(
            partner_key and receiving_phone
        )
    }), 200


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

    received_stamp = (
        data.get("receivedStamp")
        or payload.get("receivedStamp")
    )

    sender = str(sender).strip()
    message = str(message).strip()

    # تجاهل الطلبات الفارغة
    if not sender or not message:
        print("EMPTY REQUEST - IGNORED", flush=True)
        return jsonify({"status": "ignored"}), 200

    partner_key = (
        os.environ.get("GRIZZLY_PARTNER_KEY") or ""
    ).strip()

    receiving_phone = (
        os.environ.get("DEFAULT_RECEIVING_PHONE") or ""
    ).strip()

    if not partner_key or not receiving_phone:
        print("ERROR: Missing Railway environment variable", flush=True)
        return jsonify({"status": "configuration_error"}), 500

    try:
        phone = int(receiving_phone)

        # إنشاء رقم ثابت للرسالة اعتماداً على وقت استقبالها
        if received_stamp:
            try:
                sms_id = int(received_stamp)
            except (ValueError, TypeError):
                sms_id = int(time.time() * 1000)
        else:
            sms_id = int(time.time() * 1000)

        # مفتاح لمنع إعادة معالجة الرسالة نفسها
        if received_stamp:
            event_id = str(received_stamp)
        else:
            raw_id = sender + "|" + message
            event_id = hashlib.sha256(
                raw_id.encode("utf-8")
            ).hexdigest()

        with message_lock:

            # تنظيف السجلات القديمة بعد 24 ساعة
            now = time.time()

            for old_id in list(processed_messages):
                if now - processed_messages[old_id] > 86400:
                    del processed_messages[old_id]

            # الرسالة سبق إرسالها بنجاح
            if event_id in processed_messages:
                print("DUPLICATE SMS - IGNORED", flush=True)
                return jsonify({
                    "status": "duplicate_ignored"
                }), 200

            # الرسالة قيد المعالجة
            if event_id in processing_messages:
                print("SMS ALREADY PROCESSING", flush=True)
                return jsonify({
                    "status": "already_processing"
                }), 200

            processing_messages.add(event_id)

        print("========== NEW SMS ==========", flush=True)
        print("SENDER:", sender, flush=True)
        print("SIM:", sim, flush=True)
        print("MESSAGE:", message, flush=True)

        grizzly_data = {
            "action": "PUSH_SMS",
            "key": partner_key,
            "smsId": sms_id,
            "phone": phone,
            "phoneFrom": sender,
            "text": message
        }

        headers = {
            "User-Agent": "GrizzlySMS-Partner/1.0"
        }

        try:
            response = requests.post(
                GRIZZLY_URL,
                json=grizzly_data,
                headers=headers,
                timeout=20
            )

            print(
                "GRIZZLY HTTP:",
                response.status_code,
                flush=True
            )

            try:
                result = response.json()
            except ValueError:
                result = {"response": response.text}

            print(
                "GRIZZLY RESPONSE:",
                result,
                flush=True
            )

            if response.ok and result.get("status") == "SUCCESS":

                with message_lock:
                    processed_messages[event_id] = time.time()

                print(
                    "GRIZZLY DELIVERY: SUCCESS",
                    flush=True
                )

                return jsonify({
                    "status": "success"
                }), 200

            print(
                "GRIZZLY DELIVERY: FAILED",
                flush=True
            )

            return jsonify({
                "status": "grizzly_error",
                "details": result
            }), 502

        finally:
            with message_lock:
                processing_messages.discard(event_id)

    except Exception as e:

        print("ERROR:", str(e), flush=True)

        return jsonify({
            "status": "error"
        }), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
