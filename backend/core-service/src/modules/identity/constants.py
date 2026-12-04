# Nilai awal pembatas login. Ubah di sini saja; semua pemakai membaca konstanta ini.

LOGIN_WINDOW_SECONDS = 60
"""Panjang jendela geser untuk menghitung percobaan login."""

LOGIN_MAX_ATTEMPTS_PER_IP = 20
"""Percobaan login per alamat IP klien dalam satu jendela, untuk semua akun."""

LOGIN_MAX_ATTEMPTS_PER_ACCOUNT = 10
"""Percobaan login per identitas akun (nilai login persis seperti dikirim) dari semua IP."""

LOGIN_IPV6_PREFIX_LENGTH = 64
"""Klien IPv6 dihitung per prefiks ini, karena satu pelanggan biasanya memegang satu /64 penuh."""

LOGIN_MAX_PARALLEL_HASHES = 2
"""Pemeriksaan password Argon2id (19 MiB per hash) yang boleh berjalan bersamaan.

Ini pelindung kapasitas memori container 256 MiB di STB, bukan kuota per pengguna:
slot dilepas begitu hash selesai (puluhan milidetik).
"""

LOGIN_PARALLEL_RETRY_AFTER_SECONDS = 1
"""Nilai Retry-After saat semua slot hash sedang terpakai."""

LOGIN_ACCOUNT_KEY_MAX_LENGTH = 320
"""Panjang maksimum kunci akun yang disimpan pembatas (panjang maksimum alamat email)."""

LIMITER_SWEEP_INTERVAL_SECONDS = 60
"""Seberapa sering pembatas membuang kunci yang sudah keluar dari jendelanya."""

LIMITER_MAX_TRACKED_KEYS = 20_000
"""Kunci maksimum per dimensi pembatas (sekitar 1 KiB per kunci). Bila penuh setelah disapu,
kunci baru ditolak dengan 429 agar memori container 256 MiB tidak habis."""

# Registrasi

REGISTER_WINDOW_SECONDS = 3600
REGISTER_MAX_PER_IP = 20
"""Registrasi per IP klien per jam. Dibuat longgar karena banyak pengguna kampus berbagi NAT."""

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
EMAIL_MAX_LENGTH = 254

DISPLAY_NAME_MIN_LENGTH = 1
DISPLAY_NAME_MAX_LENGTH = 50
"""Nama akun yang dilihat pemiliknya dan ADMIN. Tidak pernah muncul di respons publik."""

# Token

ACCESS_TOKEN_TTL_SECONDS = 30 * 60
"""Masa berlaku access JWT: 30 menit."""

JWT_CLOCK_SKEW_SECONDS = 30
"""Toleransi selisih jam saat memeriksa iat/exp JWT. Jam WSL2/VM bisa disinkron ulang dan
melompat mundur; tanpa toleransi, token yang baru terbit dapat ditolak sebagai "belum berlaku"."""

REFRESH_TOKEN_TTL_SECONDS = 30 * 24 * 60 * 60
"""Masa berlaku refresh token: 30 hari sejak diterbitkan (rotasi menerbitkan token baru)."""

REFRESH_TOKEN_BYTES = 32
"""Entropi refresh token (256 bit); disimpan hanya sebagai hash SHA-256."""

# API key (Risk API dan layanan integrasi)

API_KEY_PREFIX = "ruas_"
API_KEY_BYTES = 32
API_KEY_DISPLAY_PREFIX_LENGTH = 12
"""Jumlah karakter awal key yang disimpan terbuka agar ADMIN bisa mengenali key tanpa melihat isinya."""

API_KEY_NAME_MAX_LENGTH = 100

API_CLIENT_KINDS = ("mitra", "bisnis", "integrasi")

SCOPE_RISK_READ = "risk:read"
SCOPE_CERTIFICATIONS_WRITE = "certifications:write"

API_KEY_SCOPES_BY_KIND = {
    "mitra": (SCOPE_RISK_READ,),
    "bisnis": (SCOPE_RISK_READ,),
    "integrasi": (SCOPE_CERTIFICATIONS_WRITE,),
}
"""Cakupan yang boleh dimiliki tiap jenis key; juga cakupan bawaan saat ADMIN tidak memilih."""

API_KEY_DAILY_QUOTA_BY_KIND = {
    "mitra": 1_000,
    "bisnis": 50_000,
    "integrasi": 10_000,
}
"""Kuota request per hari. Mitra dan Bisnis dari rancangan; Integrasi belum ditetapkan, nilai awal."""

API_KEY_MAX_DAILY_QUOTA = 1_000_000

API_QUOTA_UTC_OFFSET_HOURS = 7
"""Kuota harian direset pada tengah malam WIB (UTC+7, tanpa daylight saving)."""
