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
ispu_node2 = 115.0  # Area Parkiran: fluktuasi SEDANG -> SANGAT TIDAK SEHAT
ispu_node3 = 42.0  # Area Kantin: fluktuasi BAIK -> SEDANG

try:
    while True:
        ispu_node2 = max(65.0, min(260.0, ispu_node2 + random.uniform(-10, 14)))
        ispu_node3 = max(20.0, min(85.0, ispu_node3 + random.uniform(-4, 5)))

        for nid, val in [("node2", ispu_node2), ("node3", ispu_node3)]:
            payload = {
                "node_id": nid,
                "ispu_index": round(val, 1),
                "temperature": round(random.uniform(28.5, 32.0), 1),
                "humidity": round(random.uniform(58.0, 72.0), 1),
                "uptime_sec": int(time.time()),
                "buffered": False,
            }
            client.publish(TOPIC, json.dumps(payload))
            print(f"[SIM] {nid} -> Proxy ISPU: {payload['ispu_index']}")

        time.sleep(5)
except KeyboardInterrupt:
    client.loop_stop()
    client.disconnect()
