# Laporan Testing RUAS v1.0.0

| Item | Isi |
| --- | --- |
| Kelompok | RUAS, K01 (`antislop.stei.fun`) |
| Anggota | A (Backend & Bisnis): Ahmad Aditya Ar Rasyid, 18224023. B (Mobile): Rezky Muhammad H B, 18224033 |
| Tanggal laporan | 13 Desember 2026 |
| Versi | Core 1.0.0, layanan integrasi 1.0.0, aplikasi 1.0.0 (`Aplikasi_Release.apk`) |

Laporan ini mencakup unit test (pytest dan Jest), pemeriksaan ujung ke ujung, pemeriksaan server production, tabel uji fungsional, dan uji integrasi API dengan kelompok lain. Unit test dijalankan di WSL2 (Linux x86_64), Python 3.12.3, Node.js 26.14.0, dan Docker Desktop (Engine 29.4.3). Jalankan ulang ketiga perintah di Ringkasan sebelum mengekspor laporan ke PDF, karena angkanya berubah bila kode berubah.

### Lingkungan uji perangkat

| Item | Isi |
| --- | --- |
| HP | Samsung Galaxy S25 Ultra |
| Android | Versi terbaru untuk perangkat ini per Desember 2026 |
| APK | `Aplikasi_Release.apk`, build EAS profil `release-apk` (`58acd223`), selesai 12 Desember 2026 dari commit `32dd1dd` |
| Server | `https://antislop.stei.fun/api`, `https://antislop-int.stei.fun/api`, `https://oktoirghi.stei.fun/api` |
| Jaringan | Wi-Fi |

## Ringkasan

| Bagian | Perintah | Hasil |
| --- | --- | --- |
| Core RUAS | `cd backend/core-service && .venv/bin/python -m pytest -q -W error::DeprecationWarning` | **408 lulus**, 0 gagal (12 Des) |
| Layanan integrasi | `cd integration && .venv/bin/python -m pytest -q` | **47 lulus**, 0 gagal (12 Des) |
| Mobile | `cd mobile && npm test` | **90 lulus** (8 suite), 0 gagal (12 Des) |
| Bundle Android | `npx expo export --platform android` | Lulus (1.800 modul) |
| Konfigurasi Expo | `npx expo config` dengan dan tanpa `GOOGLE_MAPS_ANDROID_API_KEY` | Key masuk ke konfigurasi Android hanya bila diisi, dan tidak tampil di konfigurasi publik |
| Docker Compose | `docker compose config` (dengan dan tanpa profil `tunnel`) | Valid; container `tunnel` hanya ada bila profil diaktifkan |

## Core RUAS (pytest)

| File | Tes | Cakupan |
| --- | --- | --- |
| `test_api.py` | 22 | Health, buat dan baca laporan, validasi koordinat dan pagination, format error, kegagalan penyimpanan, OpenAPI |
| `test_database.py`, `test_migration.py` | 6 | `PRAGMA foreign_keys`, migrasi aditif dan idempoten dari skema lama, data lama utuh |
| `test_identity.py`, `test_identity_v1.py` | 35 | Login dan JWT (token rusak, akun nonaktif, leeway jam), peran dari database, batas login per IP dan per akun, profil, upgrade database v0.3.0 |
| `test_auth_register.py` | 22 | Registrasi email, password, dan nama; duplikat; batas per IP; CLI pembuatan akun |
| `test_auth_tokens.py` | 23 | Refresh bergilir, pemakaian ulang mencabut semua sesi, logout, masa sesi 30 hari, blokir saat login |
| `test_account_additions.py` | 29 | Nama akun privat, ganti password, reset password CLI oleh ADMIN dengan log, daftar laporan per kejadian tanpa identitas untuk publik, data pelapor untuk ADMIN, progres Terpercaya, migrasi `refresh_tokens` |
| `test_admin.py`, `test_api_keys.py` | 38 | Blokir akun, log moderasi, API key (jenis, cakupan, kuota harian WIB, pencabutan) |
| `test_moderation_queue.py` | 4 | `/admin/moderation-queue`: kejadian diperdebatkan, akun berisiko (ambang rasio terbantah dan minimal laporan), hanya ADMIN |
| `test_client_ip.py` | 16 | IP klien dari header proxy tepercaya saja |
| `test_incidents.py`, `test_incident_status.py` | 74 | Penggabungan 150 m, masa berlaku, urutan status 1–8, konfirmasi, batas per tingkat, moderasi spam, keputusan ADMIN, laporan bersamaan, radius saksi 300 m, ADMIN tidak bisa melapor atau mengonfirmasi, `is_mine` |
| `test_photos.py` | 11 | Unggah foto JPEG ≤ 500 KB oleh pemilik laporan, 403/404/409/413/415, batas total penyimpanan (507), baca publik, `has_photo`, foto dihapus saat spam dan dipangkas saat kejadian selesai |
| `test_reporting_profile.py` | 15 | Riwayat dan statistik milik sendiri, privasi pemilik di endpoint publik |
| `test_credibility.py` | 33 | Aturan tingkat dan bobot, sertifikasi (lulus, idempoten, 24 jam, versi panduan, akun ADMIN ditolak), terdukung dan terbantah |
| `test_environment.py` | 21 | Open-Meteo dan PetaBencana dengan cache, fallback cache lama, bukti banjir untuk `verified`, `/environment/floods` (radius, `stale`, 503 sebelum data pertama) |
| `test_routes.py` | 33 | Adapter ORS, rute memutar yang menghindari kejadian di jalur, saran tempat, fitur pribadi ditolak untuk ADMIN, risiko kejadian dan cuaca per jam melintas, jalan tertutup, preferensi, rute tersimpan per paket, peringatan Plus, lari aman, Risk API dan kuota, saran jam berangkat |
| `test_billing.py` | 25 | Checkout QRIS tiruan, ADMIN tidak bisa berlangganan, tanda tangan webhook, idempoten dan bersamaan, QR kedaluwarsa, perpanjangan tanpa tumpuk, status final, `/developer/usage` |

Tes memakai SQLite dan direktori foto sementara, serta tiruan untuk sumber eksternal (ORS, Open-Meteo, PetaBencana). Tidak ada request ke layanan pihak ketiga.

## Layanan integrasi (pytest)

| File | Tes | Cakupan |
| --- | --- | --- |
| `test_health.py` | 3 | Health hanya `{"status": "ok"}`, konfigurasi kosong dicatat di log, daftar endpoint |
| `test_lumiseal_adapter.py` | 21 | Partner API `/v1`: header `X-API-Key`, body `POST /v1/sessions`, pemetaan transkrip, skor, dan `misconceptionCodes`; `CONTRACT_UNAVAILABLE` bila URL atau key kosong; 503 saat jaringan, 5xx, atau kuota habis; 502 saat key ditolak atau respons tidak valid; 409 saat sesi berakhir di LumiSeal |
| `test_sessions.py` | 23 | Validasi token lewat core, sapaan pembuka Lumi (dan sesi tetap berjalan bila sapaan gagal), cek sertifikasi (409), sesi mitra tanpa identitas pelapor, pakai ulang sampai kedaluwarsa, pemilik sesi, batas pesan, sesi kedaluwarsa, minimal penjelasan, skor diteruskan ke core, lulus dan tidak lulus (ambang 75), finish ulang setelah core gagal memakai skor yang sama |

LumiSeal di tes adalah tiruan tingkat HTTP Partner API `/v1` yang mengikuti kontrak terdokumentasi ([lumiseal.md](../integration/lumiseal.md)). Alur juga dicoba ke LumiSeal asli (lihat di bawah).

## Mobile (Jest)

| File | Cakupan |
| --- | --- |
| `apiClients.test.js` | Base URL dan path aman, query, form, multipart, 204, pemetaan error ke Bahasa Indonesia, `Retry-After`, `CONTRACT_UNAVAILABLE`, jaringan gagal, timeout |
| `authSession.test.js` | Refresh satu proses untuk banyak 401 bersamaan, refresh sebelum kedaluwarsa, refresh ditolak menghapus sesi, jaringan gagal tidak menghapus sesi, pemulihan dari SecureStore |
| `ruasAdapter.test.js` | Pemetaan kejadian, rute, profil, laporan per kejadian dan `is_mine`, progres; auth; laporan dan konfirmasi dengan posisi GPS; pesan radius dan akurasi; rute tersimpan; moderasi spam dan blokir; antrean moderasi (diperdebatkan dan akun berisiko) |
| `integrationClient.test.js` | Mulai sesi dengan token RUAS, pemetaan transkrip, penjelasan dikirim tanpa skor dari aplikasi, hasil memuat keputusan core dan masukan LumiSeal, respons tanpa transkrip ditolak |
| `trainTracker.test.js` | Token login, `/partners/outdoor-profile` dengan contoh resmi, sesi luar ruangan berikutnya, jarak dan pace rata-rata, cache saat tidak terjangkau, pesan 429, tautkan dan putuskan |
| `photo.test.js` | Kompresi bertahap berhenti pada ukuran ≤ 500 KB pertama, foto kecil tidak diperbesar, gagal dengan pesan jelas bila tetap terlalu besar |
| `geo.test.js` | Jarak haversine untuk aturan saksi 300 m |
| `validation.test.js` | Akun, ganti password, laporan, rute, alasan moderasi, input lari, format angka dan cuaca |

## Pemeriksaan server production (12 Desember 2026)

Dicek dari luar lewat HTTPS, tanpa menulis data.

| Pemeriksaan | Hasil |
| --- | --- |
| `GET /api/openapi.json` | `200`, versi 1.0.0; endpoint foto, `/environment/floods`, `/admin/moderation-queue`, `/places/autocomplete`, dan `/credibility/guide/pdf` tersedia; laporan menerima `position` |
| `POST /api/routes/evaluate` (Bandung, kendaraan, seimbang) | `200`, 3 rute alternatif dengan risiko Rendah (ORS aktif) |
| `GET /api/credibility/guide` dan `/guide/pdf` | `200`, versi 1.0, `application/pdf` |
| `GET https://antislop-int.stei.fun/api/health` | `200 {"status": "ok"}` setelah layanan integrasi tersambung (TC-08 laporan akhir) |

## Pemeriksaan Docker dan ujung ke ujung (9 Desember 2026)

Core lewat gateway Nginx di port 18080 (Docker lokal), layanan integrasi lokal di port 8100 yang memanggil LumiSeal asli. Stack dihapus setelahnya.

| Pemeriksaan | Hasil |
| --- | --- |
| Registrasi, login, buat laporan | Lulus |
| Unggah foto 300 KB lewat gateway, lalu `GET` publik | Lulus, `201` lalu `image/jpeg`; kejadian `has_photo: true` |
| Foto > 500 KB | `413` JSON dari aplikasi |
| Body > 600 KB | `413` dari Nginx |
| `/admin/moderation-queue` | ADMIN `200`, USER `403` |
| `/environment/floods` | `200` |
| Rate limit `/api/routes/evaluate` | 7 request lolos (12/menit, burst 6), berikutnya `429` JSON dengan `Retry-After: 5` |
| Rate limit umum `/api/` | 41 request lolos (10/detik, burst 40), berikutnya `429` JSON |
| Pembuatan API key integrasi | Lulus |
| Sertifikasi lewat Partner API LumiSeal `/v1` asli (stack terpisah, port 18080 dan 8100) | Sesi mitra `psess_...` dibuat (`201`), memulai lagi memakai sesi yang sama (`200`), dua penjelasan dibalas Lumi, selesai dengan skor 75, lulus, tingkat akun di core menjadi tersertifikasi; selesai kedua `409`. Adapter: `complete` diulang mengembalikan skor sama, reply setelah selesai `409` |
| Fase 6 (5 Desember) | Checkout QRIS tiruan, webhook salah `401`, webhook valid mengaktifkan Plus, `/developer/usage` tanpa key `401` |

## Uji fungsional

Diuji di HP dengan APK release. Kolom "Otomatis/lokal" adalah hasil sebelum uji perangkat. Seluruh skenario lulus di perangkat. Rujukan TC mengacu pada Tabel 6.1.1 laporan akhir.

| No | Skenario | Langkah | Hasil yang diharapkan | Otomatis/lokal | Perangkat | Bukti |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Registrasi dan login | Daftar akun baru, tutup aplikasi, buka lagi, lalu keluar | Masuk ke Home; sesi tersimpan setelah aplikasi ditutup; keluar kembali ke Login | Lulus (API, Jest) | Lulus | |
| 2 | Validasi form | Kirim registrasi dengan email salah dan password pendek | Pesan galat di bawah field, request tidak dikirim | Lulus (Jest) | Lulus | |
| 3 | Lapor kondisi jalan | Lapor dari lokasi sekarang | Kejadian muncul di Home dan Peta | Lulus (API) | Lulus (TC-09) | |
| 4 | Lapor dengan foto | Pilih foto, kirim laporan | Foto terkompresi ≤ 500 KB, tampil di Detail Kejadian | Lulus (API) | Lulus | |
| 5 | Aturan saksi | Pilih titik lebih dari 300 m dari posisi | Ditolak dengan pesan jarak | Lulus (pytest) | Lulus | |
| 6 | Konfirmasi dan bobot | Jalankan `backend/scripts/seed-laporan-uji.sh`, buka kejadian banjir | Terkonfirmasi; "Masih terjadi: 3 warga, bobot 3"; "Sudah selesai: 1 warga, bobot 1" | Lulus (stack lokal) | Lulus, konfirmasi dari akun lain menghitung ulang status (TC-10) | |
| 7 | Rekomendasi rute | Pilih tujuan, bandingkan rute | Beberapa rute dengan ETA dan risiko terpisah | Lulus (STB, 12 Des) | Lulus | Tabel 6.1.2 laporan akhir (loading dan success) |
| 8 | Rute memutar | Pilih rute yang melewati kejadian banjir uji | Ada rute "Memutar menghindari kejadian" | Lulus (pytest) | Lulus | |
| 9 | Simpan rute | Ketuk bookmark, buka Rute Saya, ketuk lagi | Rute muncul di Rute Saya; ketuk lagi menghapusnya | Lulus (API) | Lulus | |
| 10 | Rute aktif | Mulai rute, tutup dan buka aplikasi | Rute aktif tetap tampil di Home | | Lulus | |
| 11 | Peta dan pencarian tempat | Cari jalan, filter jenis, tombol lokasi saya | Peta pindah ke tempat; zoom mengikuti laporan yang tampil | Lulus (pytest, pencarian tempat) | Lulus | |
| 12 | Info banjir | Buka peta di area banjir PetaBencana | Titik banjir tampil | Lulus (API) | Lulus | |
| 13 | Sertifikasi (LumiSeal) | Ajari Lumi minimal dua penjelasan, lalu selesai | Sapaan Lumi, skor tampil; skor ≥ 75 menjadi Tersertifikasi | Lulus (lokal, LumiSeal asli) | Lulus, ujung ke ujung dengan LumiSeal (TC-11) | |
| 14 | Lari Aman (TrainTracker) | Masuk ke TrainTracker, buka jadwal | Jadwal luar ruangan, jarak dan pace, penilaian risiko | Lulus (Jest, contoh resmi) | Lulus (TC-12) | |
| 15 | Antrean moderasi | Masuk sebagai ADMIN, buka Antrean | Tab Diperdebatkan dan Akun berisiko, blokir akun | Lulus (API) | Lulus | |
| 16 | Langganan Plus | Checkout QRIS tiruan, kirim webhook uji | Paket menjadi Plus | Lulus (lokal) | Lulus, langganan aktif 30 hari (TC-13) | |
| 17 | Ganti password | Ganti password dari Akun | Tetap masuk di HP ini; rute aktif tidak hilang | Belum diuji otomatis | Lulus | |
| 18 | Batas request | Evaluasi rute beruntun | `429` dengan pesan tunggu | Lulus (gateway lokal) | Lulus | |
| 19 | Tanpa jaringan | Aktifkan mode pesawat, buka Home dan Peta | Pesan galat dan tombol Coba lagi; aplikasi tidak crash | Lulus (Jest) | Lulus (TC-14) | Tabel 6.1.2 laporan akhir (error) |
| 20 | Mitra tidak terjangkau | TrainTracker atau layanan integrasi mati | Banner kuning; jadwal TrainTracker dari cache terakhir | Lulus (Jest) | Lulus | |

## Uji integrasi API dengan kelompok lain

| Arah | Endpoint | Cara uji | Hasil | Bukti |
| --- | --- | --- | --- | --- |
| RUAS → LumiSeal | `POST /v1/sessions`, `/v1/student/reply`, `/v1/sessions/{id}/reply`, `/complete` | Sertifikasi dari aplikasi (no. 13) | Lokal lulus 9 Des. Production lulus dari aplikasi (TC-11) | _isi_ |
| RUAS → TrainTracker | `POST /auth/login`, `GET /partners/outdoor-profile` | Lari Aman dari aplikasi (no. 14) | Lulus dari aplikasi (TC-12) | _isi_ |
| TrainTracker → RUAS | `GET /api/road-risks` dengan API key `mitra` | Dari aplikasi TrainTracker | Key dibuat 9 Des, belum ada pemanggilan tercatat (dicek 20 Des) | Daftar API key ADMIN |
| RUAS saat mitra mati | Timeout, `503`, cache | No. 20 | Lulus (no. 20) | _isi_ |

## Belum diuji

- TrainTracker memanggil Risk API RUAS dengan API key production.
- Ketuk landmark (POI) di Apple Maps (iOS).
