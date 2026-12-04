# Nilai awal Subscription and Billing (ATURAN DOMAIN v1.0.0). Ubah di sini saja.
# Nilai yang tidak diberi angka oleh rancangan ditandai "nilai awal usulan".
from datetime import timedelta

PLAN_FREE = "gratis"
PLAN_PLUS = "plus"
DEFAULT_PLAN = PLAN_FREE

CURRENCY = "IDR"
PLUS_PRICE = 15_000
"""Plus Rp15.000 per bulan."""
PLUS_PERIOD = timedelta(days=30)
"""Plus aktif 30 hari setelah webhook pembayaran sukses. Membayar lagi saat Plus masih aktif
memperbarui masa aktif menjadi 30 hari sejak webhook itu (tidak ditumpuk)."""

PLAN_NAMES = {PLAN_FREE: "Gratis", PLAN_PLUS: "Plus"}

# Hak per paket. Route Recommendation membaca batas ini.
SAVED_ROUTE_LIMITS = {PLAN_FREE: 1, PLAN_PLUS: 10}
PLAN_FEATURES = {
    PLAN_FREE: ("Penilaian risiko jadwal lari",),
    PLAN_PLUS: ("Peringatan rute", "Saran jam berangkat", "Rute lari melingkar"),
}

# Pembayaran (QRIS tiruan di balik adapter penyedia)
PAYMENT_PROVIDER_MOCK = "qris_tiruan"
CHECKOUT_EXPIRY = timedelta(minutes=15)
"""Nilai awal usulan: masa berlaku QR satu checkout. Pembayaran yang diterima penyedia
setelah batas ini tidak mengaktifkan Plus."""
WEBHOOK_SIGNATURE_HEADER = "X-Signature"
"""HMAC-SHA256 (hex) atas body mentah webhook, dengan PAYMENT_WEBHOOK_SECRET."""
