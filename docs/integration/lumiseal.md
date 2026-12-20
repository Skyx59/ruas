# Integrasi LumiSeal (sertifikasi pelapor)

LumiSeal adalah aplikasi *learning by teaching* milik kelompok lain: pengguna menjelaskan materi kepada murid AI (Lumi), lalu penjelasannya dinilai. RUAS memakainya untuk **Sertifikasi Pelapor**. Pelapor menjelaskan Panduan Pelaporan RUAS kepada Lumi, dan core RUAS menentukan lulus atau tidak dari skor LumiSeal.

## Alur di RUAS

1. Di layar Sertifikasi Pelapor, aplikasi membuka sesi di layanan integrasi RUAS (`antislop-int.stei.fun`, di luar STB).
2. Layanan integrasi membuka **sesi mitra** di LumiSeal dengan API key RUAS, lalu meminta sapaan pembuka Lumi lewat `/v1/student/reply`. Setiap penjelasan pelapor diteruskan ke sesi itu, dan Lumi membalas dengan pertanyaan lanjutan.
3. Saat pelapor selesai, layanan integrasi meminta LumiSeal menyelesaikan dan menilai sesi, lalu meneruskan skor `overall` ke core (`POST /api/credibility/certifications`, API key `integrasi`) dengan ID sesi LumiSeal.
4. Core memutuskan: **lulus bila skor minimal 75**, berlaku per versi panduan, dengan jeda 24 jam setelah gagal. Core hanya menyimpan skor, status lulus, ID sesi, dan versi panduan.
5. Masukan LumiSeal ditampilkan ke pelapor sebagai umpan balik.

LumiSeal hanya menerima `participantRef` acak per sesi, topik, tujuan belajar, versi dan URL PDF panduan, konsep kunci, dan teks penjelasan. Email, nama, dan ID akun RUAS tidak dikirim.

## Kontrak yang dipakai (sudah pasti)

Sumber: OpenAPI LumiSeal 0.4.0 di `https://navyseal.stei.site/api/docs`, Partner Open Host Service `/v1`. Diuji langsung pada 9 Desember 2026, termasuk alur ujung ke ujung dengan core RUAS (respons sekitar 0,2 detik).

Semua panggilan memakai header `X-API-Key`. Key mitra RUAS diberikan kelompok LumiSeal, dengan kuota 1.000 request per hari (sisa kuota: `GET /v1/usage`, tidak mengurangi kuota).

| Endpoint | Body | Respons |
| --- | --- | --- |
| `POST /v1/sessions` | `{participantRef, topic, objectives, difficulty, guideVersion, guidePdfUrl, keyConcepts, expiresInMinutes}` | `201 {session}`: `id` (`psess_...`), `status: pending`, `sessionUrl`, `expiresAt`, `messages` kosong |
| `POST /v1/sessions/{id}/reply` | `{text}` | `{reply: {text, replyType}, session}` dengan transkrip lengkap. Sesi tidak `pending` atau kedaluwarsa: `409` |
| `POST /v1/student/reply` | `{session: {id, topic, objectives, difficulty}, messages: []}` | `{text, replyType}`: sapaan pembuka Lumi. Disimpan terpisah di layanan integrasi dan ditampilkan di awal transkrip; bila gagal, sesi tetap berjalan tanpa sapaan |
| `POST /v1/sessions/{id}/complete` | — | `{session, webhookDelivery}`. Sesi `completed` memuat `score`, `assessment` (`overall`, `conceptualAccuracy`, `completeness`, `clarity`, `useOfExamples`, `misconceptions[]`, `conceptsToImprove[]`, `recommendations[]`) dan `misconceptionCodes`. Memanggil ulang mengembalikan hasil yang sama |

- Pesan di transkrip: `{id, sender: "user" | "student", text, createdAt, replyType?}`.
- `difficulty`: `Beginner`, `Intermediate`, atau `Advanced`. RUAS memakai `Beginner`. Masa berlaku sesi yang diminta RUAS 60 menit (nilai awal usulan).
- Error berbentuk `{"error": "<teks>"}`: `401` key salah, `404` sesi tidak ada, `409` sesi tidak lagi aktif, `429` kuota harian habis.
- Pemakaian per sertifikasi: 1 request membuat sesi, 1 sapaan pembuka, 1 per penjelasan (paling banyak 12), dan 1 untuk menyelesaikan.

## Keputusan dan keterbatasan

- **Aturan lulus.** RUAS mengirim konsep kunci `incident_type` dan `severity` sebagai `keyConcepts`, dan LumiSeal mengembalikan `misconceptionCodes`. Kode itu, dan miskonsepsi berupa teks, hanya ditampilkan ke pelapor sebagai umpan balik; ke core dikirim `misconceptions: []`, sehingga kelulusan hanya ditentukan skor `overall` minimal 75 (keputusan 9 Desember 2026).
- **Webhook tidak dipakai.** LumiSeal bisa mengirim webhook bertanda tangan ke `callbackUrl`, tetapi format tanda tangannya tidak ada di OpenAPI. Hasil sudah tersedia di respons `complete`, jadi RUAS tidak mengirim `callbackUrl`. Webhook secret dari LumiSeal disimpan di `.env` tetapi tidak dipakai kode.
- **Materi.** RUAS mengirim `guidePdfUrl`, tetapi penilaian didasarkan pada topik dan tujuan belajar yang dikirim RUAS; teks tujuan belajar ada di `integration/src/constants.py`.
- **Mode penilaian.** Belum dikonfirmasi ke kelompok LumiSeal apakah penilaian memakai model AI atau aturan tetap.
- **Akun LumiSeal tidak dipakai.** Pelapor tidak perlu membuat akun LumiSeal; semua sesi berjalan atas nama API key RUAS.

## Bila LumiSeal tidak tersedia

Layanan integrasi menjawab `503` bila LumiSeal tidak bisa dihubungi atau kuota hariannya habis. Transkrip tidak berubah, dan pelapor bisa mencoba lagi. Aplikasi menampilkan banner "LumiSeal tidak dapat dihubungi". Bila `LUMISEAL_BASE_URL` atau `LUMISEAL_API_KEY` kosong, jawabannya `503 CONTRACT_UNAVAILABLE`. Key yang ditolak LumiSeal menjadi `502`.

## Kontak dan kesepakatan

| Hal | Isi |
| --- | --- |
| Kelompok | LumiSeal, kelompok NavySeal (K02): Almer Zain Farisseno (18224070) dan Rafael Sean Hadipranoto (18224100) |
| Base URL | `https://navyseal.stei.site/api` |
| Endpoint yang dipakai RUAS | `POST /v1/sessions`, `POST /v1/student/reply`, `POST /v1/sessions/{id}/reply`, `POST /v1/sessions/{id}/complete`; `GET /v1/usage` untuk memantau kuota |
| Autentikasi | `X-API-Key` mitra (nama key "Antislop_key1", kuota 1.000 per hari), disimpan di `integration/.env` sebagai `LUMISEAL_API_KEY` |
| Kontak | Almer Zain Farisseno (18224070@std.stei.itb.ac.id) dan Rafael Sean Hadipranoto (18224100@std.stei.itb.ac.id), kelompok NavySeal |
