# Log Pengujian Perangkat Keras (ESP32 + MQ-135 + DHT22)

**Tanggal:** 2026-11-29  
**Port Serial:** `/dev/cu.usbserial-0001` (`115200 8-N-1`)  
**Status Upload:** `[SUCCESS] Took 21.93 seconds`  
**Koneksi Wi-Fi:** Terhubung (`IP: 192.168.1.59`)  
**Koneksi MQTT:** Terhubung ke `192.168.1.29:1883`

---

## Ringkasan Siklus Telemetri & Respons Adaptif Backend

| # | ADC (MQ-135) | Proxy ISPU | Suhu (°C) | Kelembapan (%) | Interval Adaptif | Kategori ISPU & LED | Catatan |
|---:|---:|---:|---:|---:|---:|---|---|
| 1 | *(gangguan serial)* | `*.1` | `30.6` | `67.1` | `30 detik` | `BAIK` | Awal baris terpotong gangguan USB-Serial |
| 2 | `351` | `39.4` | `30.6` | `68.2` | `30 detik` | `BAIK` | Normal |
| 3 | *(gangguan serial)* | `*.3` | `30.6` | `67.8` | `30 detik` | `BAIK` | Awal baris terpotong gangguan USB-Serial |
| 4 | `353` | `39.6` | `30.6` | `68.2` | `30 detik` | `BAIK` | Normal |
| 5 | *(gangguan serial)* | `*.6` | `30.6` | `68.1` | `30 detik` | `SEDANG` | Awal baris terpotong gangguan USB-Serial |
| 6 | `424` | `47.4` | `30.6` | `67.9` | `30 detik` | `SEDANG` | Prediksi tren naik oleh backend |
| 7 | `412` | `46.1` | `30.7` | `68.2` | `30 detik` | `BAIK` | Normal |
| 8 | `414` | `46.3` | `30.6` | `67.8` | `30 detik` | `BAIK` | Normal |
| 9 | *(gangguan serial)* | `*.5` | `30.7` | `69.6` | `30 detik` | `BAIK` | Awal baris terpotong gangguan USB-Serial |
| 10 | `417` | `46.7` | `30.7` | `70.0` | `30 detik` | `BAIK` | Normal |
| 11 | `414` | `46.2` | `30.8` | `70.0` | `30 detik` | `BAIK` | Normal |
| 12 | `729` | `80.8` | `30.8` | `69.2` | **`5 detik`** | **`TIDAK SEHAT`** | **Uji gas korek api #1** (lonjakan tajam memicu interval cepat 5s) |
| 13 | `529` | `58.8` | `30.8` | `69.3` | `30 detik` | `SEDANG` | Gas dijauhkan, tren mulai turun |
| 14 | `364` | `40.8` | `30.8` | `72.0` | `30 detik` | `BAIK` | Pulih ke udara ruangan |
| 15 | `358` | `40.1` | `30.8` | `70.7` | `30 detik` | `BAIK` | Normal |
| 16 | *(gangguan serial)* | `*.4` | `30.9` | `72.3` | `30 detik` | `BAIK` | Awal baris terpotong gangguan USB-Serial |
| 17 | `350` | `39.2` | `30.9` | `72.0` | `30 detik` | `BAIK` | Normal |
| 18 | *(gangguan serial)* | `*.7` | `31.0` | `71.2` | `30 detik` | `BAIK` | Awal baris terpotong gangguan USB-Serial |
| 19 | `342` | `38.4` | `30.9` | `71.4` | `30 detik` | `BAIK` | Normal |
| 20 | `322` | `36.1` | `30.9` | `71.9` | `30 detik` | `BAIK` | Normal |
| 21 | `333` | `37.4` | `30.9` | `72.6` | `30 detik` | `BAIK` | Normal |
| 22 | *(gangguan serial)* | `*.0` | `30.9` | `70.5` | — | — | Awal baris terpotong gangguan USB-Serial |
| 23 | **`2325`** | **`255.9`** | `30.9` | `70.5` | **`5 detik`** | **`SANGAT TIDAK SEHAT`** | **Uji gas korek api #2** (puncak pekat) |
| 24 | `422` | `47.1` | `30.9` | `70.8` | `30 detik` | `BAIK` | Pulih kembali ke udara ruangan |
| 25 | `573` | `63.7` | `30.8` | `69.5` | `30 detik` | `SEDANG` | Sisa gas ringan di sekitar sensor |

---

## Log Serial Mentah (Terstruktur)

```text
[SUCCESS] Took 21.93 seconds
--- Terminal on /dev/cu.usbserial-0001 | 115200 8-N-1

[WIFI] TERHUBUNG! IP: 192.168.1.59
[MQTT] Menyambung ke 192.168.1.29:1883... BERHASIL!

[serial-glitch] ...1 | T: 30.6C | H: 67.1%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 351 | Proxy ISPU: 39.4 | T: 30.6C | H: 68.2%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[serial-glitch] ...3 | T: 30.6C | H: 67.8%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 353 | Proxy ISPU: 39.6 | T: 30.6C | H: 68.2%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[serial-glitch] ...6 | T: 30.6C | H: 68.1%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: SEDANG | LED diperbarui

[SEND] ADC: 424 | Proxy ISPU: 47.4 | T: 30.6C | H: 67.9%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: SEDANG | LED diperbarui

[SEND] ADC: 412 | Proxy ISPU: 46.1 | T: 30.7C | H: 68.2%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 414 | Proxy ISPU: 46.3 | T: 30.6C | H: 67.8%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[serial-glitch] ...5 | T: 30.7C | H: 69.6%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 417 | Proxy ISPU: 46.7 | T: 30.7C | H: 70.0%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 414 | Proxy ISPU: 46.2 | T: 30.8C | H: 70.0%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 729 | Proxy ISPU: 80.8 | T: 30.8C | H: 69.2%
[ADAPTIVE] Interval diubah backend menjadi 5 detik
[ISPU] Kategori: TIDAK SEHAT | LED diperbarui

[SEND] ADC: 529 | Proxy ISPU: 58.8 | T: 30.8C | H: 69.3%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: SEDANG | LED diperbarui

[SEND] ADC: 364 | Proxy ISPU: 40.8 | T: 30.8C | H: 72.0%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 358 | Proxy ISPU: 40.1 | T: 30.8C | H: 70.7%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[serial-glitch] ...4 | T: 30.9C | H: 72.3%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 350 | Proxy ISPU: 39.2 | T: 30.9C | H: 72.0%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[serial-glitch] ...7 | T: 31.0C | H: 71.2%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 342 | Proxy ISPU: 38.4 | T: 30.9C | H: 71.4%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 322 | Proxy ISPU: 36.1 | T: 30.9C | H: 71.9%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 333 | Proxy ISPU: 37.4 | T: 30.9C | H: 72.6%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[serial-glitch] ...0 | T: 30.9C | H: 70.5%

[SEND] ADC: 2325 | Proxy ISPU: 255.9 | T: 30.9C | H: 70.5%
[ADAPTIVE] Interval diubah backend menjadi 5 detik
[ISPU] Kategori: SANGAT TIDAK SEHAT | LED diperbarui

[SEND] ADC: 422 | Proxy ISPU: 47.1 | T: 30.9C | H: 70.8%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: BAIK | LED diperbarui

[SEND] ADC: 573 | Proxy ISPU: 63.7 | T: 30.8C | H: 69.5%
[ADAPTIVE] Interval diubah backend menjadi 30 detik
[ISPU] Kategori: SEDANG | LED diperbarui
```
