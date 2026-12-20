# Integrasi antarkelompok

RUAS, LumiSeal, dan TrainTracker adalah aplikasi independen dengan backend, database, dan source code masing-masing. Integrasi hanya lewat REST API. Tidak ada database bersama, dan tidak ada layanan integrasi yang berjalan di STB.

| Mitra | Arah | Dipakai untuk | Tempat integrasi | Status |
| --- | --- | --- | --- | --- |
| [LumiSeal](lumiseal.md) | RUAS memakai LumiSeal | Sertifikasi Pelapor | Layanan integrasi RUAS (`integration/`, di luar STB) | Kode terhubung ke Partner API LumiSeal `/v1` (`X-API-Key`) lewat `https://antislop-int.stei.fun/api`. Diuji ujung ke ujung secara lokal 9 Desember 2026, lalu dari aplikasi di production (TC-11 laporan akhir) |
| [TrainTracker](traintracker.md) | RUAS memakai TrainTracker | Jadwal luar ruangan dan ringkasan lari untuk Lari Aman | Langsung dari mobile dengan token pengguna | Terhubung ke Open Host Service TrainTracker (`GET /partners/outdoor-profile`) |
| TrainTracker | TrainTracker memakai RUAS | Kondisi luar ruangan (cuaca dan risiko jalan) di aplikasi mereka | Core RUAS, header `X-API-Key` untuk risiko jalan | Core v1.0.0 sudah di STB (12 Desember). API key `mitra` untuk TrainTracker dibuat 9 Desember 2026, belum ada pemanggilan tercatat (dicek 20 Desember 2026) |
| Kelompok lain | Kelompok lain memakai RUAS | Risk API (`GET /api/road-risks`) | Core RUAS, header `X-API-Key` | Tersedia; key dibuat ADMIN (jenis `mitra` 1.000 per hari, `bisnis` 50.000 per hari) |

Layanan pihak ketiga (bukan kelompok) dipakai core di balik adapter: openrouteservice (rute dan geocoding), Open-Meteo (cuaca), PetaBencana (laporan banjir), dan penyedia QRIS (saat ini tiruan). Rinciannya ada di [DDD](../ddd/README.md).

## Akses untuk kelompok lain

Spek meminta setiap kelompok menyediakan API publik, dokumentasi, API key, dan satu akun uji.

| Hal | Isi |
| --- | --- |
| Base URL | `https://antislop.stei.fun/api` |
| Dokumentasi | Swagger UI `https://antislop.stei.fun/api/docs`, [kontrak API](../api/README.md), [Panduan Cepat curl](../api/panduan-cepat.md), `backend/README.pdf` |
| Endpoint utama untuk mitra | `GET /api/road-risks` (Risk API, `X-API-Key`), `GET /api/incidents` dan `GET /api/environment/weather` (publik, dibatasi rate limit) |
| Cara meminta API key | Hubungi tim RUAS (kontak di bawah). ADMIN membuat key jenis `mitra` lewat layar API Key Mitra atau `POST /api/admin/api-keys`; key dikirim sekali secara pribadi, tidak ditulis di repo |
| Kuota | `mitra` 1.000 request per hari, `bisnis` 50.000 per hari, direset tengah malam WIB; sisa kuota di `GET /api/developer/usage` |
| Pencabutan | Key dicabut per kelompok tanpa memengaruhi kelompok lain; pemanggilan dengan key yang dicabut menjawab `401` |
| Akun uji | Email `a3@gmail.com`, password `123456789aaa` (akun USER khusus uji, tanpa data pribadi) |
| Kontak tim RUAS | Ahmad Aditya Ar Rasyid (18224023@std.stei.itb.ac.id) dan Rezky Muhammad H B (18224033@std.stei.itb.ac.id) |
| Laporan bug | GitHub Issue di `https://github.com/Skyx59/ruas/issues` |

## Bukti integrasi

Spek meminta bukti pemanggilan dijelaskan di README dan ditunjukkan di video. Data di bawah diambil dari aplikasi dan daftar API key ADMIN di core production.

| Arah | Bukti | Hasil |
| --- | --- | --- |
| RUAS → LumiSeal | Sertifikasi dari aplikasi, ujung ke ujung (TC-11 di [laporan testing](../testing/README.md)) | Lulus. Skor dari LumiSeal tercatat di core dan tingkat pelapor naik |
| Layanan integrasi → core | API key `integrasi` (scope `certifications:write`) | 5 pemanggilan, terakhir 12 Desember 2026 pukul 17.30 WIB (dicek 20 Desember 2026) |
| RUAS → TrainTracker | Lari Aman dari aplikasi (TC-12) | Lulus. Jadwal luar ruangan, jarak, dan pace dari `GET /partners/outdoor-profile` dinilai risikonya oleh core |
| TrainTracker → RUAS | API key `mitra` untuk TrainTracker (scope `risk:read`) | Key tersedia sejak 9 Desember 2026, belum ada pemanggilan tercatat |

Screenshot aplikasi dan log pemanggilan ditunjukkan di video penjelasan.

## Prinsip

- Kesepakatan tiap mitra (endpoint, format data, batas pemanggilan, kontak) ada di dokumennya masing-masing.
- Kontrak yang belum pasti tidak dikarang. Bagian itu berada di balik adapter dan menjawab `503 CONTRACT_UNAVAILABLE` sampai kontraknya tersedia.
- Token RUAS tidak dikirim ke mitra, dan token mitra tidak dikirim ke RUAS.
- Key rahasia tidak ditanam di aplikasi mobile. Nilai `EXPO_PUBLIC_*` hanya berisi base URL. Key rahasia mitra hanya dipakai layanan server (core atau layanan integrasi) lewat `.env`.
- Kegagalan mitra tidak diganti data tiruan. Mobile menampilkan banner layanan mitra tidak tersedia. TrainTracker memakai cache terakhir dengan label waktu.

Kebutuhan mobile terhadap tiap layanan dirangkum di [handoff mobile](mobile-handoff.md).
