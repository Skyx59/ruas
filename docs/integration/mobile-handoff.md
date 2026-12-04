# Handoff mobile v1.0.0

Ringkasan untuk anggota kelompok dan mitra tentang apa yang dipakai aplikasi mobile dan apa yang masih ditunggu. Detail layar ada di [README mobile](../../mobile/README.md), dan tampilannya mengikuti Figma [RUAS · Final](https://www.figma.com/design/OuhT7b8hjin2ERRz6mVqwy?node-id=74-177).

## Layanan yang dipanggil mobile

| Layanan | Base URL (env) | Autentikasi | Status |
| --- | --- | --- | --- |
| Core RUAS | `EXPO_PUBLIC_RUAS_API_BASE_URL` | Bearer RUAS, refresh token di SecureStore | Semua endpoint v1.0.0 dipakai |
| Layanan integrasi | `EXPO_PUBLIC_INTEGRATION_API_BASE_URL` | Bearer RUAS yang sama | Terhubung; sertifikasi menunggu kontrak [LumiSeal](lumiseal.md) |
| TrainTracker | `EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL` | Token TrainTracker milik pengguna di SecureStore | Auth terhubung; bentuk respons program dan sesi menunggu konfirmasi ([TrainTracker](traintracker.md)) |
| Google Maps (Android) | `GOOGLE_MAPS_ANDROID_API_KEY`, dibaca `app.config.js` saat build | Key dibatasi package dan SHA-1 | Perlu diisi operator build; package ID final belum ditentukan |

## Aturan yang dipegang mobile

- Mobile tidak menghitung ETA, risiko, status kejadian, atau tingkat pelapor. Semua dari server. Satu-satunya hitungan adalah jarak rata-rata dan pace dari sesi TrainTracker, sebagai input penilaian jadwal lari.
- Tidak ada mode demo dan tidak ada data pengganti saat layanan gagal.
- Setiap layar data punya keadaan memuat, gagal dengan tombol coba lagi, kosong, dan banner layanan mitra tidak tersedia.
- Refresh token RUAS dan TrainTracker dijalankan satu proses dalam satu waktu, karena kedua layanan mencabut semua sesi bila refresh token lama dipakai ulang.

## Masih ditunggu

| Dari | Kebutuhan |
| --- | --- |
| Kelompok LumiSeal | API `/api/v1` untuk sesi, API key, status sesi, skema hasil, dan webhook. Lihat [lumiseal.md](lumiseal.md) |
| Kelompok TrainTracker | Dokumentasi respons login, program, dan sesi. Lihat [traintracker.md](traintracker.md) |
| RUAS (P2 yang ditunda) | Endpoint foto laporan, `GET /admin/moderation-queue` (akun berisiko), dan `GET /environment/floods` |
| Operator build | Package ID Android, key Google Maps, dan signing EAS untuk APK |

Perubahan dari versi sebelumnya: Faskes (Health) dan StepSafe dihapus dari aplikasi dan dokumentasi; mitra v1.0.0 adalah LumiSeal dan TrainTracker.
