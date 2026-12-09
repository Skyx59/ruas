# Laporan testing v1.0.0

Pemeriksaan 5 Desember 2026 di WSL2 (Linux x86_64), Python 3.12.3, Node.js 26.14.0, dan Docker Desktop (Engine 29.4.3). Semua tes dijalankan di komputer pengembangan. STB tidak diakses dan tidak ada deploy. Core RUAS, Mobile, dan bundle Android dijalankan ulang 9 Desember 2026 setelah aturan admin hanya memoderasi, radius saksi 300 m, `is_mine`, dan saran tempat saat mengetik.

## Ringkasan

| Bagian | Perintah | Hasil |
| --- | --- | --- |
| Core RUAS | `cd backend/core-service && .venv/bin/python -m pytest -q -W error::DeprecationWarning` | **386 lulus**, 0 gagal |
| Layanan integrasi | `cd integration && .venv/bin/python -m pytest -q` | **30 lulus**, 0 gagal |
| Mobile | `cd mobile && npm test` | **71 lulus** (6 suite), 0 gagal |
| Bundle Android | `npx expo export --platform android` | Lulus |
| Konfigurasi Expo | `npx expo config` dengan dan tanpa `GOOGLE_MAPS_ANDROID_API_KEY` | Key masuk ke konfigurasi Android hanya bila diisi, dan tidak tampil di konfigurasi publik |

## Core RUAS (pytest)

| File | Tes | Cakupan |
| --- | --- | --- |
| `test_api.py` | 22 | Health, buat dan baca laporan, validasi koordinat dan pagination, format error, kegagalan penyimpanan, OpenAPI |
| `test_database.py`, `test_migration.py` | 6 | `PRAGMA foreign_keys`, migrasi aditif dan idempoten dari skema lama, data lama utuh |
| `test_identity.py`, `test_identity_v1.py` | 35 | Login dan JWT (token rusak, akun nonaktif, leeway jam), peran dari database, batas login per IP dan per akun, profil, upgrade database v0.3.0 |
| `test_auth_register.py` | 22 | Registrasi email, password, dan nama; duplikat; batas per IP; CLI pembuatan akun |
| `test_auth_tokens.py` | 23 | Refresh bergilir, pemakaian ulang mencabut semua sesi, logout, masa sesi 30 hari, blokir saat login |
| `test_account_additions.py` | 29 | Nama akun privat, ganti password (403, batas bersama login, pencabutan token), reset password CLI oleh ADMIN dengan log, daftar laporan per kejadian tanpa identitas untuk publik, data pelapor untuk ADMIN, progres Terpercaya, migrasi `refresh_tokens` |
| `test_admin.py`, `test_api_keys.py` | 38 | Blokir akun, log moderasi, API key (jenis, cakupan, kuota harian WIB, pencabutan) |
| `test_client_ip.py` | 16 | IP klien dari header proxy tepercaya saja |
| `test_incidents.py`, `test_incident_status.py` | 74 | Penggabungan 150 m, masa berlaku, urutan status 1–8, konfirmasi, batas per tingkat, moderasi spam, keputusan ADMIN, laporan bersamaan, radius saksi 300 m untuk laporan dan konfirmasi (jarak, akurasi GPS), ADMIN tidak bisa melapor atau mengonfirmasi, `is_mine` |
| `test_reporting_profile.py` | 15 | Riwayat dan statistik milik sendiri, privasi pemilik di endpoint publik |
| `test_credibility.py` | 32 | Aturan tingkat dan bobot, sertifikasi (lulus, idempoten, 24 jam, versi panduan, akun ADMIN ditolak), terdukung dan terbantah |
| `test_environment.py` | 18 | Open-Meteo dan PetaBencana dengan cache, fallback cache lama, bukti banjir untuk `verified` |
| `test_routes.py` | 31 | Adapter ORS, saran tempat (ORS autocomplete, cache), fitur pribadi ditolak untuk ADMIN, risiko kejadian dan cuaca per jam melintas, jalan tertutup, preferensi, rute tersimpan per paket, peringatan Plus, lari aman, Risk API dan kuota, saran jam berangkat |
| `test_billing.py` | 25 | Checkout QRIS tiruan, ADMIN tidak bisa berlangganan, tanda tangan webhook, idempoten dan bersamaan, QR kedaluwarsa, perpanjangan tanpa tumpuk, status final, `/developer/usage` |

Tes memakai SQLite sementara dan tiruan untuk sumber eksternal (ORS, Open-Meteo, PetaBencana). Tidak ada request ke layanan pihak ketiga.

## Layanan integrasi (pytest)

| File | Tes | Cakupan |
| --- | --- | --- |
| `test_health.py` | 3 | Health hanya `{"status": "ok"}`, konfigurasi kosong dicatat di log, daftar endpoint |
| `test_lumiseal_adapter.py` | 4 | Adapter menjawab `CONTRACT_UNAVAILABLE` saat belum dikonfigurasi maupun sudah dikonfigurasi |
| `test_sessions.py` | 16 | Validasi token lewat core, cek sertifikasi (409), pakai ulang sesi, pemilik sesi, penerusan hasil |
| `test_webhook.py` | 7 | Verifikasi tanda tangan, sesi tidak dikenal, penerusan ke core, core tidak tersedia (503) |

Tiruan LumiSeal hanya ada di tes untuk menguji alur. Itu bukan kontrak LumiSeal.

## Mobile (Jest)

| File | Cakupan |
| --- | --- |
| `apiClients.test.js` | Base URL dan path aman, query, form, 204, pemetaan error ke Bahasa Indonesia, `Retry-After`, `CONTRACT_UNAVAILABLE`, jaringan gagal, timeout |
| `authSession.test.js` | Refresh satu proses untuk banyak 401 bersamaan, token baru dipakai ulang tanpa refresh kedua, refresh sebelum kedaluwarsa, refresh ditolak menghapus sesi, jaringan gagal tidak menghapus sesi, pemulihan dari SecureStore |
| `ruasAdapter.test.js` | Pemetaan kejadian (warna dan ikon status), rute (geometri, ETA, risiko), profil, laporan per kejadian dan `is_mine`, progres; login, registrasi dengan nama, logout, ganti password, laporan dan konfirmasi dengan posisi GPS, pesan penolakan radius dan akurasi, pesan admin hanya memoderasi, aturan saksi dan saran tempat, rute tersimpan, moderasi spam, dan blokir |
| `geo.test.js` | Jarak haversine untuk memandu aturan saksi 300 m |
| `validation.test.js` | Akun (email, password 12–128, nama), ganti password, laporan, rute, alasan moderasi, input lari, format angka dan cuaca |
| `trainTracker.test.js` | Pemetaan token, program (luar dan dalam ruangan), jarak rata-rata dan pace, satuan ambigu tidak ditebak, cache saat tidak terjangkau, pesan 429, tautkan dan putuskan |

## Pemeriksaan Docker lokal

| Pemeriksaan | Hasil |
| --- | --- |
| Core (Fase 6) | Stack `ruas-phase6-check` di port 18080: checkout QRIS tiruan, webhook bertanda tangan salah `401`, webhook valid mengaktifkan Plus, `/subscriptions/me` dan profil menunjukkan `plus`, `/developer/usage` tanpa key `401`. Stack dihapus setelahnya |
| Layanan integrasi (Fase 7) | Image `ruas-integration:1.0.0` di port 18100: health OK, container `healthy` sebagai UID 10001, sesi tanpa token `401`, webhook `503 CONTRACT_UNAVAILABLE`. Stack dihapus setelahnya |

## Belum diuji

- Aplikasi di perangkat fisik atau Expo Go (GPS, peta native, SecureStore, QR, pembukaan tautan LumiSeal).
- Rute nyata dari openrouteservice: `ORS_API_KEY` belum diisi, sehingga endpoint rute diuji dengan tiruan dan secara langsung menjawab `503 CONTRACT_UNAVAILABLE`.
- Sertifikasi end-to-end, karena kontrak LumiSeal belum tersedia.
- Respons program dan sesi TrainTracker dengan akun nyata, karena bentuknya belum dipastikan.
- Build image ARM64, migrasi pada data production, dan smoke test HTTPS di STB. Ini menunggu operator ([deployment](../deployment/README.md)).
- Build APK dan signing EAS.
