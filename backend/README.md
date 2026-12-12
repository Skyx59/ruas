# RUAS Backend v1.0.0

RUAS (Risk-Aware Urban Route Recommendation System) membantu warga memilih perjalanan yang lebih aman berdasarkan kondisi jalan terkini. Backend ini berisi core RUAS (FastAPI) dan gateway Nginx, dan berjalan di STB di belakang Cloudflare Tunnel. Dokumen ini juga tersedia sebagai `README.pdf`.

## Arsitektur

```text
Mobile RUAS / mitra ── HTTPS ── Cloudflare Tunnel ── STB
                                                      └── gateway (Nginx :80, rate limit)
                                                            └── core-service (FastAPI, Python 3.12)
                                                                  ├── SQLite (volume core-data)
                                                                  ├── foto laporan (volume core-photos, total 2 GB)
                                                                  └── adapter: openrouteservice, Open-Meteo, PetaBencana, QRIS tiruan

Layanan integrasi (di luar STB) ── LumiSeal (penilaian sertifikasi)
        └── hasil sertifikasi → core (X-API-Key jenis integrasi)
```

- Core adalah monolit modular dengan 6 bounded context: Identity and Access, Road Condition, Contributor Credibility, Route Recommendation, Environmental Data, Subscription and Billing.
- Ringan untuk STB 2 GB: tanpa scheduler, tanpa mesin routing lokal, cache di SQLite. Core dibatasi 0,5 CPU dan 256 MiB, gateway 0,25 CPU dan 64 MiB.
- Container `tunnel` (cloudflared) opsional lewat profil Compose `tunnel`, memakai `TUNNEL_TOKEN` dari `.env`.

## Akses

| Item | Nilai |
| --- | --- |
| Base URL | `https://antislop.stei.fun/api` |
| Swagger UI | `https://antislop.stei.fun/api/docs` |
| OpenAPI | `https://antislop.stei.fun/api/openapi.json` |
| Layanan integrasi | `https://antislop-int.stei.fun/api` |

| Cara autentikasi | Dipakai untuk |
| --- | --- |
| Tanpa header | Endpoint publik (health, kejadian, cuaca, banjir, evaluasi rute) |
| `Authorization: Bearer <access_token>` | Pengguna aplikasi. Didapat dari `POST /auth/token`, berlaku 30 menit, diperbarui lewat `POST /auth/refresh` |
| `X-API-Key: <key>` | Kelompok mitra (Risk API) dan layanan integrasi. Key dibuat ADMIN RUAS; hubungi tim RUAS untuk meminta key |

Aturan umum:

- Error selalu `{"error": {"code", "message", "issues"}}`. `429` membawa header `Retry-After` (detik).
- Gateway membatasi per IP: semua `/api/` 10 request/detik (lonjakan 40), `POST /routes/evaluate` 12 request/menit (lonjakan 6).
- Sumber pihak ketiga yang belum dikonfigurasi menjawab `503` dengan `code` `CONTRACT_UNAVAILABLE`, tanpa data tiruan.
- Waktu ISO 8601 dengan zona. Koordinat derajat desimal.

## Daftar endpoint

Akses: P = publik, L = login (token), U = USER (bukan ADMIN), A = ADMIN, K = X-API-Key.

| Method | Path | Akses | Fungsi |
| --- | --- | --- | --- |
| GET | `/health` | P | Status server |
| POST | `/auth/register` | P | Daftar akun (email, password 12–128, nama) |
| POST | `/auth/token` | P | Login (form OAuth2, `username` = email) |
| POST | `/auth/refresh`, `/auth/logout` | P | Perpanjang sesi, keluar |
| GET, PATCH | `/auth/me` | L | Akun sendiri, ganti nama |
| POST | `/auth/me/password` | L | Ganti password |
| GET | `/auth/me/profile` | L | Statistik, tingkat, paket |
| POST | `/road-reports` | U | Kirim laporan dengan posisi GPS (radius saksi 300 m) |
| GET | `/road-reports`, `/road-reports/{id}` | P | Daftar dan detail laporan |
| GET | `/road-reports/mine` | L | Riwayat laporan sendiri |
| GET | `/road-reports/rules` | P | Aturan radius dan akurasi GPS |
| POST | `/road-reports/{id}/photo` | U | Unggah foto JPEG ≤ 500 KB |
| GET | `/road-reports/{id}/photo` | P | Foto laporan (kejadian aktif) |
| PATCH | `/road-reports/{id}/moderation` | A | Tandai spam |
| GET | `/incidents`, `/incidents/{id}` | P | Kejadian gabungan laporan beserta status |
| POST | `/incidents/{id}/confirmations` | U | Konfirmasi warga (masih terjadi / sudah selesai) |
| PATCH | `/incidents/{id}/resolution` | A | Putuskan kejadian `disputed` |
| GET | `/credibility/me` | L | Tingkat pelapor, kuota, progres |
| GET | `/credibility/guide` | P | Versi dan URL PDF panduan pelapor |
| GET | `/credibility/guide/pdf` | P | PDF Panduan Pelaporan RUAS versi 1.0 |
| POST | `/credibility/certifications` | K | Hasil sertifikasi dari layanan integrasi |
| GET | `/environment/weather` | P | Cuaca per jam (Open-Meteo) |
| GET | `/environment/floods` | P | Laporan banjir PetaBencana 6 jam terakhir |
| GET | `/places/search`, `/places/autocomplete` | L | Cari tempat (ORS) |
| POST | `/routes/evaluate` | P | Rute alternatif dengan ETA dan skor risiko, termasuk rute memutar yang menghindari kejadian |
| GET | `/road-risks` | L atau K | Risk API: risiko area pada jam tertentu |
| GET, POST, DELETE | `/saved-routes` | U | Rute tersimpan (Gratis 1, Plus 10) |
| GET | `/alerts` | U (Plus) | Peringatan risiko rute tersimpan |
| POST | `/running/assess` | U | Penilaian risiko lari dan saran jam |
| GET | `/plans` | P | Paket Gratis dan Plus |
| POST | `/subscriptions/checkout` | U | Pembayaran Plus (QRIS tiruan) |
| GET | `/subscriptions/me` | L | Status langganan |
| POST | `/payments/webhook` | HMAC | Notifikasi pembayaran |
| GET | `/developer/usage` | K | Pemakaian kuota API key hari ini |
| GET | `/admin/moderation-queue` | A | Kejadian diperdebatkan dan akun berisiko |
| PATCH | `/admin/users/{id}/status` | A | Blokir atau aktifkan akun |
| GET, POST, DELETE | `/admin/api-keys` | A | Kelola API key (mitra, bisnis, integrasi) |

Field lengkap ada di Swagger UI dan `docs/api/README.md`.

## Contoh request

Login lalu memakai token:

```sh
curl -X POST -d "username=<EMAIL>&password=<PASSWORD>" https://antislop.stei.fun/api/auth/token
# → {"access_token": "...", "refresh_token": "...", "token_type": "bearer", ...}

curl -H "Authorization: Bearer <TOKEN>" https://antislop.stei.fun/api/credibility/me
```

Kirim laporan dari lokasi kejadian:

```sh
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"latitude":-6.9147,"longitude":107.6098,"incident_type":"flood","severity":"medium",
       "description":"Genangan setinggi mata kaki",
       "position":{"latitude":-6.9149,"longitude":107.6099,"accuracy_meters":12}}' \
  https://antislop.stei.fun/api/road-reports
# → 201, memuat incident_id dan incident_status
```

Evaluasi rute (publik):

```sh
curl -X POST -H "Content-Type: application/json" \
  -d '{"origin":{"latitude":-6.9147,"longitude":107.6098},
       "destination":{"latitude":-6.9026,"longitude":107.6188},
       "mode":"driving","preference":"safest"}' \
  https://antislop.stei.fun/api/routes/evaluate
# → routes[]: eta_seconds, distance_meters, risk_score, risk_level, hazards, reasons, avoids_hazards, geometry
```

Risk API untuk mitra:

```sh
curl -H "X-API-Key: <API_KEY>" \
  "https://antislop.stei.fun/api/road-risks?lat=-6.9147&lon=107.6098&radius=2000&at=2026-12-10T06:00:00%2B07:00"
```

Banjir di sekitar titik:

```sh
curl "https://antislop.stei.fun/api/environment/floods?lat=-6.9147&lon=107.6098&radius=5000"
```

Contoh lain (44 perintah) ada di `docs/api/panduan-cepat.md`.

## Menjalankan

```sh
cd backend
cp .env.example .env            # isi RUAS_JWT_SECRET dan PAYMENT_WEBHOOK_SECRET (openssl rand -hex 32)
docker compose up -d --build --wait
curl -fsS http://127.0.0.1/api/health
docker compose --profile tunnel up -d   # opsional: tunnel di dalam Compose, perlu TUNNEL_TOKEN
```

Membuat akun ADMIN:

```sh
docker compose exec core-service python -m src.modules.identity.cli admin.ruas --role ADMIN \
  --email <EMAIL_ADMIN> --display-name "Admin RUAS"
```

Prosedur deploy STB ada di `docs/deployment/README.md`, dan hasil tes di `docs/testing/README.md`.
