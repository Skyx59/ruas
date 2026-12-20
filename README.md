# ruas
RUAS - Risk-Aware Urban Route Recommendation System

RUAS membantu warga memilih perjalanan yang lebih aman berdasarkan kondisi jalan terkini. Warga melaporkan banjir, kemacetan, dan hambatan. Laporan sejenis digabung menjadi kejadian yang statusnya ditentukan bobot pelapor dan konfirmasi warga. Rute dari openrouteservice kemudian dinilai risikonya terhadap kejadian aktif dan cuaca pada jam pengguna melintas. ETA dan risiko ditampilkan terpisah, beserta alasannya.

## Status v1.0.0

| Bagian | Isi |
| --- | --- |
| Core RUAS (`backend/`) | 6 bounded context: Identity and Access, Road Condition, Contributor Credibility, Route Recommendation, Environmental Data, Subscription and Billing. Termasuk foto laporan, antrean moderasi, `/environment/floods`, rute memutar yang menghindari kejadian, dan PDF Panduan Pelaporan. 408 tes lulus |
| Gateway (`backend/gateway/`) | Nginx dengan rate limit per IP asli (`CF-Connecting-IP`): 10 request/detik untuk `/api/`, 12 request/menit untuk `/api/routes/evaluate`. Batas lewat menjawab `429` JSON dengan `Retry-After` |
| Layanan integrasi (`integration/`) | Sertifikasi pelapor lewat Partner API LumiSeal `/v1` (sesi mitra dengan API key), di luar STB: pengguna menjelaskan materi ke siswa virtual, LumiSeal menilai, dan skor `overall` ≥ 75 berarti lulus. 47 tes lulus |
| Mobile (`mobile/`) | Expo SDK 58: tab Home, Peta, Lapor, Rute Saya, Profil, serta layar P1 dan P2 sesuai Figma [RUAS · Final](https://www.figma.com/design/OuhT7b8hjin2ERRz6mVqwy?node-id=74-177). Klien API terpusat di `src/services/ApiService.js`. 90 tes Jest lulus |

Mitra: [LumiSeal](docs/integration/lumiseal.md) dipakai untuk sertifikasi, dan [TrainTracker](docs/integration/traintracker.md) (`/partners/outdoor-profile`) untuk saran jam lari aman. Kelompok TrainTracker memakai Risk API RUAS.

## Tautan

| Item | Tautan |
| --- | --- |
| Microservice (STB) | `https://antislop.stei.fun/api` · Swagger `https://antislop.stei.fun/api/docs` |
| Layanan integrasi (di luar STB) | `https://antislop-int.stei.fun/api` |
| Dokumentasi backend | [`backend/README.pdf`](backend/README.pdf) |
| APK | `Aplikasi_Release.apk`: https://expo.dev/accounts/rezkymhbs-team/projects/ruas/builds/58acd223-3905-4888-ae1c-4a1f42783a0c |
| Video | _isi link YouTube_ |

## Arsitektur

```text
Mobile RUAS ── HTTPS ── Cloudflare Tunnel ── STB: Nginx :80 ── core RUAS (FastAPI) ── SQLite + foto (volume)
     │                                                              │
     │                                                              ├── openrouteservice, Open-Meteo, PetaBencana (adapter)
     │                                                              └── QRIS tiruan (adapter penyedia)
     ├── HTTPS ── layanan integrasi (antislop-int, di luar STB) ── LumiSeal
     │                         └── hasil sertifikasi → core (X-API-Key integrasi)
     └── HTTPS ── TrainTracker (token pengguna, tidak lewat RUAS)

Kelompok mitra ── X-API-Key ── Risk API core (GET /api/road-risks)
```

Core adalah monolit modular (Python 3.12, FastAPI, Pydantic v2, SQLite) yang dibuat ringan untuk STB 2 GB: tanpa scheduler, tanpa mesin routing lokal, dan cache di SQLite. Compose membatasi core ke 0,5 CPU dan 256 MiB, gateway ke 0,25 CPU dan 64 MiB, serta container tunnel opsional (profil `tunnel`) ke 0,25 CPU dan 128 MiB. Rancangan domain ada di [DDD](docs/ddd/README.md), dan aturannya di [aturan domain](docs/ddd/reporting-and-routing.md).

## Struktur repository

```text
ruas/
├── backend/
│   ├── core-service/          # FastAPI: src/modules/{identity, moderation, road_conditions, credibility,
│   │                          #   environment, route_recommendation, billing}, tests/
│   ├── gateway/default.conf   # Nginx
│   ├── docker-compose.yml
│   └── .env.example
├── integration/               # layanan sertifikasi LumiSeal (di luar STB)
├── mobile/                    # Expo SDK 58 (JavaScript)
└── docs/                      # api, ddd, integration, testing, deployment
```

## Menjalankan core RUAS

Dengan Docker, dari `backend/`:

```sh
cd backend
cp .env.example .env          # lewati bila .env sudah ada
# isi RUAS_JWT_SECRET (wajib) dan PAYMENT_WEBHOOK_SECRET dengan: openssl rand -hex 32
# isi ORS_API_KEY untuk rute; kosong berarti endpoint rute menjawab 503 CONTRACT_UNAVAILABLE
docker compose up -d --build --wait
curl -fsS http://127.0.0.1/api/health      # {"status":"ok"}
```

Swagger UI tersedia di `http://127.0.0.1/api/docs`. Buat akun ADMIN lewat CLI (akun USER bisa mendaftar dari aplikasi):

```sh
docker compose exec core-service python -m src.modules.identity.cli admin.ruas --role ADMIN --email admin@example.com --display-name "Admin RUAS"
```

Tanpa Docker dan tes: lihat [README core service](backend/core-service/README.md). Semua variabel env ada di `backend/.env.example`, dan penjelasannya di [deployment](docs/deployment/README.md#upgrade-ke-v100).

## Menjalankan layanan integrasi

Dari `integration/`. Isi `RUAS_INTEGRATION_API_KEY` dengan API key jenis `integrasi` yang dibuat ADMIN di core (`POST /api/admin/api-keys`), dan `LUMISEAL_API_KEY` dengan API key mitra dari kelompok LumiSeal.

```sh
cd integration
cp .env.example .env
docker compose up -d --build
curl -fsS http://127.0.0.1:8100/api/health
```

Detail alur, konfigurasi, dan status kontrak LumiSeal ada di [README integrasi](integration/README.md).

## Menjalankan mobile

```sh
cd mobile
npm ci
cp .env.example .env          # base URL core, layanan integrasi, dan TrainTracker
npx expo start --clear
```

Buka di Expo Go (SDK 58). `GOOGLE_MAPS_ANDROID_API_KEY` hanya dibutuhkan untuk build Android dan dibaca `app.config.js`. Detailnya ada di [README mobile](mobile/README.md).

## Tes

```sh
cd backend/core-service && .venv/bin/python -m pytest -q
cd integration && .venv/bin/python -m pytest -q
cd mobile && npm test
```

Daftar tes, hasil, dan hal yang belum diuji ada di [laporan testing](docs/testing/README.md).

## Dokumentasi

- [README backend](backend/README.md) (juga `backend/README.pdf`) dan [README layanan integrasi](integration/README.md) (juga `integration/README.txt`).
- [Kontrak API v1.0.0](docs/api/README.md), termasuk perubahan dari Tugas 2 (verifikasi ADMIN diganti moderasi dan konfirmasi warga).
- [DDD](docs/ddd/README.md) dan [aturan domain](docs/ddd/reporting-and-routing.md).
- [Integrasi antarkelompok](docs/integration/README.md): [LumiSeal](docs/integration/lumiseal.md), [TrainTracker](docs/integration/traintracker.md), dan [handoff mobile](docs/integration/mobile-handoff.md).
- [Deployment STB](docs/deployment/README.md) dan [laporan testing](docs/testing/README.md).
- [Panduan Pelaporan RUAS](docs/panduan/panduan-pelaporan-ruas.md), materi Sertifikasi Pelapor.

## Aturan keamanan repo

- Tidak ada secret di repo. Semua key lewat `.env`, dan `.env.example` hanya berisi placeholder.
- Nilai `EXPO_PUBLIC_*` terbaca di bundle aplikasi, jadi hanya berisi base URL.
- Token RUAS tidak dikirim ke mitra, dan token mitra tidak dikirim ke RUAS.
