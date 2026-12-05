
import os
import time
import sqlite3
import threading
import requests

from flask import Flask, request, jsonify

app = Flask(__name__)

# =========================================================
# RAILWAY ENVIRONMENT VARIABLES
# =========================================================

PARTNER_KEY = os.getenv("GRIZZLY_PARTNER_KEY", "").strip()
GRIZZLY_API_KEY = os.getenv("GRIZZLY_API_KEY", "").strip()
RECEIVING_PHONE = (
    os.getenv("DEFAULT_RECEIVING_PHONE", "").strip().lstrip("+")
)

SIM_COUNTRY_CODE = int(os.getenv("SIM_COUNTRY_CODE", "30"))

# =========================================================
# GRIZZLY SETTINGS
# =========================================================

GRIZZLY_SMS_URL = "https://api.grizzlysms.com/agent/api/sms"
GRIZZLY_SERVICES_URL = "https://grizzlysms.com/stubs/handler_api.php"

# First test: Telegram only
TEST_SERVICE = "tg"

DATABASE_PATH = os.getenv("DATABASE_PATH", "grizzly_state.db")
SERVICE_CACHE_SECONDS = 300

HTTP = requests.Session()
HTTP.headers.update({
    "User-Agent": "GrizzlySMS-Partner/1.0",
    "Accept": "application/json",
})

state_lock = threading.RLock()
service_cache = {"time": 0, "codes": []}


# =========================================================
# DATABASE
# =========================================================

def db_connect():
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activation (
                id INTEGER PRIMARY KEY,
                activation_id INTEGER UNIQUE NOT NULL,
                phone TEXT NOT NULL,
                country INTEGER NOT NULL,
                service TEXT NOT NULL,
                operator TEXT NOT NULL,
                sum_value REAL,
                state TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                finish_status INTEGER
            )
        """)
        conn.commit()


# =========================================================
# GENERAL HELPERS
# =========================================================

def json_response(data, http_status=200):
    return jsonify(data), http_status


def request_data():
    data = request.get_json(silent=True)

    if isinstance(data, dict):
        return data

    if request.form:
        return request.form.to_dict()

    if request.args:
        return request.args.to_dict()

    return {}


def supplied_key(data):
    return str(
        data.get("key") or data.get("KEY") or ""
    ).strip()


def valid_partner_key(data):
    return bool(PARTNER_KEY) and supplied_key(data) == PARTNER_KEY


def active_activation():
    with db_connect() as conn:
        row = conn.execute("""
            SELECT *
            FROM activation
            WHERE state = 'active'
            ORDER BY id DESC
            LIMIT 1
        """).fetchone()

        return dict(row) if row else None


# =========================================================
# LOAD GRIZZLY SERVICE CODES
# =========================================================

def get_service_codes(force=False):

    now = time.time()

    if (
        not force
        and service_cache["codes"]
        and now - service_cache["time"] < SERVICE_CACHE_SECONDS
    ):
        return service_cache["codes"]

    if not GRIZZLY_API_KEY:
        raise RuntimeError("Missing GRIZZLY_API_KEY")

    response = HTTP.get(
        GRIZZLY_SERVICES_URL,
        params={
            "api_key": GRIZZLY_API_KEY,
            "action": "getServicesList",
        },
        timeout=20,
    )

    response.raise_for_status()

    result = response.json()

    if not isinstance(result, dict):
        raise RuntimeError("Invalid service-list response")

    if result.get("status") != "success":
        raise RuntimeError("Grizzly service-list request failed")

    services = result.get("services")

    if not isinstance(services, list):
        raise RuntimeError("Missing services list")

    codes = []

    for item in services:
        if isinstance(item, dict):
            code = str(item.get("code") or "").strip()

            if code and code not in codes:
                codes.append(code)

    if TEST_SERVICE not in codes:
        raise RuntimeError("Telegram service code tg not found")

    service_cache["codes"] = codes
    service_cache["time"] = now

    print("SERVICE CODES LOADED:", len(codes), flush=True)
    print("TEST SERVICE AVAILABLE: tg", flush=True)

    return codes


# =========================================================
# GET_SERVICES
# =========================================================

def handle_get_services(data):

    if not valid_partner_key(data):
        print("GET_SERVICES: INVALID PARTNER KEY", flush=True)

        return json_response({
            "status": "ERROR",
            "error": "Invalid partner key"
        })

    try:
        codes = get_service_codes()

    except Exception as exc:
        print("GET_SERVICES ERROR:", str(exc), flush=True)

        return json_response({
            "status": "ERROR",
            "error": "Could not load service codes"
        })

    if TEST_SERVICE not in codes:
        return json_response({
            "status": "ERROR",
            "error": "Telegram service unavailable"
        })

    current = active_activation()

    available_count = 0 if current else 1

    print(
        "GET_SERVICES RESPONSE:",
        "COUNTRY:", SIM_COUNTRY_CODE,
        "SERVICE: tg",
        "AVAILABLE:", available_count,
        flush=True
    )

    return json_response({
        "status": "SUCCESS",
        "countryList": [
            {
                "country": SIM_COUNTRY_CODE,
                "operatorMap": {
                    "any": {
                        "tg": available_count
                    }
                }
            }
        ]
    })


# =========================================================
# GET_NUMBER
# =========================================================

def handle_get_number(data):

    if not valid_partner_key(data):
        print("GET_NUMBER: INVALID PARTNER KEY", flush=True)

        return json_response({
            "status": "ERROR",
            "error": "Invalid partner key"
        })

    if not RECEIVING_PHONE or not RECEIVING_PHONE.isdigit():
        print("GET_NUMBER: INVALID RECEIVING PHONE", flush=True)

        return json_response({
            "status": "ERROR",
            "error": "Receiving phone is not configured"
        })

    try:
        country = int(data.get("country", SIM_COUNTRY_CODE))
    except (TypeError, ValueError):
        return json_response({
            "status": "ERROR",
            "error": "Invalid country"
        })

    service = str(data.get("service") or "").strip()
    operator = str(data.get("operator") or "any").strip() or "any"

    if country != SIM_COUNTRY_CODE:
        print("GET_NUMBER: COUNTRY NOT AVAILABLE", country, flush=True)
        return json_response({"status": "NO_NUMBERS"})

    if service != TEST_SERVICE:
        print("GET_NUMBER: SERVICE NOT AVAILABLE", service, flush=True)
        return json_response({"status": "NO_NUMBERS"})

    if operator != "any":
        print("GET_NUMBER: OPERATOR NOT AVAILABLE", operator, flush=True)
        return json_response({"status": "NO_NUMBERS"})

    try:
        codes = get_service_codes()

        if TEST_SERVICE not in codes:
            return json_response({"status": "NO_NUMBERS"})

    except Exception as exc:
        print("GET_NUMBER SERVICE ERROR:", str(exc), flush=True)

        return json_response({
            "status": "ERROR",
            "error": "Service list unavailable"
        })

    # Check excluded phone prefixes
    exception_prefixes = data.get("exceptionPhoneSet") or []

    if isinstance(exception_prefixes, list):
        for prefix in exception_prefixes:
            prefix = str(prefix).strip()

            if prefix and RECEIVING_PHONE.startswith(prefix):
                print("GET_NUMBER: PHONE EXCLUDED", flush=True)
                return json_response({"status": "NO_NUMBERS"})

    sum_value = data.get("sum")

    try:
        sum_value = (
            float(sum_value)
            if sum_value not in (None, "")
            else None
        )
    except (TypeError, ValueError):
        return json_response({
            "status": "ERROR",
            "error": "Invalid sum"
        })

    with state_lock:

        conn = db_connect()

        try:
            existing = conn.execute("""
                SELECT activation_id
                FROM activation
                WHERE state = 'active'
                LIMIT 1
            """).fetchone()

            if existing:
                print("GET_NUMBER: SIM ALREADY RESERVED", flush=True)
                return json_response({"status": "NO_NUMBERS"})

            activation_id = int(time.time_ns())

            conn.execute("""
                INSERT INTO activation
                (
                    activation_id,
                    phone,
                    country,
                    service,
                    operator,
                    sum_value,
                    state,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'active', ?)
            """, (
                activation_id,
                RECEIVING_PHONE,
                country,
                service,
                operator,
                sum_value,
                int(time.time())
            ))

            conn.commit()

            print("================================", flush=True)
            print("ACTIVATION RESERVED", flush=True)
            print("ACTIVATION ID:", activation_id, flush=True)
            print("SERVICE:", service, flush=True)
            print("COUNTRY:", country, flush=True)
            print("================================", flush=True)

            return json_response({
                "status": "SUCCESS",
                "number": int(RECEIVING_PHONE),
                "activationId": activation_id,
                "flashcall": False,
                "voice": False,
                "canGetAnotherSms": False
            })

        except Exception as exc:
            conn.rollback()

            print("GET_NUMBER ERROR:", str(exc), flush=True)

            return json_response({
                "status": "ERROR",
                "error": "Could not reserve SIM"
            })

        finally:
            conn.close()


# =========================================================
# FINISH_ACTIVATION
# =========================================================

def handle_finish_activation(data):

    if not valid_partner_key(data):
        return json_response({
            "status": "ERROR",
            "error": "Invalid partner key"
        })

    try:
        activation_id = int(data.get("activationId"))
        finish_status = int(data.get("status"))

    except (TypeError, ValueError):
        return json_response({
            "status": "ERROR",
            "error": "Invalid activationId or status"
        })

    if finish_status not in (1, 3, 4, 5):
        return json_response({
            "status": "ERROR",
            "error": "Unsupported activation status"
        })

    with state_lock:

        conn = db_connect()

        try:
            row = conn.execute("""
                SELECT activation_id
                FROM activation
                WHERE activation_id = ?
            """, (activation_id,)).fetchone()

            if not row:
                print(
                    "FINISH_ACTIVATION: UNKNOWN ID",
                    activation_id,
                    flush=True
                )

                return json_response({
                    "status": "ERROR",
                    "error": "Activation not found"
                })

            conn.execute("""
                UPDATE activation
                SET state = 'finished',
                    finish_status = ?
                WHERE activation_id = ?
            """, (finish_status, activation_id))

            conn.commit()

            print("================================", flush=True)
            print("ACTIVATION FINISHED", flush=True)
            print("ACTIVATION ID:", activation_id, flush=True)
            print("FINISH STATUS:", finish_status, flush=True)
            print("================================", flush=True)

            return json_response({"status": "SUCCESS"})

        except Exception as exc:
            conn.rollback()

            print("FINISH_ACTIVATION ERROR:", str(exc), flush=True)

            return json_response({
                "status": "ERROR",
                "error": "Could not finish activation"
            })

        finally:
            conn.close()


# =========================================================
# PARTNER REQUEST DISPATCH
# =========================================================

def partner_dispatch(data):

    action = str(data.get("action") or "").strip().upper()

    # Never print the API key or the complete request body.
    print("================================", flush=True)
    print("GRIZZLY REQUEST RECEIVED", flush=True)
    print("ACTION:", action or "MISSING", flush=True)
    print("METHOD:", request.method, flush=True)
    print("CONTENT TYPE:", request.content_type, flush=True)
    print("================================", flush=True)

    if action == "GET_SERVICES":
        return handle_get_services(data)

    if action == "GET_NUMBER":
        return handle_get_number(data)

    if action == "FINISH_ACTIVATION":
        return handle_finish_activation(data)

    print("UNKNOWN GRIZZLY ACTION:", action, flush=True)

    return json_response({
        "status": "ERROR",
        "error": "Unknown action"
    })


# =========================================================
# PARTNER URL
# =========================================================

@app.route("/", methods=["GET", "POST"])
def home():

    if request.method == "POST":
        data = request_data()

        return partner_dispatch(data)

    return "Grizzly Partner Server is Running", 200


# =========================================================
# ANDROID SMS WEBHOOK
# =========================================================

@app.route("/webhook", methods=["GET", "POST"])
def webhook():

    data = request_data()

    payload = (
        data.get("payload")
        if isinstance(data.get("payload"), dict)
        else {}
    )

    sender = str(
        data.get("from")
        or payload.get("from")
        or data.get("sender")
        or payload.get("sender")
        or ""
    ).strip()

    message = str(
        data.get("text")
        or payload.get("text")
        or data.get("message")
        or payload.get("message")
        or ""
    ).strip()

    received_stamp = (
        data.get("receivedStamp")
        or payload.get("receivedStamp")
    )

    if not sender and not message:
        print("EMPTY SMS REQUEST - IGNORED", flush=True)

        return json_response({"status": "ignored"})

    if not sender or not message:
        print("INCOMPLETE SMS - NOT FORWARDED", flush=True)

        return json_response({"status": "incomplete"})

    if not PARTNER_KEY or not RECEIVING_PHONE:
        print("SMS CONFIGURATION ERROR", flush=True)

        return json_response({
            "status": "configuration_error"
        }, 500)

    try:
        try:
            sms_id = int(received_stamp) if received_stamp else int(
                time.time() * 1000
            )
        except (TypeError, ValueError):
            sms_id = int(time.time() * 1000)

        grizzly_data = {
            "action": "PUSH_SMS",
            "key": PARTNER_KEY,
            "smsId": sms_id,
            "phone": int(RECEIVING_PHONE),
            "phoneFrom": sender,
            "text": message
        }

        print("========== NEW SMS ==========", flush=True)
        print("SENDER:", sender, flush=True)
        print("RECEIVING PHONE:", RECEIVING_PHONE, flush=True)
        print("MESSAGE:", message, flush=True)

        response = HTTP.post(
            GRIZZLY_SMS_URL,
            json=grizzly_data,
            headers={
                "Content-Type": "application/json; charset=utf-8"
            },
            timeout=20
        )

        print(
            "GRIZZLY PUSH_SMS HTTP:",
            response.status_code,
            flush=True
        )

        print(
            "GRIZZLY PUSH_SMS RESPONSE:",
            response.text[:500],
            flush=True
        )

        try:
            result = response.json()
        except ValueError:
            result = {}

        if response.ok and result.get("status") == "SUCCESS":
            print("GRIZZLY DELIVERY: SUCCESS", flush=True)

            return json_response({"status": "success"})

        return json_response({
            "status": "grizzly_error",
            "http_status": response.status_code,
            "response": result or response.text[:500]
        }, 502)

    except Exception as exc:
        print("WEBHOOK ERROR:", str(exc), flush=True)

        return json_response({
            "status": "error"
        }, 500)


# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/health", methods=["GET"])
def health():

    return json_response({
        "status": "ok",
        "partner_key_exists": bool(PARTNER_KEY),
        "grizzly_api_key_exists": bool(GRIZZLY_API_KEY),
        "receiving_phone_exists": bool(RECEIVING_PHONE),
        "country_code": SIM_COUNTRY_CODE,
        "test_service": TEST_SERVICE
    })


# =========================================================
# START
# =========================================================

init_db()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)
