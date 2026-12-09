# Nilai awal untuk aksi moderasi ADMIN.

REASON_MIN_LENGTH = 5
"""Panjang minimum alasan setelah spasi tepi dibuang, agar alasan bermakna."""

REASON_MAX_LENGTH = 500
"""Panjang maksimum alasan yang disimpan di moderation_logs."""

RISKY_ACCOUNT_MIN_REPORTS = 3
"""Nilai awal usulan: akun baru masuk daftar "akun berisiko" di antrean moderasi setelah minimal
3 laporan, agar satu laporan terbantah tidak langsung menandai akun. Ambang rasionya sama dengan
batas penurunan tingkat di Contributor Credibility (DISPUTED_RATIO_LIMIT)."""
QUEUE_LIMIT = 100
