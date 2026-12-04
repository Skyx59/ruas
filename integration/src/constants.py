# Nilai awal layanan integrasi. Ubah di sini saja.
# Nilai yang tidak diberi angka oleh rancangan ditandai "nilai awal usulan".
from datetime import timedelta

DEFAULT_CORE_BASE_URL = "https://antislop.stei.fun/api"
"""Core RUAS (STB) di balik Cloudflare Tunnel."""
HTTP_TIMEOUT_SECONDS = 10
USER_AGENT = "RUAS-Integration/1.0"

SESSION_REUSE_WINDOW = timedelta(minutes=30)
"""Nilai awal usulan: sesi yang belum selesai untuk versi panduan yang sama dipakai ulang selama
jangka ini, agar kuota LumiSeal tidak habis oleh permintaan berulang.
TODO(LumiSeal): samakan dengan masa berlaku sesi LumiSeal setelah kontraknya pasti."""

SESSION_STATUSES = ("pending", "completed", "cancelled")
"""Status sesi versi RUAS. Pemetaan dari status LumiSeal ada di LumiSealAdapter."""
