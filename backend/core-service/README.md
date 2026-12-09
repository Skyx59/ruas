# RUAS core service

Satu aplikasi FastAPI (v1.0.0) menjalankan enam bounded context RUAS sebagai modul internal ([DDD](../../docs/ddd/README.md)). Startup menjalankan migrasi aditif SQLite dan membuat tabel serta indeks jika belum tersedia. Health check memeriksa tabel laporan dapat dibaca. Kesalahan API memakai satu format JSON dan log operasional ditulis ke keluaran proses.

| Direktori | Tanggung jawab |
| --- | --- |
| `src/modules/road_conditions/` | Laporan, kejadian, konfirmasi warga, dan moderasi ([README](src/modules/road_conditions/README.md)) |
| `src/modules/route_recommendation/` | Rute ORS, penilaian risiko, rute tersimpan, peringatan, dan lari aman ([README](src/modules/route_recommendation/README.md)) |
| `src/modules/environment/` | Cuaca Open-Meteo dan banjir PetaBencana dengan cache SQLite ([README](src/modules/environment/README.md)) |
| `src/modules/identity/` | Akun, login, refresh token, RBAC, API key, aksi ADMIN atas akun, dan CLI ([README](src/modules/identity/README.md)) |
| `src/modules/moderation/` | Alasan wajib dan pencatatan `moderation_logs` untuk aksi ADMIN |
| `src/modules/credibility/` | Tingkat, bobot, sertifikasi, dan rekam jejak kontributor ([README](src/modules/credibility/README.md)) |
| `src/modules/billing/` | Paket, checkout QRIS tiruan, webhook HMAC, langganan Plus, dan pemakaian API key ([README](src/modules/billing/README.md)) |
| `src/events.py` | Event bus domain in-process yang sinkron |
| `src/routes/` | Endpoint umum, termasuk health check |
| `src/middleware/` | Model error dan handler lintas request |
| `src/config/` | Pembacaan dan validasi konfigurasi runtime |
| `tests/` | Uji HTTP dalam proses dan SQLite temporer |

## Menjalankan langsung dengan Python

Dari root repository, gunakan Python 3.12.

```sh
cd backend/core-service
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
export RUAS_JWT_SECRET="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"
.venv/bin/python -m uvicorn src.main:create_app --factory --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Dari terminal lain, panggil `curl -fsS http://127.0.0.1:8000/api/health`. Path Swagger UI adalah `/api/docs`. Uji pytest menggunakan database temporer yang terpisah dari database runtime.

## Konfigurasi

| Variabel | Default | Kegunaan |
| --- | --- | --- |
| `RUAS_DB_PATH` | `data/ruas.sqlite3` pada Python lokal, relatif ke direktori kerja. Image menetapkan `/app/data/ruas.sqlite3`. | File SQLite. Gunakan direktori yang dapat ditulis oleh proses aplikasi. |
| `RUAS_LOG_LEVEL` | `INFO` | Level log aplikasi `DEBUG`, `INFO`, `WARNING`, `ERROR`, atau `CRITICAL`. Access log HTTP dikelola Uvicorn. |
| `RUAS_JWT_SECRET` | Wajib | Kunci acak 32 byte dalam hex lowercase. Simpan di environment atau file env privat. |
| `RUAS_GATEWAY_PORT` | `80` | Port loopback host untuk gateway Compose. |
| `ORS_API_KEY` | Kosong | Key openrouteservice. Kosong: rute, tempat, peringatan, dan lari aman menjawab `503 CONTRACT_UNAVAILABLE`. |
| `ORS_BASE_URL`, `ORS_GEOCODE_BASE_URL` | Endpoint resmi heigit | Base URL directions dan geocoding ORS. |
| `OPEN_METEO_BASE_URL`, `PETABENCANA_BASE_URL` | Endpoint resmi | Sumber cuaca dan banjir. |
| `RUAS_CERTIFICATION_GUIDE_VERSION`, `RUAS_CERTIFICATION_GUIDE_URL` | Kosong | Versi dan URL PDF panduan pelapor. Kosong: panduan dan sertifikasi `503`. |
| `PAYMENT_WEBHOOK_SECRET` | Kosong | Secret HMAC webhook pembayaran, minimal 32 karakter. Kosong: checkout dan webhook `503`. |

Compose membaca variabel di atas dari environment shell atau `backend/.env` ketika dijalankan dari `backend/`. Gunakan `backend/.env.example` sebagai acuan. Untuk Python langsung, ekspor variabel melalui shell. Volume Compose dipasang di `/app/data` dan image core service berjalan dengan UID/GID `10001:10001`. Image memasang dependency runtime dengan wheel, tanpa compiler atau dependency pengujian.

Contoh request, response, dan status HTTP tersedia di [Kontrak API](../../docs/api/README.md). Panduan CLI, limit login, dan model token tersedia di [Modul Identity](src/modules/identity/README.md).

## Perubahan v1.0.0

- Laporan digabung menjadi kejadian dengan status dari bobot pelapor dan konfirmasi warga. Endpoint verifikasi ADMIN dihapus dan diganti moderasi (keputusan kejadian diperdebatkan, hapus spam, blokir akun), semuanya dengan alasan di `moderation_logs`.
- Login email, registrasi publik dengan nama akun privat, refresh token bergilir, ganti password, dan reset password lewat CLI.
- Modul baru: kredibilitas pelapor, data lingkungan, rekomendasi rute dan Risk API, serta langganan Plus.
- ADMIN hanya memoderasi: fitur pengguna (melapor, konfirmasi, Plus, rute tersimpan, peringatan, penilaian lari, sertifikasi) mengembalikan `403` untuk akun ADMIN.
- Laporan dan konfirmasi hanya diterima dari pengirim dalam 300 m dari kejadian (fix GPS di `position`, tidak disimpan). Detail kejadian memuat `is_mine`. Pencarian tempat mendapat `GET /api/places/autocomplete` untuk saran saat mengetik.
- Migrasi aditif dan idempoten saat startup; data lama tetap utuh. Compose memakai tag `ruas-core:1.0.0`. Langkah upgrade STB ada di [deployment](../../docs/deployment/README.md#upgrade-ke-v100), dan aturan domain di [aturan domain](../../docs/ddd/reporting-and-routing.md).
