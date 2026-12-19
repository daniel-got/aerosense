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

# Opsional: Notifikasi Telegram Bot (tetap masuk walau web ditutup)
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_CHAT_ID=your_telegram_chat_id

# Opsional: VAPID key permanen untuk Web Push (otomatis dibuat jika dikosongkan)
VAPID_PUBLIC_KEY=
VAPID_PRIVATE_KEY=
VAPID_SUBJECT=mailto:aerosense@kampus.local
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

## Skenario Demonstrasi

Berikut alur demonstrasi utama yang dapat dijalankan untuk menguji seluruh komponen sistem secara end-to-end:

1. **Pemantauan Real-Time & Rekomendasi Kontekstual**
   - Jalankan broker MQTT, backend, simulator (`python simulator.py`), dan/atau ESP32 fisik, lalu buka dashboard.
   - Ubah dropdown **Lokasi** (misalnya dari *Area Kantin & GKU* ke *Parkiran Gedung Kuliah* atau *Alat fisik*) dan **Profil** (*Mahasiswa Umum*, *Sensitif Pernapasan / Asma*, *Pengendara Motor*).
   - **Hasil yang diharapkan:** Dashboard otomatis memilih stasiun terdekat, menampilkan grafik telemetri serta prediksi 30 menit ke depan, dan memperbarui saran tindakan dari Gemini AI (atau *Offline Fallback* jika tanpa API key) sesuai profil pengguna.

2. **Deteksi Lonjakan Polusi, Adaptive Sampling, & Aktuator LED**
   - Pada node fisik (`node1`), lakukan kalibrasi udara bersih dengan mengetik `CAL` di Serial Monitor, lalu paparkan gas (misalnya gas korek api) ke sensor MQ-135.
   - **Hasil yang diharapkan:** Nilai Proxy ISPU naik ke kategori `TIDAK SEHAT` / `SANGAT TIDAK SEHAT`, backend mengirim pesan MQTT ke `aerosense_kampus_01/config/node1` untuk mempercepat interval sampling dari **30 detik menjadi 5 detik**, dan LED pada ESP32 berpindah dari **Hijau ke Merah**. Saat udara kembali bersih, status, LED, dan interval kembali normal.

3. **Ketahanan Gangguan Jaringan (*Store-and-Forward*)**
   - Ketik `OFF` di Serial Monitor ESP32 untuk mensimulasikan koneksi Wi-Fi/MQTT terputus, tunggu beberapa siklus pembacaan, lalu ketik `ON`.
   - **Hasil yang diharapkan:** Selama luring, paket disimpan di *ring buffer* lokal ESP32 (`[BUFFER]`). Saat daring kembali, seluruh data tertunda otomatis dikirim ulang (`[FLUSH]`) dengan penanda `buffered: true` sehingga tidak ada data yang hilang.

4. **Deteksi & Pemblokiran Anomali Sensor**
   - **Lapis 1 (Sanity Check Fisik):** Ketik `ERR` di Serial Monitor ESP32 untuk menginjeksi nilai di luar batas fisik (`ispu_index = 1500`, `temperature = -999`).
   - **Lapis 2 (River HalfSpaceTrees):** Jalankan `python simulator.py --anomaly` untuk menginjeksi lonjakan ekstrem (`ispu_index = 950`).
   - **Hasil yang diharapkan:** Kedua paket anomali ditolak sebelum masuk ke database/grafik dan langsung tercatat pada panel **Log Anomali** di dashboard.

## Keterbatasan Sistem & Simulasi

- **Pendekatan Sensor Fisik (Non-AQMS):** Node fisik (`node1`) menggunakan sensor gas semikonduktor **MQ-135** yang menghasilkan nilai **Proxy ISPU** berbasis perubahan ADC relatif terhadap *baseline* udara bersih (bukan alat ukur standar AQMS yang mengukur parameter PM2.5, PM10, SO₂, CO, O₃, NO₂, dan HC secara terpisah sesuai Permen LHK No. 14 Tahun 2020). Pembacaan juga memerlukan *pre-heating* awal dan kalibrasi (`CAL`) agar stabil.
- **Model Simulasi Node Virtual (`node2`, `node3`):** Simulator menggunakan *random walk* bertahap dalam rentang nilai yang realistis untuk area kampus (suhu tropis, kelembapan, dan fluktuasi Proxy ISPU berbeda antara area parkiran dan kantin). Namun, simulasi ini belum memodelkan pola harian (*diurnal* jam sibuk kuliah vs malam hari), pengaruh arah/kecepatan angin, maupun korelasi spasial antar-node secara fisik.
- **Prediksi Tren Jangka Pendek:** Model *Linear Regression* streaming pada River hanya memproyeksikan tren berdasarkan perubahan (*delta*) jangka pendek dan suhu, sehingga akurasinya terbatas pada perubahan lokal sesaat dan bukan peramalan meteorologi jangka panjang.
