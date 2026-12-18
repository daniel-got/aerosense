import json
import os
import random
import sys
import time
import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()

BROKER = os.getenv("MQTT_BROKER", "127.0.0.1").strip()
PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = f"{os.getenv('MQTT_TOPIC_PREFIX', 'aerosense_kampus_01').strip()}/telemetry"

print(f"[SIMULATOR] Menghubungkan ke {BROKER}:{PORT}...")
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, PORT, 60)
client.loop_start()


def kirim_anomali_demo():
    """Injeksi lonjakan Proxy ISPU ekstrem (950) untuk menguji Lapis 2 River AI."""
    paket_rusak = {
        "node_id": "node1",
        "ispu_index": 950.0,
        "temperature": 29.0,
        "humidity": 65.0,
        "uptime_sec": 999,
        "buffered": False,
    }
    info = client.publish(TOPIC, json.dumps(paket_rusak))
    info.wait_for_publish()
    print(
        f"[DEMO] Anomali ekstrem (Proxy ISPU 950) dikirim ke node1 pada topik '{TOPIC}'!"
    )


if len(sys.argv) > 1 and sys.argv[1] == "--anomaly":
    kirim_anomali_demo()
    client.loop_stop()
    client.disconnect()
    sys.exit(0)

print(f"[SIMULATOR] Aktif pada topik '{TOPIC}'. Tekan Ctrl+C untuk berhenti.")
nodes_state = {
    # Area Parkiran: fluktuasi SEDANG -> SANGAT TIDAK SEHAT
    "node2": {"ispu": 115.0, "temp": 30.8, "hum": 63.0, "ispu_range": (65.0, 260.0), "ispu_step": (-10, 14)},
    # Area Kantin: fluktuasi BAIK -> SEDANG
    "node3": {"ispu": 42.0, "temp": 29.4, "hum": 67.5, "ispu_range": (20.0, 85.0), "ispu_step": (-4, 5)},
}

try:
    while True:
        for nid, st in nodes_state.items():
            lo, hi = st["ispu_range"]
            step_lo, step_hi = st["ispu_step"]
            st["ispu"] = max(lo, min(hi, st["ispu"] + random.uniform(step_lo, step_hi)))
            st["temp"] = max(28.0, min(33.0, st["temp"] + random.uniform(-0.3, 0.3)))
            st["hum"] = max(55.0, min(75.0, st["hum"] + random.uniform(-1.0, 1.0)))

            payload = {
                "node_id": nid,
                "ispu_index": round(st["ispu"], 1),
                "temperature": round(st["temp"], 1),
                "humidity": round(st["hum"], 1),
                "uptime_sec": int(time.time()),
                "buffered": False,
            }
            client.publish(TOPIC, json.dumps(payload))
            print(
                f"[SIM] {nid} -> Proxy ISPU: {payload['ispu_index']} | T: {payload['temperature']}C | H: {payload['humidity']}%"
            )

        time.sleep(5)
except KeyboardInterrupt:
    client.loop_stop()
    client.disconnect()
