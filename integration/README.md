# RUAS Integration Service

Layanan kecil untuk sertifikasi pelapor RUAS lewat LumiSeal. Target domain `https://antislop-int.stei.fun`. Layanan ini **tidak dijalankan di STB**: STB hanya menjalankan core RUAS, dan layanan ini menghubungi core lewat URL publiknya.

## Alur

1. Aplikasi mobile memanggil `POST /api/certifications/sessions` dengan access token RUAS.
2. Layanan memvalidasi token lewat `GET /api/auth/me` di core, mengambil versi dan URL PDF panduan dari `GET /api/credibility/guide`, dan memeriksa status sertifikasi akun di `GET /api/credibility/me`.
3. Layanan membuat sesi LumiSeal dengan PDF panduan, lalu mengembalikan tautan sesi. Peserta dikenali LumiSeal hanya dengan ID akun RUAS, tanpa email atau nama.
4. Setelah sesi selesai, LumiSeal mengirim `POST /api/webhooks/lumiseal`. Tanda tangannya diverifikasi, lalu hasilnya diteruskan ke `POST /api/credibility/certifications` di core dengan API key integrasi. Core yang menentukan lulus atau tidak dan menyimpan skor, status lulus, ID sesi, dan versi panduan.
5. Bila webhook tidak tersedia, mobile memanggil `GET /api/certifications/sessions/{id}`. Layanan membaca status dari LumiSeal dan meneruskan hasil yang sudah selesai ke core. Core idempoten per ID sesi, jadi hasil yang diteruskan dua kali (webhook dan pengecekan status) tetap tercatat sekali.

Layanan ini hanya menyimpan pemetaan sesi ke akun (`session_id`, `user_id`, versi panduan, tautan sesi, waktu dibuat, dan waktu diteruskan) di SQLite. Skor tidak disimpan di sini.

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/health` | Publik | `{"status": "ok"}` bila penyimpanan siap, `503` bila tidak (sama dengan core). Konfigurasi yang belum diisi (LumiSeal, API key core) dicatat sebagai peringatan di log saat layanan mulai, bukan di respons publik |
| POST `/api/certifications/sessions` | Token RUAS | `201` sesi baru; `200` bila sesi yang belum selesai untuk versi panduan yang sama dibuat kurang dari 30 menit lalu (dipakai ulang); `409` bila akun sudah tersertifikasi untuk versi panduan ini atau jeda 24 jam setelah gagal belum lewat |
| GET `/api/certifications/sessions/{id}` | Token RUAS, pemilik sesi | Status `pending`, `completed`, atau `cancelled`, serta hasil dari core bila sudah selesai |
| POST `/api/webhooks/lumiseal` | Tanda tangan LumiSeal | Meneruskan hasil ke core. `503` bila core tidak bisa dihubungi, agar LumiSeal mengirim ulang |

Format error sama dengan core: `{"error": {"code", "message", "issues"}}`.

| Kondisi | Respons |
| --- | --- |
| LumiSeal belum dikonfigurasi atau kontraknya belum dipastikan | `503 CONTRACT_UNAVAILABLE` |
| Panduan sertifikasi belum dikonfigurasi di core | `503 CONTRACT_UNAVAILABLE` (pesan dari core) |
| `RUAS_INTEGRATION_API_KEY` kosong | `503 CONTRACT_UNAVAILABLE` saat meneruskan hasil |
| Core tidak bisa dihubungi | `503 service_unavailable` |
| Core menolak API key integrasi | `502 bad_gateway` |
| Core menolak hasil (versi panduan berubah, jeda 24 jam, akun tidak ada) | `409 conflict` dengan pesan dari core |

## Kontrak LumiSeal

Bagian yang **sudah pasti** (dari rancangan RUAS):

- Sesi dibuat dengan PDF panduan versi yang berlaku di core.
- Hasil yang dibutuhkan core: ID sesi, skor 0–100, dan daftar miskonsepsi. Konsep kunci RUAS adalah `incident_type` dan `severity`.
- Hasil dikirim lewat webhook bertanda tangan. Pengecekan status sesi tersedia sebagai cadangan.

Yang **sudah diketahui** dari LumiSeal (dicek 4 Desember 2026):

- Laporan DDD LumiSeal (Tugas 1) menyebut REST API `/api/v1` berformat JSON dengan API key, pencatatan penggunaan, dan pembatasan laju. Sesi dibuat dari topik, tujuan belajar, PDF yang diunggah, dan mode kesulitan. Asesmen berisi skor 0–100, miskonsepsi, konsep yang perlu dipelajari lagi, dan rekomendasi. Laporan itu tidak memuat path, field, header API key, atau webhook.
- Repo publik LumiSeal masih prototipe v0.2 (`https://navyseal.stei.site/api`). Endpoint-nya hanya `GET /health`, `POST /student/reply`, dan `POST /assessment/evaluate`, dan server tidak menyimpan sesi. Belum ada `/api/v1`, API key, ID sesi, unggah PDF, maupun webhook. Pada pengecekan, server menjawab HTTP 530 (tunnel Cloudflare tidak terhubung).
- Karena itu layanan ini tidak dipasangkan ke prototipe v0.2. Kontrak ditunggu sampai `/api/v1` dengan API key tersedia dan servernya aktif.

Bagian yang **masih ditunggu** ditandai `TODO(LumiSeal)` di [`src/lumiseal.py`](src/lumiseal.py):

- Path dan method pembuatan sesi serta status sesi.
- Cara mengirim API key.
- Nama field request dan response, termasuk ID sesi dan tautan sesi.
- Daftar status sesi, skala skor, dan kode konsep miskonsepsi.
- Skema tanda tangan webhook (header, algoritma, secret) dan bentuk body webhook.
- Masa berlaku sesi. Jendela pakai ulang 30 menit di `src/constants.py` adalah nilai awal usulan.

Selama kontrak belum pasti, `LumiSealAdapter` menjawab `CONTRACT_UNAVAILABLE`, bahkan setelah `LUMISEAL_BASE_URL` dan `LUMISEAL_API_KEY` diisi. Tidak ada request yang dikirim ke LumiSeal dan tidak ada data tiruan. Setelah kontrak tersedia, isi empat metode adapter (`create_session`, `get_session`, `verify_webhook`, `parse_webhook`). Bagian lain layanan tidak perlu diubah.

## Konfigurasi

Salin `.env.example` menjadi `.env`, lalu isi nilainya. Jangan commit `.env`.

| Variabel | Keterangan |
| --- | --- |
| `INTEGRATION_PUBLIC_URL` | URL publik layanan ini; alamat webhook = `{URL}/api/webhooks/lumiseal` |
| `RUAS_CORE_BASE_URL` | Core RUAS dengan prefix `/api` (bawaan `https://antislop.stei.fun/api`) |
| `RUAS_INTEGRATION_API_KEY` | API key jenis `integrasi` dari `POST /api/admin/api-keys` di core |
| `LUMISEAL_BASE_URL`, `LUMISEAL_API_KEY` | Dari LumiSeal; kosong = `503 CONTRACT_UNAVAILABLE` |
| `INTEGRATION_PORT` | Port localhost untuk tunnel atau reverse proxy (bawaan 8100) |
| `INTEGRATION_LOG_LEVEL` | Bawaan `INFO` |

Membuat API key integrasi di core (sebagai ADMIN):

```bash
curl -X POST https://antislop.stei.fun/api/admin/api-keys \
  -H "Authorization: Bearer <token-admin>" -H "Content-Type: application/json" \
  -d '{"name": "Layanan integrasi", "kind": "integrasi", "reason": "Penerusan hasil LumiSeal"}'
```

Key hanya ditampilkan sekali di respons. Simpan di `.env` sebagai `RUAS_INTEGRATION_API_KEY`.

## Menjalankan

Dengan Docker (port hanya terbuka di localhost; arahkan Cloudflare Tunnel atau reverse proxy HTTPS untuk `antislop-int.stei.fun` ke port ini):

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

Tes memakai tiruan core dan tiruan LumiSeal di `tests/conftest.py`. Tiruan LumiSeal hanya ada di tes untuk menguji alur. Itu bukan kontrak LumiSeal.
