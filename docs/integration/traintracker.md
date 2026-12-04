# Integrasi TrainTracker (Lari Aman)

TrainTracker adalah aplikasi latihan milik kelompok lain. RUAS membaca program Lari dan riwayat lari pengguna untuk **Lari Aman**: menilai risiko jalan di sekitar titik dan jam lari (`POST /api/running/assess` di core RUAS).

## Alur di RUAS

1. Pengguna menautkan akun di layar Tautkan TrainTracker. Email dan password dikirim langsung dari ponsel ke TrainTracker, bukan ke RUAS.
2. Token TrainTracker disimpan di SecureStore perangkat dan tidak pernah dikirim ke RUAS.
3. Mobile mengambil program dan sesi lari dengan token itu.
4. Mobile menghitung jarak rata-rata dan pace dari maksimal 5 sesi lari terakhir yang datanya lengkap.
5. Yang dikirim ke RUAS hanya titik mulai, jam mulai, jarak rata-rata, dan pace. RUAS mengembalikan risiko area, jam lain yang lebih aman, dan rute melingkar (Plus).
6. Bila TrainTracker tidak bisa dihubungi, Rute Saya menampilkan jadwal dari cache terakhir beserta waktu pengambilannya.

Program Lari luar ruangan dinilai risikonya. Program gym, home, atau lari dalam ruangan diberi keterangan latihan dalam ruangan. RUAS tidak mengubah jadwal di TrainTracker: saran jam ditampilkan sebagai teks, dan pengguna mengubah jadwal di aplikasi TrainTracker.

## Sudah pasti

Dicek 4 Desember 2026 terhadap `https://oktoirghi.stei.fun/api`, dari pesan validasi dan status HTTP.

| Hal | Hasil |
| --- | --- |
| `POST /auth/login` | Body `{email, password}` |
| `POST /auth/refresh`, `POST /auth/logout` | Body `{refreshToken}` |
| `GET /auth/me`, `GET /users/me`, `GET /programs`, `GET /sessions` | Ada, memerlukan token akses (`401` tanpa token) |
| Format error | `{"error": {"code", "message", "details"}}`, header `Retry-After` |
| Masa berlaku token | Token akses 15 menit; refresh token bergilir, dan pemakaian ulang mencabut semua sesi (dari rancangan) |
| Batas login | 10 kali per 15 menit (dari rancangan). Mobile menampilkan pesan khusus saat `429` |

Karena pemakaian ulang refresh token mencabut semua sesi, mobile menjalankan refresh **satu proses dalam satu waktu** (`mobile/src/services/authSession.js`).

## Masih ditunggu dari TrainTracker

Tidak ada dokumentasi atau repo publik, jadi bentuk respons berikut belum dipastikan. Pemetaannya diisolasi di `mobile/src/services/trainTrackerAdapter.js` dengan tanda `PERLU DICEK`.

- Respons login dan refresh: nama field token dan masa berlaku.
- Program: ID, nama, jenis (lari, gym, home), lokasi luar atau dalam ruangan, jadwal, target jarak, serta nama dan koordinat lokasi.
- Sesi: jenis, waktu, jarak, dan durasi, beserta satuannya.
- Pembungkus daftar (array langsung atau di dalam `data`, `items`, dan sejenisnya), serta pagination.

Field yang tidak cocok tidak ditebak. Jarak dan durasi hanya dibaca dari nama field yang menyebut satuannya (misalnya `distanceKm`, `durationSeconds`). Bila riwayat tidak terbaca, pengguna mengisi jarak dan pace sendiri. Setelah dokumentasi TrainTracker tersedia, cukup sesuaikan file adapter itu.
