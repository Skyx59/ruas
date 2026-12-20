# Integrasi TrainTracker (Lari Aman)

TrainTracker adalah aplikasi latihan milik kelompok lain. RUAS membaca jadwal latihan luar ruangan dan ringkasan lari pengguna untuk **Lari Aman**: menilai risiko jalan di sekitar titik dan jam lari (`POST /api/running/assess` di core RUAS). Integrasinya dua arah: TrainTracker juga memakai data RUAS untuk fitur kondisi luar ruangannya (`GET /conditions/now` di API mereka).

## Alur di RUAS

1. Pengguna menautkan akun di layar Tautkan TrainTracker. Email dan password dikirim langsung dari ponsel ke TrainTracker, bukan ke RUAS.
2. Token TrainTracker disimpan di SecureStore perangkat, diputus saat pengguna keluar dari RUAS, dan tidak pernah dikirim ke RUAS.
3. Rute Saya memanggil `GET /partners/outdoor-profile?date=YYYY-MM-DD` dengan token itu. Ini Open Host Service yang dibuat TrainTracker untuk RUAS.
4. Jadwal ditampilkan di Lari Aman. Di Detail Jadwal Lari, jarak rata-rata dan pace dari ringkasan lari 30 hari TrainTracker dipakai sebagai input penilaian.
5. Yang dikirim ke RUAS hanya titik mulai (GPS atau dipilih di peta), jam mulai, jarak rata-rata, dan pace.
6. Bila TrainTracker tidak bisa dihubungi, Rute Saya menampilkan jadwal dari cache terakhir beserta waktu pengambilannya.

Hanya sesi lari yang dinilai risikonya. Olahraga luar ruangan lain (basket, futsal) ditampilkan dengan keterangan bahwa Lari Aman hanya menilai jadwal lari. RUAS tidak mengubah jadwal di TrainTracker: saran jam ditampilkan sebagai teks, dan pengguna mengubah jadwalnya di aplikasi TrainTracker.

## Kontrak yang dipakai (sudah pasti)

Sumber: OpenAPI TrainTracker 1.2.0 di `https://oktoirghi.stei.fun/api/docs`, dicek 9 Desember 2026. Skema respons di OpenAPI mereka bertipe bebas; pemetaan RUAS mengikuti contoh respons resmi di dokumen itu.

| Endpoint | Dipakai untuk | Bentuk |
| --- | --- | --- |
| `POST /auth/login` | Menautkan akun | Body `{email, password}` → `{user, accessToken, refreshToken, expiresIn: 900, tokenType}` |
| `POST /auth/refresh` | Memperbarui token | Body `{refreshToken}`; refresh token bergilir, dan pemakaian ulang mencabut semua sesi |
| `POST /auth/logout` | Memutuskan tautan | Body `{refreshToken}` |
| `GET /auth/me` | Menampilkan akun yang tertaut | `{user: {id, email, name}}` |
| `GET /partners/outdoor-profile` | Lari Aman | `program {id, title, sport}`, `schedule[] {day, sport, title, startTime, durationMin}`, `nextOutdoorSession {date, day, ...}`, `running {periodDays, sessions, totalDistanceKm, avgDistanceMeters, avgPaceMinPerKm, lastSessionDate}`. Tidak berisi data tubuh atau tidur |

- Semua endpoint bergembok memakai `Authorization: Bearer <accessToken>`; token akses berlaku 15 menit.
- Format error: `{"error": {"code", "message", "details"}}`, dengan header `Retry-After` saat `429`.
- Login dibatasi 10 kali per 15 menit. Aplikasi menampilkan pesan khusus saat `429`.
- Karena pemakaian ulang refresh token mencabut semua sesi, aplikasi menjalankan refresh **satu proses dalam satu waktu** (`mobile/src/services/authSession.js`).

Pemetaan ada di `mobile/src/services/trainTrackerAdapter.js`, dan pemanggilannya di `trainTrackerClient.js`.

## Keterbatasan

- Profil luar ruangan tidak memuat lokasi atau koordinat latihan, jadi titik mulai diambil dari GPS atau dipilih pengguna di peta.
- Tidak ada target jarak per sesi; yang tersedia adalah durasi dan ringkasan jarak rata-rata.
- Uji dengan akun TrainTracker nyata dilakukan di perangkat. Tes otomatis memakai contoh respons resmi mereka.

## Kontak dan kesepakatan

| Hal | Isi |
| --- | --- |
| Kelompok | TrainTracker, kelompok OktoIrghi (K01): Muhammad Okto Huzainy dan Irghi Satya Priangga |
| Base URL | `https://oktoirghi.stei.fun/api` |
| Endpoint yang dipakai RUAS | `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/me`, `/partners/outdoor-profile` |
| Endpoint RUAS yang dipakai TrainTracker | Cuaca dan risiko jalan (dikonfirmasi ke kelompok TrainTracker); akses lewat API key `mitra` RUAS |
| Batas pemanggilan | Login 10 kali per 15 menit (TrainTracker); API key mitra RUAS 1.000 request per hari |
| Kontak | M. O. Huzainy (18224021@std.stei.itb.ac.id) dan I. S. Priangga (18224041@std.stei.itb.ac.id), kelompok OktoIrghi |
