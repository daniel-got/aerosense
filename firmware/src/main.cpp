#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <PubSubClient.h>
#include <WiFi.h>

// ================= KONFIGURASI JARINGAN & TOPIK =================
const char *WIFI_SSID = "Nielm";
const char *WIFI_PASS = "danieldaniel";
const char *MQTT_BROKER = "broker.hivemq.com"; // Ganti dengan IP lokal laptop
const int MQTT_PORT = 1883;
const char *NODE_ID = "node1";

// Prefix topik WAJIB sama dengan MQTT_TOPIC_PREFIX di backend/.env
const char *TOPIC_TELEMETRY = "aerosense_kampus_01/telemetry";
const char *TOPIC_CONFIG = "aerosense_kampus_01/config/node1";

// ================= KALIBRASI PROXY ISPU (MQ-135 FISIK) =================
// Setelah pre-heating 5-10 menit di udara bersih, ketik "CAL" di Serial Monitor
// untuk mengunci nilai BASELINE_ADC agar udara bersih dipetakan ke Proxy ISPU
// 25 (BAIK).
float BASELINE_ADC = 660.0;

// ================= KONFIGURASI PIN =================
#define PIN_MQ135 34
#define PIN_DHT 4
#define DHT_TYPE DHT22
#define PIN_LED_GREEN 2
#define PIN_LED_RED 5

DHT dht(PIN_DHT, DHT_TYPE);
WiFiClient espClient;
PubSubClient mqtt(espClient);

// ================= BUFFER LURING (STORE-AND-FORWARD) =================
struct SensorPacket {
  float ispuIndex;
  float temperature;
  float humidity;
  unsigned long uptimeSec;
};

const int BUFFER_MAX = 40;
SensorPacket offlineBuffer[BUFFER_MAX];
int bufHead = 0, bufTail = 0, bufCount = 0;

// ================= STATE ADAPTIF & KONTROL DEMO =================
unsigned long samplingIntervalMs = 30000; // Default 30 detik (BAIK / SEDANG)
unsigned long lastSampleTime = 0;
unsigned long lastWifiTry = 0;
unsigned long lastMqttTry = 0;
bool simulateOffline = false;
bool simulateSensorFault = false;

float readMQ135ProxyISPU(float &outAvgAdc) {
  long total = 0;
  for (int i = 0; i < 10; i++) {
    total += analogRead(PIN_MQ135);
    delay(10);
  }
  outAvgAdc = total / 10.0;

  // Pemetaan relatif [BASELINE_ADC .. 4095] -> Proxy ISPU [25 .. 450]
  float denom = max(100.0f, 4095.0f - BASELINE_ADC);
  float normalized = (outAvgAdc - BASELINE_ADC) / denom;
  if (normalized < 0.0)
    normalized = 0.0;

  float ispu = 25.0 + (normalized * 425.0);
  return round(ispu * 10.0) / 10.0;
}

void enqueuePacket(SensorPacket pkt) {
  offlineBuffer[bufTail] = pkt;
  bufTail = (bufTail + 1) % BUFFER_MAX;
  if (bufCount < BUFFER_MAX)
    bufCount++;
  else
    bufHead = (bufHead + 1) % BUFFER_MAX;
  Serial.printf("[BUFFER] Disimpan lokal (Total antrean: %d)\n", bufCount);
}

bool publishPacket(SensorPacket pkt, bool isBuffered) {
  JsonDocument doc;
  doc["node_id"] = NODE_ID;
  doc["ispu_index"] = pkt.ispuIndex;
  doc["temperature"] = pkt.temperature;
  doc["humidity"] = pkt.humidity;
  doc["uptime_sec"] = pkt.uptimeSec;
  doc["buffered"] = isBuffered;

  char payload[256];
  serializeJson(doc, payload);
  return mqtt.publish(TOPIC_TELEMETRY, payload);
}

void flushOfflineBuffer() {
  while (bufCount > 0 && mqtt.connected()) {
    SensorPacket pkt = offlineBuffer[bufHead];
    if (publishPacket(pkt, true)) {
      bufHead = (bufHead + 1) % BUFFER_MAX;
      bufCount--;
      Serial.printf("[FLUSH] Data tertunda terkirim! Sisa antrean: %d\n",
                    bufCount);
      delay(150);
    } else {
      break;
    }
  }
}

void mqttCallback(char *topic, byte *payload, unsigned int length) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, length))
    return;

  if (doc["sampling_interval"].is<int>()) {
    int sec = doc["sampling_interval"].as<int>();
    samplingIntervalMs = (unsigned long)sec * 1000UL;
    Serial.printf("[ADAPTIVE] Interval diubah backend menjadi %d detik\n", sec);
  }

  if (doc["status"].is<const char *>()) {
    String status = doc["status"].as<String>();
    if (status == "BAIK" || status == "SEDANG") {
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, LOW);
    } else {
      // TIDAK SEHAT, SANGAT TIDAK SEHAT, atau BERBAHAYA
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
    }
    Serial.printf("[ISPU] Kategori: %s | LED diperbarui\n", status.c_str());
  }
}

void maintainConnections() {
  if (simulateOffline) {
    if (mqtt.connected())
      mqtt.disconnect();
    espClient.stop();
    return;
  }

  unsigned long now = millis();
  if (WiFi.status() != WL_CONNECTED) {
    if (now - lastWifiTry > 15000) {
      lastWifiTry = now;
      Serial.printf("[WIFI] Status=%d, mencoba menyambung ulang...\n",
                    WiFi.status());
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_PASS);
    }
    return;
  }

  if (!mqtt.connected() && (now - lastMqttTry > 5000)) {
    lastMqttTry = now;
    espClient.stop();
    delay(100);

    // Paksa DNS publik agar resolve domain lancar di Hotspot iPhone
    // (172.20.10.x)
    if (WiFi.dnsIP() == IPAddress(0, 0, 0, 0) ||
        WiFi.dnsIP() == WiFi.gatewayIP()) {
      WiFi.config(WiFi.localIP(), WiFi.gatewayIP(), WiFi.subnetMask(),
                  IPAddress(8, 8, 8, 8), IPAddress(1, 1, 1, 1));
    }

    IPAddress brokerIP;
    if (!WiFi.hostByName(MQTT_BROKER, brokerIP)) {
      Serial.printf("[DNS] Gagal resolve %s (DNS: %s)\n", MQTT_BROKER,
                    WiFi.dnsIP().toString().c_str());
      return;
    }

    String clientId =
        "AeroSense_ESP32_" + String((uint32_t)ESP.getEfuseMac(), HEX);
    Serial.printf("[MQTT] Menyambung ke %s (%s):%d... ", MQTT_BROKER,
                  brokerIP.toString().c_str(), MQTT_PORT);
    mqtt.setServer(brokerIP, MQTT_PORT);
    if (mqtt.connect(clientId.c_str())) {
      Serial.println("BERHASIL!");
      mqtt.subscribe(TOPIC_CONFIG);
      flushOfflineBuffer();
    } else {
      Serial.printf("GAGAL (rc=%d)\n", mqtt.state());
    }
  }
}

void handleSerialCommands() {
  if (!Serial.available())
    return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();

  if (cmd == "OFF") {
    simulateOffline = true;
    Serial.println(">>> [DEMO] Mode luring aktif. Data masuk ke buffer lokal.");
  } else if (cmd == "ON") {
    simulateOffline = false;
    Serial.println(
        ">>> [DEMO] Mode daring aktif kembali. Menunggu flush buffer...");
  } else if (cmd == "ERR") {
    simulateSensorFault = true;
    Serial.println(
        ">>> [DEMO] Injeksi 1 paket error sensor pada siklus berikutnya.");
  } else if (cmd == "CAL") {
    float adcNow = 0;
    readMQ135ProxyISPU(adcNow);
    BASELINE_ADC = adcNow;
    Serial.printf(">>> [KALIBRASI] BASELINE_ADC diset ke %.1f (udara bersih = "
                  "Proxy ISPU 25 / BAIK)\n",
                  BASELINE_ADC);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  digitalWrite(PIN_LED_GREEN, HIGH);
  digitalWrite(PIN_LED_RED, LOW);

  dht.begin();
  analogReadResolution(12);

  Serial.println("\n=== AEROSENSE CAMPUS (ESP32 HARDWARE — PROXY ISPU) ===");
  Serial.println(
      "Perintah Serial: CAL (kalibrasi udara bersih) | OFF | ON | ERR");

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  Serial.print("[WIFI] Menyambung");
  int retry = 0;
  while (WiFi.status() != WL_CONNECTED && retry < 40) {
    delay(250);
    Serial.print(".");
    retry++;
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("[WIFI] TERHUBUNG! IP: " + WiFi.localIP().toString());
  }

  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setCallback(mqttCallback);
  mqtt.setSocketTimeout(10);
  mqtt.setKeepAlive(60);

  lastWifiTry = millis();
  lastMqttTry = 0;
  lastSampleTime = millis();
}

void loop() {
  handleSerialCommands();
  maintainConnections();
  if (mqtt.connected())
    mqtt.loop();

  unsigned long now = millis();
  if (now - lastSampleTime >= samplingIntervalMs) {
    lastSampleTime = now;

    SensorPacket pkt;
    float rawAdc = 0;
    if (simulateSensorFault) {
      simulateSensorFault = false;
      pkt.ispuIndex = 1500.0; // Di luar batas fisik Proxy ISPU (> 1000)
      pkt.temperature = -999.0;
      pkt.humidity = -999.0;
    } else {
      float t = dht.readTemperature();
      float h = dht.readHumidity();
      pkt.ispuIndex = readMQ135ProxyISPU(rawAdc);
      pkt.temperature = isnan(t) ? -999.0 : t;
      pkt.humidity = isnan(h) ? -999.0 : h;
    }
    pkt.uptimeSec = now / 1000;

    if (!simulateOffline && mqtt.connected()) {
      flushOfflineBuffer();
      if (publishPacket(pkt, false)) {
        Serial.printf(
            "[SEND] ADC: %.0f | Proxy ISPU: %.1f | T: %.1fC | H: %.1f%%\n",
            rawAdc, pkt.ispuIndex, pkt.temperature, pkt.humidity);
      } else {
        enqueuePacket(pkt);
      }
    } else {
      enqueuePacket(pkt);
    }
  }
}
