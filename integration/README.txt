RUAS INTEGRATION SERVICE - Sertifikasi Pelapor lewat LumiSeal
================================================================

Base URL   : https://antislop-int.stei.fun/api
Swagger UI : https://antislop-int.stei.fun/api/docs
Lokasi     : di luar STB (STB hanya menjalankan core RUAS)
Mitra      : LumiSeal (https://navyseal.stei.site/api), Partner API /v1 (OpenAPI 0.4.0)


1. TUJUAN
---------
Pelapor RUAS membuktikan paham cara melapor yang baik dengan menjelaskan
materi kepada murid AI LumiSeal (learning by teaching). LumiSeal menilai
penjelasan itu. Skor "overall" minimal 75 = lulus, dan akun pelapor naik ke
tingkat Tersertifikasi (kuota laporan dan bobot laporan lebih besar).


2. ALUR
-------
 1. Aplikasi RUAS -> POST /api/certifications/sessions (token RUAS).
 2. Layanan ini memvalidasi token ke core RUAS (GET /api/auth/me), mengambil
    versi dan PDF panduan (GET /api/credibility/guide), dan memeriksa status
    sertifikasi akun (GET /api/credibility/me).
 3. Layanan membuka sesi mitra di LumiSeal: POST /v1/sessions (header
    X-API-Key), dengan topik, tujuan belajar, versi panduan, konsep kunci
    (incident_type, severity), dan masa berlaku 60 menit. Sapaan pembuka Lumi
    diambil lewat POST /v1/student/reply dan ditampilkan di awal transkrip
    (bila gagal, sesi tetap berjalan tanpa sapaan).
 4. Tiap penjelasan pelapor (POST .../messages) diteruskan ke
    POST /v1/sessions/{id}/reply. LumiSeal menyimpan transkrip dan membalas
    dengan pertanyaan lanjutan Lumi.
 5. Saat selesai (POST .../finish), layanan memanggil
    POST /v1/sessions/{id}/complete. LumiSeal menilai sesi dan mengembalikan skor.
 6. Skor "overall" diteruskan ke core RUAS:
    POST /api/credibility/certifications (header X-API-Key jenis integrasi),
    dengan ID sesi LumiSeal (psess_...) sebagai session_id.
 7. Core memutuskan lulus (>= 75) atau tidak. Masukan LumiSeal (miskonsepsi,
    misconceptionCodes, konsep yang perlu diperdalam, rekomendasi)
    dikembalikan ke aplikasi sebagai umpan balik dan tidak memengaruhi kelulusan.

Skor selalu dibaca server ini dari LumiSeal, jadi aplikasi tidak bisa
mengirim skornya sendiri. LumiSeal tidak menerima identitas pelapor: hanya
participantRef acak per sesi, topik, tujuan belajar, dan teks penjelasan.
Webhook LumiSeal tidak dipakai; hasil dibaca dari respons complete.


3. ENDPOINT
-----------
GET  /api/health
     Publik. {"status": "ok"}

POST /api/certifications/sessions
     Token RUAS. 201 sesi mitra LumiSeal baru (ID psess_..., dengan sapaan Lumi).
     200 bila sesi aktif yang belum kedaluwarsa (versi panduan sama) dipakai ulang.
     409 bila sudah tersertifikasi atau jeda 24 jam setelah gagal belum lewat.

GET  /api/certifications/sessions/{id}
     Token RUAS, pemilik sesi. Sesi dan transkrip.

POST /api/certifications/sessions/{id}/messages
     Token RUAS, pemilik sesi. Body {"text": "..."} (1-1000 karakter).
     Maks. 12 penjelasan per sesi. Mengembalikan sesi dengan pertanyaan lanjutan.
     409 bila sesi sudah kedaluwarsa.

POST /api/certifications/sessions/{id}/finish
     Token RUAS, pemilik sesi. Minimal 2 penjelasan.
     Mengembalikan "certification" (keputusan core) dan "feedback" (penilaian LumiSeal).

Format error sama dengan core RUAS:
     {"error": {"code": "...", "message": "...", "issues": [...]}}

  Kondisi                                         Respons
  LUMISEAL_BASE_URL / LUMISEAL_API_KEY kosong     503 CONTRACT_UNAVAILABLE
  LumiSeal tidak bisa dihubungi / 5xx             503 (transkrip tidak berubah, bisa dicoba lagi)
  Kuota harian API key LumiSeal habis             503
  LumiSeal menolak key / respons tidak dikenali   502
  Sesi kedaluwarsa atau tidak ada di LumiSeal     409 (mulai sesi baru)
  RUAS_INTEGRATION_API_KEY kosong                 503 CONTRACT_UNAVAILABLE saat finish
  Core tidak bisa dihubungi saat finish           503 (sesi tetap aktif, bisa finish ulang)
  Core menolak hasil (versi panduan, jeda 24 jam) 409


4. CONTOH REQUEST
-----------------
Token RUAS didapat dari login core:
  curl -X POST -d "username=<EMAIL>&password=<PASSWORD>" \
    https://antislop.stei.fun/api/auth/token

Buka sesi:
  curl -X POST -H "Authorization: Bearer <TOKEN>" \
    https://antislop-int.stei.fun/api/certifications/sessions

Kirim penjelasan:
  curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
    -d '{"text":"Laporan dikirim dari lokasi kejadian, dengan jenis dan tingkat keparahan yang sesuai."}' \
    https://antislop-int.stei.fun/api/certifications/sessions/<SESSION_ID>/messages

Selesai dan dinilai:
  curl -X POST -H "Authorization: Bearer <TOKEN>" \
    https://antislop-int.stei.fun/api/certifications/sessions/<SESSION_ID>/finish


5. KONTRAK LUMISEAL YANG DIPAKAI
--------------------------------
Partner API /v1, header X-API-Key (kuota 1000 request per hari per key).
  POST /v1/sessions            -> sesi pending: id, sessionUrl, expiresAt, messages []
  POST /v1/student/reply       -> {text, replyType}: sapaan pembuka Lumi (transkrip kosong)
  POST /v1/sessions/{id}/reply -> {reply: {text, replyType}, session}; 409 bila tidak pending
  POST /v1/sessions/{id}/complete
                               -> sesi completed: score, assessment (overall,
                                  conceptualAccuracy, completeness, clarity,
                                  useOfExamples, misconceptions[], conceptsToImprove[],
                                  recommendations[]), misconceptionCodes.
                                  Dipanggil ulang = hasil sama.
Error LumiSeal: {"error": "<teks>"}.
Pemanggilan LumiSeal hanya ada di src/lumiseal.py.


6. KONFIGURASI (.env, jangan di-commit)
---------------------------------------
  RUAS_CORE_BASE_URL         core RUAS dengan prefix /api (bawaan https://antislop.stei.fun/api)
  RUAS_INTEGRATION_API_KEY   API key jenis "integrasi" dari POST /api/admin/api-keys di core
  LUMISEAL_BASE_URL          https://navyseal.stei.site/api (kosong = 503 CONTRACT_UNAVAILABLE)
  LUMISEAL_API_KEY           API key mitra dari kelompok LumiSeal (kosong = 503 CONTRACT_UNAVAILABLE)
  INTEGRATION_PORT           port localhost (bawaan 8100)
  INTEGRATION_LOG_LEVEL      bawaan INFO


7. MENJALANKAN
--------------
  cd integration
  cp .env.example .env
  docker compose up -d --build
  curl -fsS http://127.0.0.1:8100/api/health

Arahkan tunnel antislop-int.stei.fun ke port 8100.

Tes:
  .venv/bin/python -m pytest -q        (47 tes)
