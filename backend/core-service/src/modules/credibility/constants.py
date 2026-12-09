# Nilai awal Contributor Credibility (ATURAN DOMAIN v1.0.0). Ubah di sini saja.
from datetime import timedelta
from pathlib import Path

TIER_NEW = "baru"
TIER_CERTIFIED = "tersertifikasi"
TIER_TRUSTED = "terpercaya"
TIER_ORDER = (TIER_NEW, TIER_CERTIFIED, TIER_TRUSTED)

TIER_WEIGHTS = {
    TIER_NEW: 1.0,
    TIER_CERTIFIED: 1.5,
    TIER_TRUSTED: 2.0,
}

DEFAULT_TIER = TIER_NEW

# Sertifikasi (LumiSeal)
CERTIFICATION_PASS_SCORE = 75
"""Skor minimum LumiSeal untuk lulus."""

KEY_CONCEPTS = ("incident_type", "severity")
"""Konsep kunci: jenis kejadian dan tingkat keparahan. Miskonsepsi pada konsep ini menggagalkan."""

CERTIFICATION_RETRY_AFTER = timedelta(hours=24)
"""Setelah gagal, boleh mencoba lagi setelah 24 jam (per versi panduan)."""

# Terpercaya dan penurunan tingkat
TRUSTED_MIN_SUPPORTED_REPORTS = 5
DISPUTED_RATIO_LIMIT = 0.20
"""Terpercaya butuh rasio terbantah di bawah ini; mencapai nilai ini menurunkan satu level."""
DEMOTION_MIN_REPORTS = 5
QUICK_RESOLUTION_WINDOW = timedelta(minutes=30)
"""Laporan terbantah bila kejadiannya resolved dalam 30 menit tanpa pendukung lain."""

# Panduan Pelaporan yang dibundel dengan core (sumber: docs/panduan/panduan-pelaporan-ruas.md).
GUIDE_PDF_PATH = Path(__file__).parent / "guide" / "panduan-pelaporan-ruas-1.0.pdf"
GUIDE_PDF_VERSION = "1.0"
"""Isi RUAS_CERTIFICATION_GUIDE_VERSION dengan nilai ini bila memakai PDF bawaan."""
