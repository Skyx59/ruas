# Road Condition

Modul ini mengelola laporan warga, kejadian (gabungan laporan), konfirmasi warga, dan moderasi. Semua angka ada di `constants.py`; aturan status ada di `status.py` sebagai fungsi murni.

## Laporan dan kejadian

- Laporan adalah klaim satu akun: koordinat, `incident_type` (`flood`, `traffic`, `obstacle`), `severity` (`low`, `medium`, `high`), deskripsi, dan label lokasi opsional. Jenis dan keparahan wajib untuk laporan baru.
- Laporan baru masuk ke kejadian **sejenis** yang masih aktif dalam radius **150 m** (yang terdekat bila ada beberapa). Bila tidak ada, laporan memulai kejadian baru. Titik pusat kejadian tetap di laporan pertama.
- **Saksi di lokasi:** laporan dan konfirmasi membawa `position` (fix GPS pengirim, akurasi ≤ 100 m). Jarak posisi itu ke titik laporan atau kejadian paling jauh `WITNESS_RADIUS_METERS` (300 m) ditambah akurasinya; lebih jauh ditolak `422`. Posisi hanya diperiksa (`queries.require_witness`), tidak disimpan. Umur fix (≤ 120 detik) dan lokasi palsu diperiksa aplikasi, karena server tidak bisa memastikan data waktu dari ponsel. `GET /api/road-reports/rules` membagikan angka ini ke aplikasi.
- Keparahan kejadian adalah keparahan tertinggi dari laporan yang tampil.
- Masa berlaku: traffic 2 jam, flood 6 jam, obstacle 24 jam, dihitung ulang dari laporan atau konfirmasi `ongoing` terakhir. Konfirmasi `ongoing` yang kemudian diubah menjadi `cleared` tetap dihitung sebagai aktivitas pada saat diberikan, sehingga mengubah konfirmasi tidak memperpendek masa berlaku.
- Laporan yang tersimpan sebelum v1.0.0 tidak dibuatkan kejadian. Kolom `verification_status` lama dibiarkan dan tidak dipakai.

## Status

Status dihitung setiap kali data dibaca (tanpa scheduler), berurutan:

1. `resolved` bila ADMIN memutus selesai
2. `expired` bila masa berlaku habis
3. `confirmed` bila ADMIN memutus masih terjadi
4. `disputed` bila bobot kedua sisi masing-masing minimal 3
5. `resolved` bila bobot selesai ≥ bobot masih terjadi dan berasal dari minimal 2 akun
6. `verified` bila bobot masih terjadi ≥ 5 dari minimal 3 akun dengan minimal 1 akun Terpercaya, atau (flood) ada laporan PetaBencana dalam 300 m dan 1 jam (disambungkan pada Fase 4)
7. `confirmed` bila bobot masih terjadi ≥ 3 dari minimal 2 akun
8. `unconfirmed`

Bobot masih terjadi = bobot para pelapor (satu kali per akun) + konfirmasi `ongoing`. Bobot selesai = konfirmasi `cleared`. Bobot akun berasal dari tingkatnya (Baru 1, Tersertifikasi 1,5, Terpercaya 2); kode tingkat di API: `baru`, `tersertifikasi`, `terpercaya`. Tingkat dihitung modul Contributor Credibility ([README](../credibility/README.md)).

Waktu pertama kejadian mencapai `confirmed`/`verified` (`supported_at`) dan waktu pertama kerumunan menyelesaikannya lewat aturan 5 (`crowd_resolved_at`) disimpan untuk aturan kredibilitas. Keduanya hanya catatan waktu; status tetap selalu dihitung ulang, sehingga kejadian yang selesai oleh kerumunan menjadi `expired` setelah masa berlakunya habis.

## Batas dan larangan

- Laporan per jam: Baru 3, Tersertifikasi 6, Terpercaya 10. Header `RateLimit-Limit` dan `RateLimit-Remaining` menyertai respons pembuatan laporan.
- Konfirmasi: 30 per jam per akun. Satu konfirmasi per akun per kejadian, boleh diubah. Akun yang ikut melapor tidak bisa mengonfirmasi, termasuk bila laporannya kemudian ditandai spam. Kejadian `expired` atau `resolved` tidak bisa dikonfirmasi.
- Batas dihitung dari database, sehingga tidak hilang saat container restart.

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| POST `/api/road-reports` | USER | Membuat laporan dengan `position` pelapor; respons memuat `incident_id` dan `incident_status` |
| GET `/api/road-reports/rules` | Publik | Radius saksi, akurasi terburuk, dan umur fix GPS terlama |
| GET `/api/road-reports` | Publik | Filter `lat`, `lon`, `radius` (m, bawaan 2.000, maks 20.000), `type`, `since`; laporan spam disembunyikan |
| GET `/api/road-reports/mine` | Login | Riwayat milik sendiri |
| GET `/api/road-reports/{id}` | Publik | Detail laporan |
| PATCH `/api/road-reports/{id}/moderation` | ADMIN | `{"status": "spam", "reason": "..."}` |
| GET `/api/incidents` | Publik | Filter area, `type`, dan `status` (bisa diulang; bawaan status aktif). Kejadian `expired`/`resolved` hanya dicari dalam 7 hari terakhir |
| GET `/api/incidents/{id}` | Publik | Detail dengan `reports[]` (`id`, `created_at`, `severity`, `description`, `has_photo`; laporan spam tidak ikut). `can_confirm` dan `my_confirmation` terisi bila ada token. Hanya untuk ADMIN, tiap laporan memuat `reporter` (`id`, `display_name`, `level`, `refuted_ratio`); respons publik dan USER tidak pernah memuat identitas pelapor. Dengan token, `is_mine` menandai laporan milik pemanggil. `has_photo` selalu `false` sampai foto laporan (P2) tersedia |
| POST `/api/incidents/{id}/confirmations` | USER | `{"state": "ongoing" \| "cleared", "position": {...}}`, dari dalam 300 m kejadian |
| PATCH `/api/incidents/{id}/resolution` | ADMIN | Hanya untuk `disputed`: `{"decision": "confirmed" \| "resolved", "reason": "..."}` |

Endpoint verifikasi `PATCH /api/road-reports/{id}/verification` dari versi sebelumnya dihapus dan diganti moderasi serta konfirmasi warga.

## Moderasi

ADMIN hanya moderator: memutus kejadian `disputed`, menandai laporan spam, memblokir akun, dan mengelola API key. ADMIN tidak bisa memberi status `verified`. Akun ADMIN juga tidak bisa melapor atau mengonfirmasi (`403`), supaya penilai tidak ikut membuat bukti. Laporan atau konfirmasi lama dari akun yang kemudian menjadi ADMIN tetap menghalanginya memutus kejadian itu. Setiap aksi wajib beralasan dan dicatat di `moderation_logs` dalam transaksi yang sama. Laporan spam tidak tampil di endpoint publik dan tidak dihitung pada kejadiannya, tetapi tetap dihitung dalam batas per jam dan jumlah laporan pemiliknya.

## Event domain

`ReportSubmitted`, `IncidentStatusChanged`, dan `ReportModerated` dipancarkan lewat event bus in-process yang sinkron, setelah transaksi tersimpan. `IncidentStatusChanged` dipancarkan saat laporan, konfirmasi, keputusan ADMIN, atau moderasi mengubah status. Perubahan menjadi `expired` tidak dipancarkan karena tidak ada scheduler.
