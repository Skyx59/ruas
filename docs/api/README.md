# Kontrak REST API RUAS v1.0.0

Core RUAS berjalan di STB di belakang Nginx dan Cloudflare Tunnel. Base URL publik `https://antislop.stei.fun/api`, lokal `http://127.0.0.1/api`. Swagger UI ada di `/api/docs` dan skema OpenAPI di `/api/openapi.json`; skema itu sumber kebenaran untuk nama field. Layanan integrasi sertifikasi berjalan terpisah di `https://antislop-int.stei.fun/api` ([README integrasi](../../integration/README.md)).

Untuk contoh siap pakai berbasis curl, lihat [Panduan Cepat](panduan-cepat.md).

## Perubahan dari Tugas 2

- `PATCH /api/road-reports/{id}/verification` **dihapus**. Status tidak lagi ditetapkan ADMIN per laporan. Laporan digabung menjadi **kejadian**, dan statusnya dihitung server dari bobot laporan dan **konfirmasi warga** (`POST /api/incidents/{id}/confirmations`). ADMIN hanya **moderator**: memutus kejadian `disputed` (`PATCH /api/incidents/{id}/resolution`), menghapus laporan spam (`PATCH /api/road-reports/{id}/moderation`), memblokir akun, dan mengelola API key. ADMIN tidak bisa memberi status `verified`.
- **ADMIN hanya memoderasi.** Akun ADMIN mendapat `403` untuk fitur pengguna: melapor, mengonfirmasi, membeli Plus, rute tersimpan, peringatan rute, dan penilaian lari. Sertifikasi untuk `user_id` milik ADMIN juga ditolak (`403`). Data lama tidak diubah.
- **Saksi di lokasi.** Laporan dan konfirmasi wajib membawa `position` (`latitude`, `longitude`, `accuracy_meters` ≤ 100), yaitu fix GPS pengirim. Jaraknya ke titik laporan atau kejadian paling jauh 300 m ditambah akurasi; lebih jauh mendapat `422` dengan `issues[].field` `["body","position"]`. Posisi ini hanya diperiksa, tidak disimpan. Aturannya ada di `GET /road-reports/rules`.
- Login memakai email, dengan refresh token bergilir. Registrasi publik tersedia.
- Modul baru: kredibilitas pelapor, data lingkungan, rekomendasi rute, langganan, dan Risk API untuk mitra.
- Kolom `verification_status` lama dibiarkan di database dan tidak dipakai lagi.

## Konvensi

- **Error** selalu `{"error": {"code", "message", "issues"}}`. `issues` berisi lokasi dan pesan field untuk `422`. `401` memakai header `WWW-Authenticate`, dan `429` memakai `Retry-After` (detik).
- **Kontrak mitra belum pasti** → `503` dengan `code` `CONTRACT_UNAVAILABLE`, tanpa data tiruan. Contohnya: ORS key kosong, panduan sertifikasi belum diisi, secret pembayaran kosong.
- **Batas pemanggilan di gateway** (per IP klien, nilai awal usulan): semua `/api/` 10 request per detik dengan lonjakan 40; `POST /routes/evaluate` 12 per menit dengan lonjakan 6, karena memakai kuota openrouteservice. Melebihi batas: `429` berformat error RUAS dengan `Retry-After`. Kuota harian API key mitra dihitung terpisah oleh core.
- **Waktu** dalam ISO 8601 dengan zona. Koordinat dalam derajat desimal (`latitude`, `longitude`). Geometri rute berupa `[longitude, latitude]`.
- **Status kejadian dan risiko dievaluasi saat dibaca.** Tidak ada scheduler.

## Autentikasi

| Cara | Dipakai untuk |
| --- | --- |
| `Authorization: Bearer <access_token>` | Pengguna aplikasi. JWT HS256, 30 menit |
| `X-API-Key: <key>` | Mitra (`risk:read`) dan layanan integrasi (`certifications:write`) |

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| POST `/auth/register` | Publik | `{email, password (12–128), display_name (1–50)}` → `201` akun. Email duplikat `409`. 20 per jam per IP |
| POST `/auth/token` | Publik | Form OAuth2, `username` berisi email → `access_token` (30 menit) dan `refresh_token` (30 hari sejak login). Salah: `401`. Batas 20 per menit per IP dan 10 per menit per akun |
| POST `/auth/refresh` | Publik | `{refresh_token}` → pasangan baru. Token bergilir; memakai ulang token lama mencabut semua sesi akun (`401`). Klien wajib menjalankan satu refresh dalam satu waktu |
| POST `/auth/logout` | Publik | `{refresh_token}` → selalu `204` |
| GET, PATCH `/auth/me` | Login | Akun sendiri; PATCH `{display_name}` |
| POST `/auth/me/password` | Login | `{current_password, new_password}` → `204`, semua refresh token dicabut. Password lama salah `403`. Berbagi batas login per akun |
| GET `/auth/me/profile` | Login | Akun, statistik kontribusi, tingkat dan sertifikasi, paket |

`display_name` hanya terlihat pemilik akun dan ADMIN. Reset password lewat email tidak ada: ADMIN mereset lewat CLI server ([identity](../../backend/core-service/src/modules/identity/README.md)).

## Road Condition

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| POST `/road-reports` | USER | `{latitude, longitude, description (1–500), incident_type, severity, location_label?, position}` → `201`, respons memuat `incident_id` dan `incident_status`. Batas per jam: Baru 3, Tersertifikasi 6, Terpercaya 10 (`429`) |
| GET `/road-reports` | Publik | `type`, `since`, `lat`, `lon`, `radius` (≤ 20.000 m), `limit`, `offset`. Tanpa identitas pelapor |
| GET `/road-reports/{id}` | Publik | Detail laporan |
| POST `/road-reports/{id}/photo` | USER, pelapor | Multipart, field `photo`: satu JPEG maks. 500 KB (aplikasi mengompres lebih dulu) → `201 {report_id, bytes}`. Mengganti foto lama. Bukan JPEG `415`, terlalu besar `413`, bukan pelapor `403`, kejadian tidak aktif atau laporan spam `409`, penyimpanan 2 GB penuh `507` |
| GET `/road-reports/{id}/photo` | Publik | `image/jpeg` selama kejadiannya aktif; `404` bila tidak ada |
| GET `/road-reports/rules` | Publik | `{radius_meters: 300, max_accuracy_meters: 100, max_age_seconds: 120}`. Umur fix GPS diperiksa aplikasi, karena server tidak bisa memastikan waktu dari ponsel |
| GET `/road-reports/mine` | Login | Riwayat milik sendiri |
| PATCH `/road-reports/{id}/moderation` | ADMIN | `{status: "spam", reason?}` → `204`, dicatat di `moderation_logs`; fotonya ikut dihapus. `reason` berupa catatan opsional (maks. 500 karakter) |
| GET `/incidents` | Publik (token opsional) | `lat`, `lon`, `radius`, `type`, `status` (dapat diulang; bawaan status aktif). Dengan token terisi `can_confirm` dan `my_confirmation` |
| GET `/incidents/{id}` | Publik (token opsional) | Seperti di atas ditambah `reports[]` (`id`, `created_at`, `severity`, `description`, `has_photo`). Dengan token, `is_mine` menandai laporan milik pemanggil. Untuk ADMIN, tiap laporan memuat `reporter` (`id`, `display_name`, `level`, `refuted_ratio`); publik dan USER tidak pernah melihat identitas pelapor |
| POST `/incidents/{id}/confirmations` | USER | `{state: "ongoing" \| "cleared", position}`, dari dalam 300 m kejadian; satu per akun dan bisa diubah. Pelapor kejadian `403`, kejadian tidak aktif `409`, 30 per jam |
| PATCH `/incidents/{id}/resolution` | ADMIN | Hanya untuk `disputed`: `{decision: "confirmed" \| "resolved", reason}`. ADMIN yang dulu ikut melapor atau mengonfirmasi (sebelum menjadi ADMIN) `403` |

Kejadian memuat `status` (`unconfirmed`, `confirmed`, `verified`, `disputed`, `resolved`, `expired`), `report_count`, `ongoing_weight` dan `cleared_weight` beserta jumlah akunnya, `last_activity_at`, dan `expires_at`. Aturan lengkapnya ada di [ATURAN DOMAIN](../ddd/reporting-and-routing.md).

## Contributor Credibility

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/credibility/me` | Login | `tier`, `weight`, `certification`, `track_record`, `report_quota`, dan `progress` (`certified`, `supported_reports`, `supported_required`, `refuted_ratio`, `refuted_max`, `next_level`) |
| GET `/credibility/guide` | Publik | `{version, pdf_url}` panduan pelapor; `503` bila belum dikonfigurasi |
| GET `/credibility/guide/pdf` | Publik | PDF Panduan Pelaporan RUAS versi 1.0 yang dibundel di core (sumber: `docs/panduan/panduan-pelaporan-ruas.md`). Arahkan `RUAS_CERTIFICATION_GUIDE_URL` ke sini |
| POST `/credibility/certifications` | X-API-Key `certifications:write` | Hasil sesi LumiSeal dari layanan integrasi; idempoten per `session_id` |

## Environmental Data

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/environment/weather` | Publik | `lat`, `lon`, `at?` → suhu, curah hujan, peluang hujan, kode cuaca WMO, angin, `fetched_at`, dan `stale`. Sumber Open-Meteo dengan cache SQLite; bila sumber gagal, cache terakhir dipakai beserta waktunya |
| GET `/environment/floods` | Publik | `lat`, `lon`, `radius?` (bawaan 2.000 m, maks. 20.000) → laporan banjir PetaBencana 6 jam terakhir, terdekat lebih dulu: `id`, koordinat, `created_at`, `flood_depth_cm`, `distance_meters`, serta `fetched_at` dan `stale`. Diperbarui paling sering tiap 10 menit; bila sumber gagal, cache terakhir dipakai. `503` bila belum ada cache sama sekali |

Laporan banjir yang sama juga dipakai secara internal untuk status `verified` (flood) dan penilaian risiko rute.

## Route Recommendation

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/places/search` | Login | `q`, `lat?`, `lon?` → tempat dari geocoding ORS |
| GET `/places/autocomplete` | Login | `q` (≥ 3 huruf), `lat?`, `lon?` → saran saat mengetik dari ORS autocomplete, maks. 5, bentuk sama dengan `/places/search`, cache 5 menit |
| POST `/routes/evaluate` | Publik (token opsional) | `{origin, destination, mode: driving \| foot, preference: fastest \| balanced \| safest, depart_at?, round_trip?}` → rute dengan `eta_seconds`, `distance_meters`, `arrival_at`, `risk_score`, `risk_level`, `hazards`, `reasons`, `geometry`, dan `data_updated_at`. Plus mendapat `departure_suggestions` |
| GET `/road-risks` | Login atau X-API-Key `risk:read` | Risiko area `lat`, `lon`, `radius`, `at`. Ini **Risk API** untuk mitra |
| GET, POST `/saved-routes`; DELETE `/saved-routes/{id}` | USER | Batas per paket: Gratis 1, Plus 10 (`403`) |
| GET `/alerts` | USER, Plus | Risiko tiap rute tersimpan, dihitung saat diminta |
| POST `/running/assess` | USER | `{latitude, longitude, start_at, average_distance_meters, pace_minutes_per_km}` → risiko area, jam lain yang lebih rendah risikonya, dan rute melingkar (Plus) |

Bila salah satu rute melewati kejadian, core meminta ORS sekali lagi dengan area kejadian itu dihindari (radius 80 m, nilai awal usulan). Rute baru yang berbeda ditandai `avoids_hazards: true`, sehingga selalu ada pembanding saat ada kejadian di jalan. ETA dan jarak selalu dari openrouteservice tanpa tambahan menit tetap. Bila `ORS_API_KEY` kosong, endpoint rute dan tempat menjawab `503 CONTRACT_UNAVAILABLE`.

## Subscription and Billing

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/plans` | Publik | Gratis dan Plus (Rp15.000, 30 hari) |
| POST `/subscriptions/checkout` | USER | QRIS tiruan → `transaction_id`, `qr_payload`, `expires_at` (15 menit). Charge yang belum kedaluwarsa dipakai ulang (`200`) |
| GET `/subscriptions/me` | Login | Paket, `active_until`, dan transaksi terakhir |
| POST `/payments/webhook` | Tanda tangan HMAC | Header `X-Signature` berisi HMAC-SHA256 atas body mentah dengan `PAYMENT_WEBHOOK_SECRET`. Idempoten |
| GET `/developer/usage` | X-API-Key | Pemakaian dan kuota key hari ini; tidak menghitung kuota |

## ADMIN

| Method dan path | Keterangan |
| --- | --- |
| GET `/admin/moderation-queue` | Kejadian `disputed` yang menunggu keputusan, dan akun berisiko: minimal 3 laporan dengan rasio terbantah mencapai batas penurunan tingkat (20%). Tiap akun memuat `display_name`, `email`, status aktif, tingkat, jumlah laporan, terdukung, terbantah, dan rasionya. Dihitung saat diminta |
| PATCH `/admin/users/{id}/status` | `{status: "active" \| "blocked", reason?}`, `reason` catatan opsional (maks. 500 karakter). Blokir mencabut semua refresh token; laporan akun tetap tersimpan. Tidak bisa untuk akun sendiri (`409`) |
| GET, POST `/admin/api-keys`; DELETE `/admin/api-keys/{id}` | Jenis `mitra` (1.000 per hari), `bisnis` (50.000 per hari), `integrasi` (10.000 per hari). Key tampil sekali saat dibuat. Kuota direset tengah malam WIB |

Setiap aksi ADMIN dicatat di `moderation_logs` (pelaku, waktu, aksi, sasaran). Keputusan kejadian dan pengelolaan API key wajib membawa `reason` (5–500 karakter); hapus spam dan blokir/aktifkan akun cukup dengan catatan opsional. Akun ADMIN tidak bisa melapor, mengonfirmasi, membeli Plus, atau memakai rute tersimpan dan penilaian lari.

## Demonstrasi lewat Swagger UI

1. Buka `/api/docs`, jalankan `POST /auth/register`, lalu **Authorize** dengan email dan password akun itu.
2. Buat laporan dengan `POST /road-reports` (sertakan `position` di dekat titik laporan), lalu buka `GET /incidents/{incident_id}`: status `unconfirmed`, `report_count` 1.
3. Login dengan akun kedua, kirim `POST /incidents/{id}/confirmations` `{"state": "ongoing", "position": {...}}`, lalu lihat bobot dan status berubah. Akun pelapor yang mencoba konfirmasi mendapat `403`.
4. Sebagai ADMIN (dibuat lewat CLI), buka kejadian yang sama untuk melihat `reporter`, atau putuskan kejadian `disputed` dengan alasan.

## Layanan integrasi (di luar STB)

Base URL `https://antislop-int.stei.fun/api`, memakai token RUAS yang sama. Detail di [README integrasi](../../integration/README.md).

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/health` | Publik | `{"status": "ok"}` |
| POST `/api/certifications/sessions` | Token RUAS | Membuka sesi mitra LumiSeal (ID `psess_...`, transkrip kosong, `expires_at`); sesi aktif yang belum kedaluwarsa dipakai ulang (`200`) |
| GET `/api/certifications/sessions/{id}` | Token RUAS, pemilik | Sesi dan transkrip |
| POST `/api/certifications/sessions/{id}/messages` | Token RUAS, pemilik | `{text}` → pertanyaan lanjutan LumiSeal |
| POST `/api/certifications/sessions/{id}/finish` | Token RUAS, pemilik | Penilaian LumiSeal; skor `overall` diteruskan ke `POST /credibility/certifications`. Lulus bila minimal 75 |

Status kontrak mitra: [LumiSeal](../integration/lumiseal.md) dan [TrainTracker](../integration/traintracker.md).
