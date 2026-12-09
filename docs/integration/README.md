# Integrasi antarkelompok

RUAS, LumiSeal, dan TrainTracker adalah aplikasi independen dengan backend, database, dan source code masing-masing. Integrasi hanya lewat REST API. Tidak ada database bersama, dan tidak ada layanan integrasi yang berjalan di STB.

| Mitra | Arah | Dipakai untuk | Tempat integrasi | Status |
| --- | --- | --- | --- | --- |
| [LumiSeal](lumiseal.md) | RUAS memakai LumiSeal | Sertifikasi Pelapor | Layanan integrasi RUAS (`integration/`, di luar STB) | Terhubung ke Partner API LumiSeal `/v1` (sesi mitra dengan `X-API-Key`); diuji ujung ke ujung 9 Desember 2026 |
| [TrainTracker](traintracker.md) | RUAS memakai TrainTracker | Jadwal luar ruangan dan ringkasan lari untuk Lari Aman | Langsung dari mobile dengan token pengguna | Terhubung ke Open Host Service TrainTracker (`GET /partners/outdoor-profile`) |
| TrainTracker | TrainTracker memakai RUAS | Kondisi luar ruangan (cuaca dan risiko jalan) di aplikasi mereka | Core RUAS, header `X-API-Key` | Menunggu API key `mitra` setelah deploy v1.0.0 |
| Kelompok lain | Kelompok lain memakai RUAS | Risk API (`GET /api/road-risks`) | Core RUAS, header `X-API-Key` | Tersedia; key dibuat ADMIN (jenis `mitra` 1.000 per hari, `bisnis` 50.000 per hari) |

Layanan pihak ketiga (bukan kelompok) dipakai core di balik adapter: openrouteservice (rute dan geocoding), Open-Meteo (cuaca), PetaBencana (laporan banjir), dan penyedia QRIS (saat ini tiruan). Rinciannya ada di [DDD](../ddd/README.md).

## Prinsip

- Kesepakatan tiap mitra (endpoint, format data, batas pemanggilan, kontak) ada di dokumennya masing-masing.
- Kontrak yang belum pasti tidak dikarang. Bagian itu berada di balik adapter dan menjawab `503 CONTRACT_UNAVAILABLE` sampai kontraknya tersedia.
- Token RUAS tidak dikirim ke mitra, dan token mitra tidak dikirim ke RUAS.
- Key rahasia tidak ditanam di aplikasi mobile. Nilai `EXPO_PUBLIC_*` hanya berisi base URL. Key rahasia mitra hanya dipakai layanan server (core atau layanan integrasi) lewat `.env`.
- Kegagalan mitra tidak diganti data tiruan. Mobile menampilkan banner layanan mitra tidak tersedia. TrainTracker memakai cache terakhir dengan label waktu.

Kebutuhan mobile terhadap tiap layanan dirangkum di [handoff mobile](mobile-handoff.md).
