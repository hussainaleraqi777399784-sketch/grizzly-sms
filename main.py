

from flask import Flask, request, jsonify
import os

app = Flask(__name__)

@app.route("/", methods=["GET"])
def home():
    return "SMS Server is Running", 200

@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    data = request.get_json(silent=True) or {}

    print("========== NEW SMS ==========", flush=True)
    print("METHOD:", request.method, flush=True)
    print("RAW DATA:", request.get_data(as_text=True), flush=True)
    print("JSON DATA:", data, flush=True)
    print("FORM DATA:", dict(request.values), flush=True)
    print("=============================", flush=True)

    return jsonify({
        "status": "success"
    }), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
