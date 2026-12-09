# Integrasi LumiSeal (sertifikasi pelapor)

LumiSeal adalah aplikasi *learning by teaching* milik kelompok lain: pengguna menjelaskan materi kepada murid AI (Lumi), lalu penjelasannya dinilai. RUAS memakainya untuk **Sertifikasi Pelapor**. Pelapor menjelaskan Panduan Pelaporan RUAS kepada Lumi, dan core RUAS menentukan lulus atau tidak dari skor LumiSeal.

## Alur di RUAS

1. Di layar Sertifikasi Pelapor, aplikasi membuka sesi di layanan integrasi RUAS (`antislop-int.stei.fun`, di luar STB).
2. Layanan integrasi meminta pertanyaan pembuka Lumi, lalu meneruskan setiap penjelasan pelapor bersama seluruh transkrip.
3. Saat pelapor selesai, layanan integrasi meminta penilaian LumiSeal atas transkrip yang tersimpan di server dan meneruskan skor `overall` ke core (`POST /api/credibility/certifications`, API key `integrasi`).
4. Core memutuskan: **lulus bila skor minimal 75**, berlaku per versi panduan, dengan jeda 24 jam setelah gagal. Core hanya menyimpan skor, status lulus, ID sesi, dan versi panduan.
5. Masukan LumiSeal ditampilkan ke pelapor sebagai umpan balik.

LumiSeal hanya menerima ID sesi acak, topik, tujuan belajar, dan teks penjelasan. Email, nama, dan ID akun RUAS tidak dikirim.

## Kontrak yang dipakai (sudah pasti)

Sumber: OpenAPI LumiSeal 0.3.0 di `https://navyseal.stei.site/api/docs`, diuji langsung pada 9 Desember 2026 (respons 200, sekitar 0,2 detik).

| Endpoint | Body | Respons |
| --- | --- | --- |
| `POST /student/reply` | `{session: {id, topic, objectives, difficulty}, messages: [...]}` | `{text, replyType}`; dengan `messages` kosong, Lumi membuka sesi dengan pertanyaan |
| `POST /assessment/evaluate` | sama | `{overall, conceptualAccuracy, completeness, clarity, useOfExamples, misconceptions[], conceptsToImprove[], recommendations[]}`, skor 0–100 |

- Pesan: `{id, sender: "user" | "student", text, createdAt, replyType?}`. `createdAt` wajib; tanpa itu LumiSeal menjawab `400`.
- `difficulty`: `Beginner`, `Intermediate`, atau `Advanced`. RUAS memakai `Beginner`.
- Kedua endpoint tanpa autentikasi dan tanpa penyimpanan di sisi LumiSeal. Transkrip disimpan layanan integrasi RUAS.
- Batas pemanggilan: belum dinyatakan LumiSeal. RUAS memanggil satu kali per penjelasan (paling banyak 12 per sesi) dan satu kali penilaian per sesi.

## Keputusan dan keterbatasan

- **Aturan lulus.** Miskonsepsi LumiSeal berupa teks bebas, bukan kode konsep `incident_type` atau `severity`. Karena itu RUAS tidak mengirim miskonsepsi ke core, dan kelulusan hanya ditentukan skor `overall` minimal 75 (keputusan 9 Desember 2026). Miskonsepsi tetap ditampilkan ke pelapor.
- **Materi.** LumiSeal tidak membaca PDF panduan lewat API (field `documents` hanya nama file). Penilaian didasarkan pada topik dan tujuan belajar yang dikirim RUAS; teks tujuan belajar ada di `integration/src/constants.py`.
- **Mode penilaian.** Health LumiSeal melaporkan `mode: persona`. Belum dikonfirmasi ke kelompok LumiSeal apakah penilaian memakai model AI atau aturan tetap.
- **Akun LumiSeal tidak dipakai.** LumiSeal juga punya akun dan penyimpanan sesi (`/auth/*`, `PUT /sessions/{id}`), tetapi RUAS tidak memakainya agar pelapor tidak perlu membuat akun kedua.

## Bila LumiSeal tidak tersedia

Layanan integrasi menjawab `503`. Transkrip tidak berubah, dan pelapor bisa mencoba lagi. Aplikasi menampilkan banner "LumiSeal belum tersedia". Bila `LUMISEAL_BASE_URL` kosong, jawabannya `503 CONTRACT_UNAVAILABLE`.

## Kontak dan kesepakatan

| Hal | Isi |
| --- | --- |
| Kelompok | LumiSeal (18224070, 18224100) |
| Base URL | `https://navyseal.stei.site/api` |
| Endpoint yang dipakai RUAS | `POST /student/reply`, `POST /assessment/evaluate` |
| Kontak | _diisi kelompok_ |
