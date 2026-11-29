
from flask import Flask, request, jsonify
import os
import json

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200


@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    raw_body = request.get_data(
        cache=True,
        as_text=True
    )

    data = request.get_json(silent=True)

    print("\n========== REQUEST RECEIVED ==========", flush=True)

    print("METHOD:", request.method, flush=True)
    print("CONTENT TYPE:", request.content_type, flush=True)

    print("RAW BODY:", repr(raw_body), flush=True)

    print("JSON DATA:", flush=True)
    print(json.dumps(
        data,
        ensure_ascii=False,
        indent=2
    ) if data is not None else "No JSON", flush=True)

    print("FORM DATA:", flush=True)
    print(json.dumps(
        request.form.to_dict(),
        ensure_ascii=False,
        indent=2
    ), flush=True)

    print("QUERY DATA:", flush=True)
    print(json.dumps(
        request.args.to_dict(),
        ensure_ascii=False,
        indent=2
    ), flush=True)

    print("======================================\n", flush=True)

    return jsonify({
        "status": "received"
    }), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
