# Handoff mobile v1.0.0

Ringkasan untuk anggota kelompok dan mitra tentang apa yang dipakai aplikasi mobile dan apa yang masih ditunggu. Detail layar ada di [README mobile](../../mobile/README.md), dan tampilannya mengikuti Figma [RUAS · Final](https://www.figma.com/design/OuhT7b8hjin2ERRz6mVqwy?node-id=74-177).

## Layanan yang dipanggil mobile

| Layanan | Base URL (env) | Autentikasi | Status |
| --- | --- | --- | --- |
| Core RUAS | `EXPO_PUBLIC_RUAS_API_BASE_URL` | Bearer RUAS, refresh token di SecureStore | Semua endpoint v1.0.0 dipakai |
| Layanan integrasi | `EXPO_PUBLIC_INTEGRATION_API_BASE_URL` | Bearer RUAS yang sama | Terhubung; obrolan sertifikasi dengan murid AI [LumiSeal](lumiseal.md) |
| TrainTracker | `EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL` | Token TrainTracker milik pengguna di SecureStore, diputus saat keluar dari RUAS | Terhubung ke `GET /partners/outdoor-profile` ([TrainTracker](traintracker.md)) |
| Google Maps (Android) | `GOOGLE_MAPS_ANDROID_API_KEY`, dibaca `app.config.js` saat build | Key dibatasi package dan SHA-1 | Perlu diisi operator build; package ID final belum ditentukan |

## Aturan yang dipegang mobile

- Mobile tidak menghitung ETA, risiko, status kejadian, atau tingkat pelapor. Semua dari server. Jarak rata-rata dan pace diambil dari ringkasan lari TrainTracker; satu-satunya olahan di ponsel adalah kompresi foto laporan sampai di bawah 500 KB.
- Tidak ada mode demo dan tidak ada data pengganti saat layanan gagal.
- Setiap layar data punya keadaan memuat, gagal dengan tombol coba lagi, kosong, dan banner layanan mitra tidak tersedia.
- Refresh token RUAS dan TrainTracker dijalankan satu proses dalam satu waktu, karena kedua layanan mencabut semua sesi bila refresh token lama dipakai ulang.

## Masih ditunggu

| Dari | Kebutuhan |
| --- | --- |
| Kelompok LumiSeal dan TrainTracker | Nama kontak untuk dokumen kesepakatan |
| Kelompok TrainTracker | Akun uji untuk demo Lari Aman, dan konfirmasi endpoint RUAS yang mereka pakai |
| Operator build | Key Google Maps (dibatasi ke package `fun.stei.antislop.ruas` dan SHA-1 keystore EAS, billing Google Cloud aktif). Keystore EAS sudah dibuat |
| Operator server | Layanan integrasi `antislop-int.stei.fun` (12 Des masih `530`) dan API key `integrasi` |

Perubahan dari versi sebelumnya: Faskes (Health) dan StepSafe dihapus dari aplikasi dan dokumentasi; mitra v1.0.0 adalah LumiSeal dan TrainTracker.
