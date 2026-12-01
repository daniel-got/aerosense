import os
import time
import threading
from collections import deque
from dotenv import load_dotenv
from river import anomaly, compose, linear_model, preprocessing
from google import genai
from google.genai import types

load_dotenv()


def klasifikasi_ispu(nilai: float) -> str:
    """Klasifikasi 5 kategori resmi ISPU (Permen LHK No. 14 Tahun 2020)."""
    if nilai > 300:
        return "BERBAHAYA"
    if nilai > 200:
        return "SANGAT TIDAK SEHAT"
    if nilai > 100:
        return "TIDAK SEHAT"
    if nilai > 50:
        return "SEDANG"
    return "BAIK"


class NodeAIState:
    """Menyimpan model streaming River independen per node sensor."""

    def __init__(self):
        self.anomaly_detector = compose.Pipeline(
            preprocessing.MinMaxScaler(),
            anomaly.HalfSpaceTrees(n_trees=15, height=3, window_size=40, seed=42),
        )
        self.trend_predictor = compose.Pipeline(
            preprocessing.StandardScaler(),
            linear_model.LinearRegression(intercept_lr=0.2),
        )
        self.riwayat_ispu = deque(maxlen=15)
        self.valid_count = 0


class AeroSenseAI:
    def __init__(self):
        self.nodes: dict[str, NodeAIState] = {}
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.client = (
            genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=15000),
            )
            if api_key
            else None
        )
        self.cache_rekomendasi: dict[str, dict] = {}
        self._gemini_lock = threading.Lock()

    def _get_node(self, node_id: str) -> NodeAIState:
        if node_id not in self.nodes:
            self.nodes[node_id] = NodeAIState()
        return self.nodes[node_id]

    def proses_telemetri(
        self, node_id: str, ispu_index: float, temp: float, hum: float
    ) -> dict:
        state = self._get_node(node_id)

        # 1. Validasi Lapis 1: Sanity Check Fisik (Skala Proxy ISPU 0..1000)
        if (
            ispu_index < 0
            or ispu_index > 1000
            or temp < -10
            or temp > 80
            or hum < 0
            or hum > 100
        ):
            return {
                "valid": False,
                "anomaly_score": 1.0,
                "alasan": "Nilai di luar rentang fisik sensor (kemungkinan kabel lepas / NaN)",
            }

        last_ispu = state.riwayat_ispu[-1] if state.riwayat_ispu else ispu_index
        delta_ispu = abs(ispu_index - last_ispu)

        fitur = {"ispu": ispu_index, "delta_ispu": delta_ispu, "temp": temp, "hum": hum}
        skor = float(state.anomaly_detector.score_one(fitur))
        print(
            f"[AI] {node_id} | ispu={ispu_index} | delta={delta_ispu:.1f} | skor={skor:.2f} | count={state.valid_count}"
        )

        # 2. Validasi Lapis 2: River Half-Space Trees + Pengaman Lonjakan Ekstrem
        # 2. Validasi Lapis 2: River Half-Space Trees + Pengaman Lonjakan Ekstrem
        # Rentang 0..500 adalah skala fisik valid MQ-135 (termasuk paparan gas pekat/korek api)
        if state.valid_count >= 3 and (
            (skor > 0.65 and ispu_index > 500) or delta_ispu > 450
        ):
            return {
                "valid": False,
                "anomaly_score": round(skor, 3),
                "alasan": f"Anomali sensor terdeteksi oleh River HalfSpaceTrees (skor: {skor:.2f}, lonjakan: +{delta_ispu:.1f} indeks)",
            }

        state.anomaly_detector.learn_one(fitur)
        state.valid_count += 1

        # 3. Prediksi Tren 30 Menit (Online Delta Regression)
        state.riwayat_ispu.append(ispu_index)
        if len(state.riwayat_ispu) >= 3:
            delta_aktual = ispu_index - state.riwayat_ispu[-2]
            delta_prev = state.riwayat_ispu[-2] - state.riwayat_ispu[-3]
            x_lag = {"delta_prev": delta_prev, "temp": temp}

            pred_delta = float(state.trend_predictor.predict_one(x_lag) or 0.0)
            state.trend_predictor.learn_one(x_lag, delta_aktual)

            est_delta = (0.5 * pred_delta) + (0.5 * delta_aktual)
            est_delta = max(-20.0, min(20.0, est_delta))
            prediksi_30m = max(15.0, round(ispu_index + (est_delta * 4), 1))
        else:
            prediksi_30m = round(ispu_index, 1)

        # Status & LED mengikuti nilai aktual agar konsisten dengan skala ISPU;
        # interval tetap dipercepat proaktif bila prediksi +30m melewati 100.
        status = klasifikasi_ispu(ispu_index)
        interval_esp32 = (
            5
            if (
                status in ("TIDAK SEHAT", "SANGAT TIDAK SEHAT", "BERBAHAYA")
                or prediksi_30m > 100
            )
            else 30
        )

        return {
            "valid": True,
            "anomaly_score": round(skor, 3),
            "ispu_index": round(ispu_index, 1),
            "temperature": round(temp, 1),
            "humidity": round(hum, 1),
            "prediksi_30m": prediksi_30m,
            "status": status,
            "sampling_interval": interval_esp32,
        }

    def buat_rekomendasi(
        self,
        nama_lokasi: str,
        profil: str,
        ispu_index: float,
        prediksi_30m: float,
        status: str,
    ) -> tuple[str, str]:
        cache_key = f"{nama_lokasi}:{profil}:{status}"
        sekarang = time.time()

        if cache_key in self.cache_rekomendasi:
            item = self.cache_rekomendasi[cache_key]
            ttl = 180 if item["sumber"].startswith("Gemini") else 30
            if sekarang - item["ts"] < ttl:
                return item["teks"], item["sumber"]

        if self.client and self._gemini_lock.acquire(blocking=False):
            try:
                prompt = (
                    f"Lokasi di kampus ITERA: {nama_lokasi}. Profil pengguna: {profil}. "
                    f"Nilai kualitas udara (Proxy ISPU Permen LHK No. 14/2020) saat ini: {ispu_index}, "
                    f"prediksi 30 menit ke depan: {prediksi_30m} (Kategori: {status}). "
                    "Berikan saran tindakan singkat maksimal 2 kalimat dalam Bahasa Indonesia yang praktis, ramah mahasiswa, dan selaras dengan panduan ISPU."
                )
                for model_name in ("gemini-3.1-flash-lite", "gemini-3.5-flash"):
                    try:
                        res = self.client.models.generate_content(
                            model=model_name,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                temperature=0.3,
                                max_output_tokens=250,
                                thinking_config=types.ThinkingConfig(thinking_budget=0),
                            ),
                        )
                        teks = res.text.strip()
                        sumber = f"Gemini ({model_name})"
                        self.cache_rekomendasi[cache_key] = {
                            "ts": sekarang,
                            "teks": teks,
                            "sumber": sumber,
                        }
                        return teks, sumber
                    except Exception as e:
                        print(f"[GEMINI FALLBACK] {model_name} gagal: {e}")
            finally:
                self._gemini_lock.release()

        # Fallback lokal selaras 5 kategori Permen LHK No. 14/2020
        sensitif = "Asma" in profil or "Sensitif" in profil
        if status == "BERBAHAYA":
            teks = f"Udara di {nama_lokasi} berstatus BERBAHAYA (Proxy ISPU {ispu_index}). Hentikan aktivitas luar ruangan, segera masuk gedung tertutup, dan gunakan masker respirator."
        elif status == "SANGAT TIDAK SEHAT":
            teks = f"Udara di {nama_lokasi} SANGAT TIDAK SEHAT (Proxy ISPU {ispu_index}). Kurangi aktivitas luar ruangan, kenakan masker, dan pilih jalur koridor gedung."
        elif status == "TIDAK SEHAT":
            if sensitif:
                teks = f"Udara di {nama_lokasi} TIDAK SEHAT (Proxy ISPU {ispu_index}). Pengguna sensitif disarankan memakai masker, membatasi aktivitas fisik luar, dan memantau gejala napas."
            else:
                teks = f"Udara di {nama_lokasi} TIDAK SEHAT (prediksi Proxy ISPU {prediksi_30m}). Kurangi durasi paparan di area terbuka dan kenakan masker saat melintas."
        elif status == "SEDANG":
            if sensitif:
                teks = f"Udara di {nama_lokasi} berstatus SEDANG (Proxy ISPU {ispu_index}). Masih dapat beraktivitas, namun kelompok sensitif sebaiknya mengurangi aktivitas fisik berat."
            else:
                teks = f"Udara di {nama_lokasi} berstatus SEDANG (Proxy ISPU {ispu_index}). Kualitas udara masih dapat diterima untuk aktivitas kampus sehari-hari."
        else:
            teks = f"Udara di {nama_lokasi} berstatus BAIK (Proxy ISPU {ispu_index}). Kondisi sangat nyaman dan aman untuk seluruh aktivitas luar ruangan."

        self.cache_rekomendasi[cache_key] = {
            "ts": sekarang,
            "teks": teks,
            "sumber": "Offline Fallback",
        }
        return teks, "Offline Fallback"
