# RUAS Integration Service

Layanan kecil untuk **Sertifikasi Pelapor RUAS lewat LumiSeal**. Target domain `https://antislop-int.stei.fun`. Layanan ini **tidak dijalankan di STB**: STB hanya menjalankan core RUAS, dan layanan ini menghubungi core lewat URL publiknya.

## Alur

LumiSeal adalah aplikasi *learning by teaching* milik kelompok lain: pengguna menjelaskan materi kepada murid AI bernama Lumi, lalu penjelasannya dinilai. RUAS memakainya agar pelapor membuktikan paham cara melapor yang baik.

1. Mobile memanggil `POST /api/certifications/sessions` dengan access token RUAS.
2. Layanan ini memvalidasi token ke core (`GET /api/auth/me`), mengambil versi panduan (`GET /api/credibility/guide`), dan memeriksa status sertifikasi akun (`GET /api/credibility/me`).
3. Layanan membuka sesi dan meminta pertanyaan pembuka Lumi (`POST /student/reply` di LumiSeal dengan transkrip kosong).
4. Setiap penjelasan pelapor (`POST /api/certifications/sessions/{id}/messages`) diteruskan ke LumiSeal bersama seluruh transkrip, dan pertanyaan lanjutan Lumi ditambahkan ke transkrip.
5. Saat pelapor selesai (`POST /api/certifications/sessions/{id}/finish`), layanan ini meminta penilaian LumiSeal (`POST /assessment/evaluate`) atas transkrip yang tersimpan di server, lalu meneruskan skor `overall` ke core (`POST /api/credibility/certifications`, API key `integrasi`).
6. Core memutuskan hasilnya: **lulus bila skor minimal 75**. Masukan LumiSeal (miskonsepsi, konsep yang perlu diperdalam, rekomendasi) dikembalikan ke aplikasi sebagai umpan balik dan tidak memengaruhi kelulusan.

Skor selalu berasal dari LumiSeal yang dipanggil oleh server ini dengan transkrip yang tersimpan, sehingga aplikasi tidak bisa mengirim skornya sendiri. LumiSeal tidak menerima identitas pelapor: hanya ID sesi acak, topik, tujuan belajar, dan teks penjelasan.

Layanan ini menyimpan sesi (pemilik, versi panduan, status, transkrip) di SQLite. Skor tidak disimpan di sini; core menyimpan skor, status lulus, ID sesi, dan versi panduan.

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/health` | Publik | `{"status": "ok"}` bila penyimpanan siap, `503` bila tidak |
| POST `/api/certifications/sessions` | Token RUAS | `201` sesi baru dengan pertanyaan pembuka Lumi. `200` bila sesi aktif untuk versi panduan yang sama punya aktivitas dalam 30 menit terakhir (dipakai ulang). `409` bila akun sudah tersertifikasi untuk versi ini atau jeda 24 jam setelah gagal belum lewat |
| GET `/api/certifications/sessions/{id}` | Token RUAS, pemilik | Sesi dan transkripnya |
| POST `/api/certifications/sessions/{id}/messages` | Token RUAS, pemilik | Body `{"text": "..."}` (1–1.000 karakter). Mengembalikan sesi dengan pertanyaan lanjutan Lumi. Paling banyak 12 penjelasan per sesi |
| POST `/api/certifications/sessions/{id}/finish` | Token RUAS, pemilik | Minimal 2 penjelasan. Mengembalikan `certification` (hasil dari core) dan `feedback` (penilaian LumiSeal) |

Format error sama dengan core: `{"error": {"code", "message", "issues"}}`.

| Kondisi | Respons |
| --- | --- |
| `LUMISEAL_BASE_URL` kosong | `503 CONTRACT_UNAVAILABLE` |
| LumiSeal tidak bisa dihubungi | `503 service_unavailable`; transkrip tidak berubah, pelapor bisa mencoba lagi |
| LumiSeal menolak permintaan atau responsnya tidak dikenali | `502 bad_gateway` |
| Panduan sertifikasi belum dikonfigurasi di core | `503 CONTRACT_UNAVAILABLE` (pesan dari core) |
| `RUAS_INTEGRATION_API_KEY` kosong | `503 CONTRACT_UNAVAILABLE` saat menyelesaikan sesi |
| Core tidak bisa dihubungi saat menyelesaikan sesi | `503`; sesi tetap aktif dan bisa diselesaikan ulang |
| Core menolak API key integrasi | `502 bad_gateway` |
| Core menolak hasil (versi panduan berubah, jeda 24 jam, akun tidak ada) | `409 conflict` dengan pesan dari core |

Batas sesi (panjang pesan, jumlah penjelasan, jendela pakai ulang) adalah nilai awal usulan di `src/constants.py`.

## Kontrak LumiSeal

Dari OpenAPI LumiSeal 0.3.0 (`https://navyseal.stei.site/api/docs`), dicek dan diuji langsung pada 9 Desember 2026. Detail ada di [docs/integration/lumiseal.md](../docs/integration/lumiseal.md).

- `POST /student/reply` dan `POST /assessment/evaluate`, body `{session: {id, topic, objectives, difficulty}, messages: [{id, sender, text, createdAt, replyType?}]}`. Keduanya tanpa autentikasi dan tanpa penyimpanan di sisi LumiSeal.
- Penilaian berisi `overall`, `conceptualAccuracy`, `completeness`, `clarity`, `useOfExamples` (0–100), `misconceptions[]`, `conceptsToImprove[]`, dan `recommendations[]`.
- Miskonsepsi berupa teks bebas, bukan kode konsep RUAS, sehingga tidak dipakai untuk kelulusan.

Pemanggilan LumiSeal hanya ada di [`src/lumiseal.py`](src/lumiseal.py).

## Konfigurasi

Salin `.env.example` menjadi `.env`, lalu isi nilainya. Jangan commit `.env`.

| Variabel | Keterangan |
| --- | --- |
| `RUAS_CORE_BASE_URL` | Core RUAS dengan prefix `/api` (bawaan `https://antislop.stei.fun/api`) |
| `RUAS_INTEGRATION_API_KEY` | API key jenis `integrasi` dari `POST /api/admin/api-keys` di core |
| `LUMISEAL_BASE_URL` | `https://navyseal.stei.site/api`; kosong = `503 CONTRACT_UNAVAILABLE` |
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

Tes memakai tiruan HTTP core dan tiruan HTTP LumiSeal di `tests/conftest.py`, berbentuk sama dengan respons OpenAPI LumiSeal 0.3.0.
