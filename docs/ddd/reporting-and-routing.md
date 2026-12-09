# Aturan domain: pelaporan, kredibilitas, rute, dan paket

Aturan domain RUAS v1.0.0. Semua angka adalah **nilai awal** dan disimpan di satu file konstanta per modul:

- `backend/core-service/src/modules/road_conditions/constants.py`
- `backend/core-service/src/modules/credibility/constants.py`
- `backend/core-service/src/modules/route_recommendation/constants.py`
- `backend/core-service/src/modules/environment/constants.py`
- `backend/core-service/src/modules/billing/constants.py`
- `backend/core-service/src/modules/identity/constants.py`

Angka yang tidak ditentukan rancangan ditandai "nilai awal usulan" di file konstanta. Mengubah angka cukup di file itu; tes memeriksa nilai yang berlaku.

## Laporan dan kejadian

- **Laporan** adalah klaim satu akun: lokasi, jenis (`flood`, `traffic`, `obstacle`), keparahan (`low`, `medium`, `high`), deskripsi, dan foto opsional.
- **Kejadian** adalah gabungan laporan sejenis dalam **radius 150 m** yang masih aktif. Pusat kejadian tetap di titik laporan pertama, dan keparahan kejadian adalah keparahan tertinggi dari laporannya. Penilaian rute selalu memakai kejadian, bukan laporan.
- **Masa berlaku:** traffic 2 jam, flood 6 jam, obstacle 24 jam. Dihitung ulang dari laporan atau konfirmasi "masih terjadi" terakhir, dan dievaluasi saat data dibaca (tanpa scheduler).
- **Bobot masih terjadi** adalah bobot para pelapor ditambah konfirmasi `ongoing`. **Bobot selesai** adalah bobot konfirmasi `cleared`.

### Status

Status dicek berurutan, dan yang pertama terpenuhi yang berlaku:

1. `resolved` bila ADMIN memutus selesai.
2. `expired` bila masa berlaku habis.
3. `confirmed` bila ADMIN memutus masih terjadi.
4. `disputed` bila bobot kedua sisi masing-masing minimal 3.
5. `resolved` bila bobot selesai minimal sama dengan bobot masih terjadi dan berasal dari minimal 2 akun.
6. `verified` bila salah satu terpenuhi:
   - bobot masih terjadi minimal 5 dari minimal 3 akun, dengan minimal 1 akun Terpercaya;
   - khusus flood, ada laporan banjir PetaBencana dalam 300 m dan 1 jam.
7. `confirmed` bila bobot masih terjadi minimal 3 dari minimal 2 akun.
8. `unconfirmed`.

### Konfirmasi, batas, dan moderasi

- Satu akun hanya punya satu konfirmasi per kejadian dan boleh mengubahnya. Akun yang ikut melapor di kejadian itu (termasuk laporan yang kemudian dihapus sebagai spam) tidak bisa mengonfirmasi.
- **Batas laporan per jam:** Baru 3, Tersertifikasi 6, Terpercaya 10. **Batas konfirmasi** 30 per jam.
- **ADMIN hanya moderator:** memutus kejadian `disputed`, menghapus laporan spam, memblokir akun, dan mengelola API key.
  - Setiap aksi wajib disertai alasan dan dicatat di `moderation_logs`.
  - ADMIN tidak bisa memberi status `verified`.
  - ADMIN yang ikut melapor atau mengonfirmasi kejadian itu tidak bisa memutusnya.
- **Identitas pelapor** tidak pernah muncul di respons publik. Hanya ADMIN yang melihat nama akun, tingkat, dan rasio terbantah pelapor di detail kejadian.

### Foto (P2)

1 JPG per laporan, maksimal 500 KB (dikompres di ponsel), disimpan di volume Docker `core-photos` (bukan di database), dengan batas total 2 GB: unggahan ditolak bila penuh. Hanya pelapor yang mengunggah; siapa pun boleh melihat foto laporan yang kejadiannya masih aktif. Foto dihapus saat laporannya dihapus sebagai spam, saat ADMIN memutus kejadian selesai, atau saat kejadian `resolved` atau `expired`. Tanpa scheduler, penghapusan karena kejadian berakhir terjadi saat foto diminta atau saat ada unggahan baru. Foto tidak memengaruhi status.

## Kredibilitas

- **Tingkat dan bobot:** Baru 1, Tersertifikasi 1,5, Terpercaya 2.
- **Tersertifikasi:**
  - lulus bila skor LumiSeal minimal 75 dan tanpa miskonsepsi pada konsep kunci (jenis kejadian dan tingkat keparahan);
  - berlaku per versi panduan;
  - bila gagal, boleh mencoba lagi setelah 24 jam;
  - yang disimpan hanya skor, status lulus, ID sesi, dan versi panduan.
- **Terpercaya:** sudah tersertifikasi, minimal 5 laporan terdukung, dan laporan terbantah di bawah 20%. Tingkat turun satu level bila terbantah mencapai 20% dengan minimal 5 laporan.
- **Terdukung** berarti kejadiannya pernah `confirmed` atau `verified`.
- **Terbantah** berarti salah satu dari:
  - kejadiannya `resolved` dalam 30 menit tanpa pendukung lain;
  - kejadiannya diputus selesai oleh ADMIN saat `disputed`;
  - laporannya dihapus sebagai spam.
- `GET /credibility/me` mengirim progres beserta ambangnya (`supported_required`, `refuted_max`), sehingga aplikasi tidak menyimpan angka sendiri.

## Rute dan risiko

- **ETA dan jarak** selalu dari openrouteservice (profil `driving-car` dan `foot-walking`, dengan rute alternatif), tanpa tambahan menit tetap.
- **Jalan tertutup:** obstacle dengan keparahan `high` dianggap jalan tertutup. Areanya (radius 30 m, nilai awal usulan) dihindari dengan `avoid_polygons`, lalu rute diminta ulang.
- **Risiko kejadian** = poin keparahan (low 1, medium 2, high 4) × faktor keyakinan (unconfirmed 0,3; disputed 0,5; confirmed 0,8; verified 1,0).
- **Risiko rute** = jumlah risiko kejadian aktif dalam 30 m dari jalur, ditambah risiko cuaca. Banjir PetaBencana yang tidak cocok dengan kejadian mana pun dihitung sebagai kejadian dengan faktor 0,8 (keparahan dianggap sedang, nilai awal usulan).
- **Jam melintas** tiap titik = jam berangkat + durasi kumulatif segmen ORS. Cuaca dinilai pada jam itu, dan kejadian yang kedaluwarsa sebelum pengguna tiba tidak dihitung.
- **Risiko cuaca** (nilai awal usulan, kategori intensitas hujan per jam BMKG): hujan ≥ 10 mm/jam bernilai 4, ≥ 5 bernilai 2, ≥ 1 bernilai 1; badai petir bernilai 4.
- **Tingkat risiko** (nilai awal usulan): Tinggi ≥ 4, Sedang ≥ 2, selain itu Rendah.
- **Preferensi:**
  - `fastest`: urut ETA;
  - `safest`: urut risiko, lalu ETA;
  - `balanced`: gabungan ETA dan risiko yang dinormalkan, dengan bobot 0,5 dan 0,5.
- **Keluaran per rute:** ETA, jarak, jam tiba, skor dan tingkat risiko, kejadian yang dilewati beserta statusnya, alasan, dan waktu pembaruan data (kejadian, cuaca, banjir).
- **Saran jam berangkat** (Plus, nilai awal usulan): tiap 30 menit sampai 3 jam setelah jam berangkat, dengan maksimal 3 saran yang risikonya lebih rendah.
- **Lari Aman:** risiko area dalam radius setengah jarak rata-rata pada jam lari, jam lain di hari yang sama yang risikonya lebih rendah, dan rute melingkar `foot-walking` untuk Plus.

## Data lingkungan

- Open-Meteo per jam, di-cache 1 jam per petak sekitar 5,5 km. PetaBencana diambil paling sering tiap 10 menit, dengan laporan 24 jam terakhir.
- Bila sumber gagal, cache terakhir dipakai beserta waktunya (`stale`, `fetched_at`). Tanpa cache, endpoint menjawab `503`.
- `GET /environment/floods` (P2) menampilkan laporan banjir PetaBencana 6 jam terakhir di sekitar titik (nilai awal usulan, sama dengan masa berlaku kejadian flood).

## Paket dan akses

- **Gratis:** 1 rute tersimpan dan penilaian risiko jadwal lari.
- **Plus** (Rp15.000 per 30 hari, QRIS tiruan): 10 rute tersimpan, peringatan, saran jam berangkat, dan rute lari melingkar.
  - Plus aktif setelah webhook pembayaran sukses.
  - Membayar lagi memperbarui masa aktif, tidak ditumpuk.
  - Pembayaran yang diterima setelah QR kedaluwarsa (15 menit, nilai awal usulan) tidak mengaktifkan Plus.
- **Risk API** lewat header `X-API-Key`: Mitra 1.000 dan Bisnis 50.000 request per hari, direset tengah malam WIB. Key integrasi (sertifikasi) 10.000 per hari, nilai awal usulan.
- **Otorisasi lima lapis:** peran (USER, ADMIN), kepemilikan, tingkat pelapor, paket, dan cakupan API key.
- **Event domain** (`ReportSubmitted`, `IncidentStatusChanged`, `ReportModerated`, `CertificationCompleted`, `SubscriptionActivated`) memakai event bus in-process yang sinkron.

## Batas desain

- Backend harus ringan untuk STB RAM 2 GB: tanpa scheduler, tanpa mesin routing lokal, dan cache di SQLite.
- Mobile tidak menghitung ETA atau risiko dan tidak memakai data palsu sebagai fallback.
- Risiko adalah perkiraan dari laporan warga dan cuaca, bukan jaminan keselamatan. Laporan tetap klaim: GPS dan isi laporan bisa dipalsukan, dan bobot serta konfirmasi warga hanya mengurangi dampaknya.
