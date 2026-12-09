# Nilai awal Road Condition (ATURAN DOMAIN v1.0.0). Ubah di sini saja.
from datetime import timedelta

INCIDENT_TYPES = ("flood", "traffic", "obstacle")
SEVERITIES = ("low", "medium", "high")
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3}
"""Urutan keparahan; keparahan kejadian adalah keparahan tertinggi dari laporannya."""

MERGE_RADIUS_METERS = 150
"""Laporan sejenis dalam radius ini digabung ke kejadian aktif terdekat."""

INCIDENT_TTL = {
    "traffic": timedelta(hours=2),
    "flood": timedelta(hours=6),
    "obstacle": timedelta(hours=24),
}
"""Masa berlaku dihitung ulang dari laporan atau konfirmasi "ongoing" terakhir."""

MAX_INCIDENT_TTL = max(INCIDENT_TTL.values())

# Saksi di lokasi: melapor dan mengonfirmasi hanya dari dekat kejadian (nilai awal usulan)
WITNESS_RADIUS_METERS = 300
"""Jarak terjauh posisi GPS pelapor ke titik kejadian, ditambah akurasi GPS-nya."""
MAX_POSITION_ACCURACY_METERS = 100
"""Fix GPS dengan akurasi lebih buruk dari ini ditolak; sekaligus batas toleransi jarak."""
MAX_POSITION_AGE_SECONDS = 120
"""Umur fix GPS terlama. Diperiksa aplikasi sebelum mengirim; server tidak bisa memastikan
waktu yang dikirim ponsel."""

# Ambang status (dicek berurutan; lihat status.py)
DISPUTE_MIN_WEIGHT_EACH_SIDE = 3
RESOLVE_MIN_ACCOUNTS = 2
VERIFY_MIN_WEIGHT = 5
VERIFY_MIN_ACCOUNTS = 3
VERIFY_MIN_TRUSTED_ACCOUNTS = 1
CONFIRM_MIN_WEIGHT = 3
CONFIRM_MIN_ACCOUNTS = 2

FLOOD_CORROBORATION_RADIUS_METERS = 300
FLOOD_CORROBORATION_WINDOW = timedelta(hours=1)
"""Laporan banjir PetaBencana dalam 300 m dan 1 jam memverifikasi kejadian flood (Fase 4)."""

# Batas per jam
RATE_WINDOW = timedelta(hours=1)
REPORTS_PER_HOUR_BY_TIER = {"baru": 3, "tersertifikasi": 6, "terpercaya": 10}
CONFIRMATIONS_PER_HOUR = 30

# Pencarian
INACTIVE_LOOKBACK = timedelta(days=7)
"""Kejadian expired/resolved hanya dicari dalam 7 hari terakhir aktivitasnya, agar satu request
tidak memuat seluruh riwayat di STB."""
LIST_SCAN_CHUNK = 200
DEFAULT_SEARCH_RADIUS_METERS = 2_000
MAX_SEARCH_RADIUS_METERS = 20_000

ACTIVE_STATUSES = ("unconfirmed", "confirmed", "verified", "disputed")
ALL_STATUSES = (*ACTIVE_STATUSES, "resolved", "expired")

# Foto laporan (P2)
PHOTO_MAX_BYTES = 500 * 1024
"""Satu JPG per laporan, maksimal 500 KB. Aplikasi mengompres foto sebelum mengunggah."""
PHOTO_TOTAL_MAX_BYTES = 2 * 1024 ** 3
"""Batas total semua foto di volume (2 GB). Bila penuh, unggahan baru ditolak."""
PHOTO_CONTENT_TYPE = "image/jpeg"

