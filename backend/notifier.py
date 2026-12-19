import base64
import json
import os
import sqlite3
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush

ALERT_STATUSES = ("TIDAK SEHAT", "SANGAT TIDAK SEHAT", "BERBAHAYA")
ALERT_COOLDOWN_SEC = int(os.getenv("ALERT_COOLDOWN_SEC", "180"))


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _generate_vapid_keys() -> tuple[str, str]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    priv_bytes = private_key.private_numbers().private_value.to_bytes(32, "big")
    pub_bytes = private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    return _b64url(pub_bytes), _b64url(priv_bytes)


class AeroSenseNotifier:
    """Mengirim notifikasi Web Push (VAPID) dan Telegram saat kualitas udara memburuk."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.vapid_subject = os.getenv(
            "VAPID_SUBJECT", "https://aerospace-production.up.railway.app"
        ).strip()
        self.telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
        self.public_key, self.private_key = self._load_or_create_vapid_keys()
        self._last_alert: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        self.init_db()

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat_id)

    def _load_or_create_vapid_keys(self) -> tuple[str, str]:
        env_pub = os.getenv("VAPID_PUBLIC_KEY", "").strip()
        env_priv = os.getenv("VAPID_PRIVATE_KEY", "").strip()
        if env_pub and env_priv:
            return env_pub, env_priv

        key_file = self.db_path.parent / "vapid_keys.json"
        if key_file.exists():
            try:
                saved = json.loads(key_file.read_text(encoding="utf-8"))
                if saved.get("public_key") and saved.get("private_key"):
                    return saved["public_key"], saved["private_key"]
            except Exception:
                pass

        pub, priv = _generate_vapid_keys()
        try:
            key_file.write_text(
                json.dumps({"public_key": pub, "private_key": priv}, indent=2),
                encoding="utf-8",
            )
            print(
                "[PUSH] VAPID keypair baru dibuat otomatis. Simpan di Railway Variables agar permanen saat redeploy."
            )
        except Exception as e:
            print(f"[PUSH] Gagal menyimpan vapid_keys.json: {e}")
        return pub, priv

    def init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS push_subscriptions (
                    endpoint TEXT PRIMARY KEY,
                    p256dh TEXT NOT NULL,
                    auth TEXT NOT NULL,
                    node_id TEXT DEFAULT '',
                    profil TEXT DEFAULT 'Mahasiswa Umum',
                    created_at TEXT
                )
            """)

    def save_subscription(
        self, endpoint: str, p256dh: str, auth: str, node_id: str = "", profil: str = "Mahasiswa Umum"
    ):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT INTO push_subscriptions (endpoint, p256dh, auth, node_id, profil, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(endpoint) DO UPDATE SET
                     p256dh=excluded.p256dh,
                     auth=excluded.auth,
                     node_id=excluded.node_id,
                     profil=excluded.profil""",
                (
                    endpoint,
                    p256dh,
                    auth,
                    node_id,
                    profil,
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )

    def remove_subscription(self, endpoint: str):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,)
            )

    def _list_subscriptions(self) -> list[dict]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT endpoint, p256dh, auth, node_id, profil FROM push_subscriptions"
            ).fetchall()
        return [
            {
                "endpoint": r[0],
                "keys": {"p256dh": r[1], "auth": r[2]},
                "node_id": r[3],
                "profil": r[4],
            }
            for r in rows
        ]

    def send_telegram(self, text: str) -> bool:
        if not self.telegram_enabled:
            return False
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        payload = json.dumps(
            {"chat_id": self.telegram_chat_id, "text": text, "parse_mode": "HTML"}
        ).encode("utf-8")
        req = urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return 200 <= resp.status < 300
        except Exception as e:
            print(f"[TELEGRAM] Gagal kirim: {e}")
            return False

    def send_web_push_all(
        self, title: str, body: str, url: str = "/", errors: list[str] | None = None
    ) -> int:
        subs = self._list_subscriptions()
        if not subs:
            return 0
        payload = json.dumps({"title": title, "body": body, "url": url})
        sent = 0
        for sub in subs:
            try:
                webpush(
                    subscription_info={
                        "endpoint": sub["endpoint"],
                        "keys": sub["keys"],
                    },
                    data=payload,
                    vapid_private_key=self.private_key,
                    vapid_claims={"sub": self.vapid_subject},
                    ttl=300,
                )
                sent += 1
            except WebPushException as e:
                status_code = getattr(getattr(e, "response", None), "status_code", None)
                resp_text = getattr(getattr(e, "response", None), "text", "")
                msg = f"HTTP {status_code}: {resp_text or e}"
                if errors is not None and len(errors) < 3:
                    errors.append(msg)
                if status_code in (404, 410):
                    self.remove_subscription(sub["endpoint"])
                else:
                    print(f"[PUSH] Gagal kirim ke subscriber: {msg}")
            except Exception as e:
                if errors is not None and len(errors) < 3:
                    errors.append(str(e))
                print(f"[PUSH] Error tak terduga: {e}")
        return sent

    def _should_alert(self, node_id: str, status: str) -> bool:
        now = time.time()
        with self._lock:
            if status not in ALERT_STATUSES:
                self._last_alert.pop(node_id, None)
                return False
            prev = self._last_alert.get(node_id)
            if prev is None or prev[0] != status or (now - prev[1]) >= ALERT_COOLDOWN_SEC:
                self._last_alert[node_id] = (status, now)
                return True
            return False

    def check_and_notify(self, node_id: str, node_name: str, hasil: dict):
        status = hasil.get("status", "")
        if not self._should_alert(node_id, status):
            return

        ispu = hasil.get("ispu_index")
        pred = hasil.get("prediksi_30m")
        title = f"Peringatan Udara {status} — {node_name}"
        body = (
            f"Proxy ISPU saat ini {ispu} (prediksi +30 mnt: {pred}). "
            "Kurangi aktivitas luar ruangan dan gunakan masker."
        )
        tg_text = (
            f"<b>Peringatan Kualitas Udara — AeroSense Campus</b>\n"
            f"Lokasi: <b>{node_name}</b>\n"
            f"Status: <b>{status}</b>\n"
            f"Proxy ISPU: <code>{ispu}</code> | Prediksi +30 mnt: <code>{pred}</code>\n"
            f"Saran: Kurangi aktivitas luar ruangan dan gunakan masker."
        )

        def _dispatch():
            sent = self.send_web_push_all(title, body)
            tg_ok = self.send_telegram(tg_text)
            if sent or tg_ok:
                print(f"[ALERT] {node_id} ({status}) -> WebPush={sent}, Telegram={tg_ok}")

        threading.Thread(target=_dispatch, daemon=True).start()

    def send_test(self) -> dict:
        title = "AeroSense Campus — Uji Notifikasi"
        body = "Notifikasi peringatan kualitas udara aktif dan siap digunakan."
        tg_text = (
            "<b>AeroSense Campus — Uji Notifikasi</b>\n"
            "Bot Telegram berhasil terhubung dan siap mengirim peringatan kualitas udara."
        )
        errors: list[str] = []
        subs_count = len(self._list_subscriptions())
        web_sent = self.send_web_push_all(title, body, errors=errors)
        tg_ok = self.send_telegram(tg_text)
        return {
            "subscribers": subs_count,
            "web_push_sent": web_sent,
            "telegram_sent": tg_ok,
            "errors": errors,
        }
