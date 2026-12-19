import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager

import paho.mqtt.client as mqtt
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from ai_engine import AeroSenseAI
from notifier import AeroSenseNotifier

load_dotenv()

MQTT_BROKER = os.getenv("MQTT_BROKER", "127.0.0.1").strip()
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "").strip()
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "").strip()
MQTT_USE_TLS = os.getenv("MQTT_USE_TLS", "false").strip().lower() == "true"
TOPIC_PREFIX = os.getenv("MQTT_TOPIC_PREFIX", "aerosense_kampus_01").strip()
TOPIC_TEL = f"{TOPIC_PREFIX}/telemetry"

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "aerosense.db")))
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
FRONTEND = FRONTEND_DIR / "index.html"

CAMPUS_NODES = {
    # Lokasi asli untuk testing kampus:
    # "node1": {
    #     "name": "Gerbang Utama (ESP32 Fisik)",
    #     "lat": -5.3582,
    #     "lon": 105.3148,
    #     "type": "Hardware",
    # },
    "node1": {
        "name": "Alat fisik",
        "lat": -5.360289,
        "lon": 105.314175,
        "type": "Hardware",
    },
    "node2": {
        "name": "Parkiran Gedung Kuliah (Simulasi)",
        "lat": -5.3605,
        "lon": 105.3156,
        "type": "Virtual",
    },
    "node3": {
        "name": "Area Kantin & GKU (Simulasi)",
        "lat": -5.3594,
        "lon": 105.3125,
        "type": "Virtual",
    },
}

ai_engine = AeroSenseAI()
notifier = AeroSenseNotifier(DB_PATH)
latest_status: dict[str, dict] = {}
anomaly_logs: list[dict] = []


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                node_id TEXT,
                ispu_index REAL,
                prediksi_30m REAL,
                temperature REAL,
                humidity REAL,
                status TEXT,
                buffered INTEGER
            )
        """)


def save_telemetry(node_id: str, data: dict, buffered: bool):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """INSERT INTO telemetry (timestamp, node_id, ispu_index, prediksi_30m, temperature, humidity, status, buffered)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now().strftime("%H:%M:%S"),
                node_id,
                data["ispu_index"],
                data["prediksi_30m"],
                data["temperature"],
                data["humidity"],
                data["status"],
                1 if buffered else 0,
            ),
        )


mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)


def on_connect(client, userdata, flags, reason_code, properties):
    print(
        f"[MQTT] Terhubung ke {MQTT_BROKER}:{MQTT_PORT} ({reason_code}), subscribe ke {TOPIC_TEL}"
    )
    client.subscribe(TOPIC_TEL)


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        node_id = payload.get("node_id", "node1")
        ispu_index = float(payload.get("ispu_index", -1))
        temp = float(payload.get("temperature", -999))
        hum = float(payload.get("humidity", -999))
        buffered = bool(payload.get("buffered", False))
    except Exception as e:
        print(f"[MQTT] Payload tidak valid: {e}")
        return

    hasil = ai_engine.proses_telemetri(node_id, ispu_index, temp, hum)
    waktu = datetime.now().strftime("%H:%M:%S")

    if not hasil["valid"]:
        log_entry = {
            "time": waktu,
            "node_id": node_id,
            "raw_ispu": ispu_index,
            "reason": hasil["alasan"],
        }
        anomaly_logs.insert(0, log_entry)
        del anomaly_logs[20:]
        print(f"[ANOMALI DIBLOKIR] {node_id} -> {hasil['alasan']}")
        return

    save_telemetry(node_id, hasil, buffered)
    node_meta = CAMPUS_NODES.get(
        node_id, {"name": node_id, "lat": -5.3582, "lon": 105.3148, "type": "Unknown"}
    )

    latest_status[node_id] = {
        **node_meta,
        "node_id": node_id,
        "updated_at": waktu,
        "buffered": buffered,
        **hasil,
    }

    config_msg = json.dumps(
        {"sampling_interval": hasil["sampling_interval"], "status": hasil["status"]}
    )
    client.publish(f"{TOPIC_PREFIX}/config/{node_id}", config_msg)
    notifier.check_and_notify(node_id, node_meta["name"], hasil)


mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        if MQTT_USERNAME:
            mqtt_client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
        if MQTT_USE_TLS:
            mqtt_client.tls_set()
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        mqtt_client.loop_start()
    except Exception as e:
        print(
            f"[PERINGATAN] Broker MQTT gagal terhubung di {MQTT_BROKER}:{MQTT_PORT} ({e})"
        )
    yield
    mqtt_client.loop_stop()
    mqtt_client.disconnect()


app = FastAPI(title="AeroSense Campus API (Proxy ISPU)", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


@app.get("/")
def serve_dashboard():
    return FileResponse(FRONTEND)


@app.get("/sw.js")
def serve_service_worker():
    return FileResponse(
        FRONTEND_DIR / "sw.js", media_type="application/javascript"
    )


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(
        FRONTEND_DIR / "manifest.json", media_type="application/manifest+json"
    )


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscribeRequest(BaseModel):
    endpoint: str
    keys: PushKeys
    node_id: str = ""
    profil: str = "Mahasiswa Umum"


class PushUnsubscribeRequest(BaseModel):
    endpoint: str


@app.get("/api/push/public-key")
def get_push_public_key():
    return {
        "publicKey": notifier.public_key,
        "telegramEnabled": notifier.telegram_enabled,
    }


@app.post("/api/push/subscribe")
def subscribe_push(req: PushSubscribeRequest):
    notifier.save_subscription(
        req.endpoint, req.keys.p256dh, req.keys.auth, req.node_id, req.profil
    )
    return {"ok": True}


@app.post("/api/push/unsubscribe")
def unsubscribe_push(req: PushUnsubscribeRequest):
    notifier.remove_subscription(req.endpoint)
    return {"ok": True}


@app.post("/api/push/test")
def test_push():
    return notifier.send_test()


@app.get("/api/status")
def get_all_status():
    return {"nodes": list(latest_status.values()), "anomalies": anomaly_logs[:10]}


@app.get("/api/history/{node_id}")
def get_history(node_id: str, limit: int = 25):
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            """SELECT timestamp, ispu_index, prediksi_30m, temperature, humidity, status, buffered
               FROM telemetry WHERE node_id = ? ORDER BY id DESC LIMIT ?""",
            (node_id, limit),
        ).fetchall()
    rows.reverse()
    return [
        {
            "timestamp": r[0],
            "ispu_index": r[1],
            "prediksi_30m": r[2],
            "temperature": r[3],
            "humidity": r[4],
            "status": r[5],
            "buffered": bool(r[6]),
        }
        for r in rows
    ]


@app.get("/api/recommendation")
def get_recommendation(
    node_id: str = Query("node1"), profil: str = Query("Mahasiswa Umum")
):
    data = latest_status.get(node_id)
    if not data:
        return {"text": "Menunggu data pertama dari sensor...", "source": "System"}
    teks, sumber = ai_engine.buat_rekomendasi(
        data["name"], profil, data["ispu_index"], data["prediksi_30m"], data["status"]
    )
    return {"text": teks, "source": sumber, "status": data["status"]}
