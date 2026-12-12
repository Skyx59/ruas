# RUAS Integration Service

Layanan kecil untuk **Sertifikasi Pelapor RUAS lewat LumiSeal**. Target domain `https://antislop-int.stei.fun`. Layanan ini **tidak dijalankan di STB**: STB hanya menjalankan core RUAS, dan layanan ini menghubungi core lewat URL publiknya.

## Alur

LumiSeal adalah aplikasi *learning by teaching* milik kelompok lain: pengguna menjelaskan materi kepada murid AI bernama Lumi, lalu penjelasannya dinilai. RUAS memakainya agar pelapor membuktikan paham cara melapor yang baik.

1. Mobile memanggil `POST /api/certifications/sessions` dengan access token RUAS.
2. Layanan ini memvalidasi token ke core (`GET /api/auth/me`), mengambil versi dan PDF panduan (`GET /api/credibility/guide`), dan memeriksa status sertifikasi akun (`GET /api/credibility/me`).
3. Layanan membuka **sesi mitra** di LumiSeal (`POST /v1/sessions`, header `X-API-Key`) dengan topik, tujuan belajar, versi dan PDF panduan, konsep kunci `incident_type` dan `severity`, serta masa berlaku 60 menit. Layanan juga meminta sapaan pembuka Lumi lewat `POST /v1/student/reply` dan menampilkannya di awal transkrip; bila gagal, sesi tetap berjalan tanpa sapaan.
4. Setiap penjelasan pelapor (`POST /api/certifications/sessions/{id}/messages`) diteruskan ke `POST /v1/sessions/{id}/reply`. LumiSeal menyimpan transkrip dan mengembalikannya bersama pertanyaan lanjutan Lumi; salinannya disimpan di sini.
5. Saat pelapor selesai (`POST /api/certifications/sessions/{id}/finish`), layanan memanggil `POST /v1/sessions/{id}/complete`. LumiSeal menilai sesi dan mengembalikan skor beserta penilaiannya, lalu skor `overall` diteruskan ke core (`POST /api/credibility/certifications`, API key `integrasi`) dengan ID sesi LumiSeal sebagai `session_id`.
6. Core memutuskan hasilnya: **lulus bila skor minimal 75**. Masukan LumiSeal (miskonsepsi, `misconceptionCodes`, konsep yang perlu diperdalam, rekomendasi) dikembalikan ke aplikasi sebagai umpan balik dan tidak memengaruhi kelulusan.

Skor selalu dibaca server ini dari LumiSeal, sehingga aplikasi tidak bisa mengirim skornya sendiri. LumiSeal tidak menerima identitas pelapor: hanya `participantRef` acak per sesi, topik, tujuan belajar, dan teks penjelasan. Webhook LumiSeal (`callbackUrl`) tidak dipakai karena hasil sudah ada di respons `complete`.

Layanan ini menyimpan pemilik sesi, versi panduan, status, masa berlaku, dan salinan transkrip di SQLite, sehingga membaca sesi tidak memakai kuota LumiSeal. Skor tidak disimpan di sini; core menyimpan skor, status lulus, ID sesi, dan versi panduan.

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/health` | Publik | `{"status": "ok"}` bila penyimpanan siap, `503` bila tidak |
| POST `/api/certifications/sessions` | Token RUAS | `201` sesi mitra LumiSeal baru (ID `psess_...`, sapaan pembuka Lumi bila tersedia, `expires_at`). `200` bila akun masih punya sesi aktif yang belum kedaluwarsa untuk versi panduan yang sama (dipakai ulang). `409` bila akun sudah tersertifikasi untuk versi ini atau jeda 24 jam setelah gagal belum lewat |
| GET `/api/certifications/sessions/{id}` | Token RUAS, pemilik | Sesi dan transkripnya |
| POST `/api/certifications/sessions/{id}/messages` | Token RUAS, pemilik | Body `{"text": "..."}` (1–1.000 karakter). Mengembalikan sesi dengan pertanyaan lanjutan Lumi. Paling banyak 12 penjelasan per sesi; sesi kedaluwarsa `409` |
| POST `/api/certifications/sessions/{id}/finish` | Token RUAS, pemilik | Minimal 2 penjelasan. Mengembalikan `certification` (hasil dari core) dan `feedback` (penilaian LumiSeal, termasuk `misconception_codes`) |

Format error sama dengan core: `{"error": {"code", "message", "issues"}}`.

| Kondisi | Respons |
| --- | --- |
| `LUMISEAL_BASE_URL` atau `LUMISEAL_API_KEY` kosong | `503 CONTRACT_UNAVAILABLE` |
| LumiSeal tidak bisa dihubungi | `503 service_unavailable`; transkrip tidak berubah, pelapor bisa mencoba lagi |
| Kuota harian API key LumiSeal habis (`429` dari LumiSeal) | `503 service_unavailable` |
| LumiSeal menolak API key, permintaan, atau responsnya tidak dikenali | `502 bad_gateway` |
| Sesi kedaluwarsa, dibatalkan, atau tidak ada lagi di LumiSeal | `409 conflict`; pelapor memulai sesi baru |
| Panduan sertifikasi belum dikonfigurasi di core | `503 CONTRACT_UNAVAILABLE` (pesan dari core) |
| `RUAS_INTEGRATION_API_KEY` kosong | `503 CONTRACT_UNAVAILABLE` saat menyelesaikan sesi |
| Core tidak bisa dihubungi saat menyelesaikan sesi | `503`; sesi tetap aktif dan bisa diselesaikan ulang. LumiSeal mengembalikan hasil yang sama untuk sesi yang sudah dinilai |
| Core menolak API key integrasi | `502 bad_gateway` |
| Core menolak hasil (versi panduan berubah, jeda 24 jam, akun tidak ada) | `409 conflict` dengan pesan dari core |

Batas sesi (panjang pesan, jumlah penjelasan, masa berlaku sesi LumiSeal, batas tunggu) adalah nilai awal usulan di `src/constants.py`.

## Kontrak LumiSeal

Partner API `/v1` dari OpenAPI LumiSeal 0.4.0 (`https://navyseal.stei.site/api/docs`), dicek dan diuji langsung pada 9 Desember 2026. Detail ada di [docs/integration/lumiseal.md](../docs/integration/lumiseal.md).

- Semua panggilan memakai header `X-API-Key` (key mitra dari kelompok LumiSeal, kuota 1.000 request per hari).
- `POST /v1/sessions` → sesi `pending` dengan `id`, `sessionUrl`, `expiresAt`, dan `messages` kosong.
- `POST /v1/student/reply` dengan transkrip kosong → `{text, replyType}`, dipakai sebagai sapaan pembuka Lumi.
- `POST /v1/sessions/{id}/reply` `{text}` → `{reply: {text, replyType}, session}`.
- `POST /v1/sessions/{id}/complete` → sesi `completed` dengan `score`, `assessment` (`overall`, `conceptualAccuracy`, `completeness`, `clarity`, `useOfExamples`, `misconceptions[]`, `conceptsToImprove[]`, `recommendations[]`) dan `misconceptionCodes`. Bisa dipanggil ulang dengan hasil yang sama.
- Error `{"error": "<teks>"}`: `401` key salah, `404` sesi tidak ada, `409` sesi tidak lagi `pending`, `429` kuota habis.

Pemanggilan LumiSeal hanya ada di [`src/lumiseal.py`](src/lumiseal.py).

## Konfigurasi

Salin `.env.example` menjadi `.env`, lalu isi nilainya. Jangan commit `.env`.

| Variabel | Keterangan |
| --- | --- |
| `RUAS_CORE_BASE_URL` | Core RUAS dengan prefix `/api` (bawaan `https://antislop.stei.fun/api`) |
| `RUAS_INTEGRATION_API_KEY` | API key jenis `integrasi` dari `POST /api/admin/api-keys` di core |
| `LUMISEAL_BASE_URL` | `https://navyseal.stei.site/api`; kosong = `503 CONTRACT_UNAVAILABLE` |
| `LUMISEAL_API_KEY` | API key mitra dari kelompok LumiSeal (`ls_live_...`); kosong = `503 CONTRACT_UNAVAILABLE` |
| `INTEGRATION_PORT` | Port localhost untuk tunnel atau reverse proxy (bawaan 8100) |
| `INTEGRATION_LOG_LEVEL` | Bawaan `INFO` |

Membuat API key integrasi di core (sebagai ADMIN):

```bash
curl -X POST https://antislop.stei.fun/api/admin/api-keys \
  -H "Authorization: Bearer <token-admin>" -H "Content-Type: application/json" \
  -d '{"name": "Layanan integrasi", "kind": "integrasi", "reason": "Penerusan hasil sertifikasi LumiSeal"}'
```

Key hanya ditampilkan sekali di respons. Simpan di `.env` sebagai `RUAS_INTEGRATION_API_KEY`.

## Menjalankan

Dengan Docker (port hanya terbuka di localhost; arahkan Cloudflare Tunnel `antislop-int.stei.fun` ke port ini):

```bash
cd integration
cp .env.example .env
docker compose up -d --build
curl -fsS http://127.0.0.1:8100/api/health
```

Tanpa Docker:

```bash
cd integration
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn src.main:create_app --factory --port 8100
```

Swagger UI tersedia di `/api/docs`.

## Tes

```bash
.venv/bin/python -m pytest -q
```

Tes memakai tiruan HTTP core dan tiruan HTTP Partner API LumiSeal `/v1` di `tests/conftest.py`, berbentuk sama dengan OpenAPI LumiSeal 0.4.0 dan respons yang diamati saat uji langsung.
