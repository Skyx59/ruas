# Integrasi antarkelompok

RUAS, LumiSeal, dan TrainTracker adalah aplikasi independen dengan backend, database, dan source code masing-masing. Integrasi hanya lewat REST API. Tidak ada database bersama, dan tidak ada layanan integrasi yang berjalan di STB.

| Mitra | Arah | Dipakai untuk | Tempat integrasi | Status |
| --- | --- | --- | --- | --- |
| [LumiSeal](lumiseal.md) | RUAS memakai LumiSeal | Sertifikasi Pelapor | Layanan integrasi RUAS (`integration/`, di luar STB) | Kontrak `/api/v1` belum tersedia; adapter menjawab `503 CONTRACT_UNAVAILABLE` |
| [TrainTracker](traintracker.md) | RUAS memakai TrainTracker | Jadwal dan riwayat lari untuk Lari Aman | Langsung dari mobile dengan token pengguna | Auth sudah pasti; bentuk respons program dan sesi ditandai `PERLU DICEK` |
| Kelompok lain | Kelompok lain memakai RUAS | Risk API (`GET /api/road-risks`) | Core RUAS, header `X-API-Key` | Tersedia; key dibuat ADMIN (jenis `mitra` 1.000 per hari, `bisnis` 50.000 per hari) |

Layanan pihak ketiga (bukan kelompok) dipakai core di balik adapter: openrouteservice (rute dan geocoding), Open-Meteo (cuaca), PetaBencana (laporan banjir), dan penyedia QRIS (saat ini tiruan). Rinciannya ada di [DDD](../ddd/README.md).

## Prinsip

- Kontrak yang belum pasti tidak dikarang. Bagian itu berada di balik adapter dan menjawab `503 CONTRACT_UNAVAILABLE` sampai kontraknya tersedia.
- Token RUAS tidak dikirim ke mitra, dan token mitra tidak dikirim ke RUAS.
- Key rahasia tidak ditanam di aplikasi mobile. Nilai `EXPO_PUBLIC_*` hanya berisi base URL. Key rahasia mitra hanya dipakai layanan server (core atau layanan integrasi) lewat `.env`.
- Kegagalan mitra tidak diganti data tiruan. Mobile menampilkan banner layanan mitra tidak tersedia. TrainTracker memakai cache terakhir dengan label waktu.

Kebutuhan mobile terhadap tiap layanan dirangkum di [handoff mobile](mobile-handoff.md).
