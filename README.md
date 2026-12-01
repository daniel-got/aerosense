# AeroSense Campus

Sistem pemantauan kualitas udara area kampus berbasis IoT dan Streaming AI. Data sensor dikirim dari node ESP32 (dan simulator virtual) melalui MQTT, diproses dengan perhitungan **Proxy ISPU** (mengacu pada kategori Permen LHK No. 14 Tahun 2020), deteksi anomali & prediksi tren real-time menggunakan **River**, serta rekomendasi kontekstual berbasis **Google Gemini**.

## Struktur Proyek

```text
aerosense-campus/
├── backend/
│   ├── main.py            # Server FastAPI, MQTT subscriber, dan penyimpanan SQLite
│   ├── ai_engine.py       # River streaming ML (anomali & tren) + integrasi Gemini
│   ├── simulator.py       # Simulator node sensor virtual
│   └── requirements.txt   # Dependensi Python
├── firmware/
│   ├── platformio.ini     # Konfigurasi PlatformIO (ESP32)
│   └── src/main.cpp       # Firmware ESP32 (sensor + MQTT publisher)
├── frontend/
│   └── index.html         # Dashboard web (disajikan langsung oleh FastAPI)
├── mosquitto.conf         # Konfigurasi MQTT broker lokal
└── docs/
    └── LOG.md             # Catatan pengembangan
```

## Tech Stack

- **Firmware / IoT**: ESP32 (`esp32dev`), PlatformIO, Arduino Framework, `PubSubClient`, `ArduinoJson`, `DHT sensor library`
- **Message Broker**: Eclipse Mosquitto (MQTT port `1883`)
- **Backend**: Python, FastAPI, Uvicorn, `paho-mqtt`, `python-dotenv`
- **AI / Machine Learning**:
  - `river` — *HalfSpaceTrees* (deteksi anomali streaming) & *LinearRegression* (prediksi tren 30 menit)
  - `google-genai` — Rekomendasi kontekstual kualitas udara berbasis Gemini
- **Database**: SQLite (`backend/aerosense.db`, dibuat otomatis saat backend berjalan)
- **Frontend**: HTML/JS, Tailwind CSS (CDN), Leaflet.js (peta node), Chart.js (grafik telemetri)

## Prasyarat

- Python 3.10+
- [Eclipse Mosquitto](https://mosquitto.org/) (MQTT Broker)
- [PlatformIO](https://platformio.org/) (CLI atau ekstensi VS Code) — jika ingin mem-flash ESP32 fisik
- Gemini API Key (opsional, untuk rekomendasi AI kontekstual)

## Setup & Menjalankan Proyek

### 1. Konfigurasi Environment Variable

Buat file `backend/.env` (file ini diabaikan oleh `.gitignore` agar kredensial tetap aman di lokal):

```env
MQTT_BROKER=127.0.0.1
MQTT_PORT=1883
MQTT_TOPIC_PREFIX=aerosense_kampus_01
GEMINI_API_KEY=your_gemini_api_key_here
```

### 2. Jalankan MQTT Broker

Dari folder root proyek:

```bash
mosquitto -c mosquitto.conf -v
```

### 3. Setup & Jalankan Backend

Buka terminal baru, masuk ke folder `backend/`, buat virtual environment, install dependensi, lalu jalankan server:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 4. Jalankan Simulator (Opsional)

Untuk mengirim data telemetri dari node virtual (`node2`, `node3`) tanpa menunggu perangkat fisik:

```bash
cd backend
source .venv/bin/activate
python simulator.py
```

### 5. Build & Upload Firmware ESP32 (Opsional)

Sesuaikan konfigurasi Wi-Fi dan IP broker MQTT pada `firmware/src/main.cpp`, lalu build & upload menggunakan PlatformIO:

```bash
cd firmware
pio run --target upload
pio device monitor
```

### 6. Akses Dashboard

Buka browser dan akses:

```text
http://localhost:8000
```
