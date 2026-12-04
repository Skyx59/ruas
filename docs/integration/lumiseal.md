# Integrasi LumiSeal (sertifikasi pelapor)

LumiSeal adalah aplikasi *learning by teaching* milik kelompok lain: pengguna menjelaskan materi dari PDF kepada siswa AI, lalu penjelasannya dinilai. RUAS memakainya untuk **Sertifikasi Pelapor**. Pelapor menjelaskan Panduan Pelaporan RUAS, dan core RUAS menentukan lulus atau tidak dari skornya.

## Alur di RUAS

1. Mobile memanggil layanan integrasi RUAS (`POST /api/certifications/sessions`) dengan token RUAS.
2. Layanan integrasi memvalidasi token ke core, mengambil versi dan URL PDF panduan, memeriksa status sertifikasi, lalu membuat sesi LumiSeal dan mengembalikan tautannya.
3. Setelah sesi selesai, hasilnya (ID sesi, skor, miskonsepsi) masuk lewat webhook LumiSeal, atau lewat pengecekan status sebagai cadangan.
4. Layanan integrasi meneruskan hasil ke core (`POST /api/credibility/certifications`, X-API-Key `integrasi`).
5. Core menyimpan skor, status lulus, ID sesi, dan versi panduan saja. Aturan lulusnya: skor minimal 75 tanpa miskonsepsi pada `incident_type` dan `severity`, per versi panduan, dan boleh mencoba lagi 24 jam setelah gagal.

Peserta dikenali LumiSeal hanya dengan ID akun RUAS, tanpa email atau nama. Layanan integrasi tidak berjalan di STB.

## Sudah pasti

| Hal | Sumber |
| --- | --- |
| Sisi RUAS: endpoint layanan integrasi, penerusan ke core, aturan lulus, data yang disimpan | Kode `integration/` dan `backend/core-service/src/modules/credibility/` |
| LumiSeal merencanakan REST API `/api/v1` berformat JSON dengan API key, pencatatan penggunaan, dan pembatasan laju (Open Host Service) | Laporan DDD LumiSeal (Tugas 1) |
| Sesi LumiSeal dibuat dari topik, tujuan belajar, dan PDF referensi, dengan mode pemula, menengah, atau lanjutan | Laporan DDD LumiSeal |
| Asesmen berisi skor 0–100, miskonsepsi, konsep yang perlu dipelajari lagi, dan rekomendasi | Laporan DDD LumiSeal |
| Repo publik LumiSeal masih prototipe v0.2 (`https://navyseal.stei.site/api`) dengan `GET /health`, `POST /student/reply`, dan `POST /assessment/evaluate`. Server tidak menyimpan sesi, dan belum ada API key, ID sesi, unggah PDF, maupun webhook | Repo `Almerosaurus/LumiSeal`, dicek 4 Desember 2026. Saat itu server menjawab HTTP 530 (tunnel tidak terhubung) |

## Masih ditunggu dari LumiSeal

- Endpoint `/api/v1` untuk membuat sesi dan membaca status sesi, termasuk cara mengirim PDF panduan (URL atau unggah).
- Header API key dan cara mendapatkan key.
- Nama field request dan response, termasuk ID sesi dan tautan sesi untuk peserta.
- Daftar status sesi, skala skor, dan kode konsep miskonsepsi (perlu dipetakan ke `incident_type` dan `severity`).
- Webhook keluar: header tanda tangan, algoritma, secret, dan bentuk body. Bila tidak ada webhook, cukup pengecekan status.
- Masa berlaku sesi. Jendela pakai ulang 30 menit di `integration/src/constants.py` adalah nilai awal usulan.

## Perilaku saat ini

`LumiSealAdapter` (`integration/src/lumiseal.py`) menjawab `503 CONTRACT_UNAVAILABLE`, bahkan setelah `LUMISEAL_BASE_URL` dan `LUMISEAL_API_KEY` diisi. Tidak ada request yang dikirim ke LumiSeal dan tidak ada skor tiruan. Prototipe v0.2 sengaja tidak dipasangkan: alurnya berbeda (pemanggil menjalankan percakapan sendiri), tidak ada autentikasi, PDF panduan tidak dipakai, dan servernya sedang mati.

Mobile menampilkan banner "LumiSeal belum tersedia" di layar Sertifikasi Pelapor. Setelah kontrak tersedia, cukup isi empat metode adapter (`create_session`, `get_session`, `verify_webhook`, `parse_webhook`), dan bagian lain tidak perlu diubah.
