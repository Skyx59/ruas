# Nilai awal layanan integrasi. Ubah di sini saja.
# Nilai yang tidak diberi angka oleh rancangan ditandai "nilai awal usulan".
from datetime import timedelta

DEFAULT_CORE_BASE_URL = "https://antislop.stei.fun/api"
"""Core RUAS (STB) di balik Cloudflare Tunnel."""
HTTP_TIMEOUT_SECONDS = 10
USER_AGENT = "RUAS-Integration/1.0"

# Sesi sertifikasi di LumiSeal (learning by teaching): pelapor menjelaskan Panduan Pelaporan RUAS
# kepada murid AI "Lumi", lalu penjelasannya dinilai.
TEACHING_TOPIC = "Panduan Pelaporan RUAS"
TEACHING_OBJECTIVES = (
    "Menjelaskan tiga jenis kejadian yang dilaporkan di RUAS (banjir, kemacetan, hambatan) dan tiga "
    "tingkat keparahan (ringan: masih bisa dilewati dengan hati-hati; sedang: sebagian lajur tertutup "
    "tetapi kendaraan masih lewat; berat: jalan tidak bisa dilewati), beserta contoh laporan yang baik."
)
TEACHING_DIFFICULTY = "Beginner"

MESSAGE_MAX_LENGTH = 1000
"""Nilai awal usulan: panjang maksimum satu penjelasan pelapor."""
MAX_USER_MESSAGES = 12
"""Nilai awal usulan: batas penjelasan per sesi, agar sesi tidak berjalan tanpa akhir."""
MIN_USER_MESSAGES_TO_FINISH = 2
"""Nilai awal usulan: penjelasan minimal sebelum sesi boleh dinilai."""

LUMISEAL_SESSION_MINUTES = 60
"""Nilai awal usulan: masa berlaku sesi mitra di LumiSeal (`expiresInMinutes`, 5-1440). Sesi aktif
yang belum kedaluwarsa untuk versi panduan yang sama dipakai ulang saat pelapor memulai lagi."""
LUMISEAL_TIMEOUT_SECONDS = 30
"""Nilai awal usulan: batas tunggu satu panggilan LumiSeal (balasan murid AI bisa lebih lambat dari core)."""
KEY_CONCEPTS = ("incident_type", "severity")
"""Konsep kunci panduan (sama dengan core). Dikirim sebagai `keyConcepts`; `misconceptionCodes` dari
LumiSeal hanya menjadi umpan balik, bukan syarat lulus (keputusan 9 Desember 2026)."""
