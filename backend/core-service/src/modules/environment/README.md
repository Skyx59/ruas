# Environmental Data

Modul ini mengambil data lingkungan dari sumber publik dan menyimpannya di SQLite beserta waktu pengambilannya (`fetched_at`). Tidak ada scheduler: data diambil saat dibutuhkan, hanya bila cache sudah basi, dengan batas waktu 5 detik. Bila sumber gagal, cache terakhir tetap dipakai beserta waktunya. Semua angka ada di `constants.py`.

| Sumber | Data | Cache | Dipakai oleh |
| --- | --- | --- | --- |
| [Open-Meteo](https://open-meteo.com/) | Prakiraan per jam: suhu, curah hujan, peluang hujan, kode cuaca WMO, angin | Per petak ~5,5 km, diambil ulang setelah 1 jam, disimpan 2 hari | `GET /api/environment/weather`, penilaian risiko rute (Fase 5) |
| [PetaBencana](https://petabencana.id/) | Laporan banjir 24 jam terakhir (titik, waktu, kedalaman) | Per laporan, diambil paling sering tiap 10 menit, disimpan 7 hari | Aturan `verified` untuk flood (laporan dalam 300 m dan 1 jam), risiko rute (Fase 5) |

- Penyegaran PetaBencana dilakukan sebelum transaksi tulis Road Condition dibuka, sehingga tidak ada request jaringan saat database terkunci. Hanya satu penyegaran berjalan dalam satu waktu.
- Kedua sumber tidak memerlukan API key. Base URL bisa diganti lewat `OPEN_METEO_BASE_URL` dan `PETABENCANA_BASE_URL`.
- Data Open-Meteo berlisensi CC BY 4.0; tampilkan atribusi "Open-Meteo" di aplikasi. Atribusi PetaBencana juga perlu ditampilkan saat datanya ditampilkan.

## Endpoint

`GET /api/environment/weather?lat=&lon=&at=` mengembalikan prakiraan untuk jam yang memuat `at` (bawaan: sekarang; tanpa offset dibaca sebagai UTC), beserta `source`, `fetched_at`, dan `stale` (`true` bila disajikan dari cache karena sumber gagal). `404` bila jam di luar rentang prakiraan; `503` bila sumber gagal dan belum ada cache.

`GET /api/environment/floods?lat&lon&radius` (P2) menampilkan laporan banjir PetaBencana 6 jam terakhir di sekitar titik, terdekat lebih dulu (radius bawaan 2 km, maks. 20 km, paling banyak 100). Data yang sama dipakai untuk verifikasi kejadian banjir dan risiko rute. Bila PetaBencana tidak bisa dihubungi, cache terakhir dikirim dengan `stale: true`; tanpa cache sama sekali `503`. Konstanta jendela waktu dan radius ada di `constants.py`.
