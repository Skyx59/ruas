# RUAS mobile

Aplikasi React Native Expo SDK 58 (JavaScript) untuk RUAS v1.0.0. Tampilan mengikuti halaman Figma [RUAS · Final](https://www.figma.com/design/OuhT7b8hjin2ERRz6mVqwy?node-id=74-177).

Mobile hanya menampilkan data dari server. ETA, jarak, risiko, status kejadian, tingkat pelapor, dan paket selalu dihitung oleh RUAS. Jarak rata-rata dan pace untuk penilaian jadwal lari diambil dari ringkasan TrainTracker, dan satu-satunya olahan di ponsel adalah kompresi foto laporan sampai di bawah 500 KB. Tidak ada mode demo dan tidak ada data pengganti saat layanan gagal.

## Menjalankan

Gunakan Node.js sesuai `engines` di `package.json`, npm, dan Expo Go untuk SDK 58.

```bash
cd mobile
npm ci
cp .env.example .env   # lewati bila .env sudah ada
npx expo start --clear
```

| Variabel | Keterangan |
| --- | --- |
| `EXPO_PUBLIC_RUAS_API_BASE_URL` | Core RUAS, dengan prefix `/api` (contoh `https://antislop.stei.fun/api`) |
| `EXPO_PUBLIC_INTEGRATION_API_BASE_URL` | Layanan integrasi sertifikasi (contoh `https://antislop-int.stei.fun/api`) |
| `EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL` | TrainTracker (`https://oktoirghi.stei.fun/api`) |
| `GOOGLE_MAPS_ANDROID_API_KEY` | Key Maps SDK for Android. Dibaca `app.config.js` saat build Android, tidak ikut bundle JavaScript. Isi di `.env` lokal atau secret EAS, jangan commit |

Nilai `EXPO_PUBLIC_*` ikut terbaca di bundle aplikasi, jadi jangan isi dengan secret. Untuk ponsel fisik, base URL harus bisa dijangkau dari ponsel (`localhost` di ponsel menunjuk ponsel itu sendiri).

### Build APK (EAS)

Build EAS berjalan di server Expo dan tidak membawa `mobile/.env` (file itu di-ignore Git). Karena itu profil `release-apk` di `eas.json` menulis ketiga base URL produksi di `env`; nilainya bukan secret. APK rilis Android menolak `http://` biasa, jadi semua base URL harus HTTPS.

Key Maps tidak boleh masuk repo. Simpan sekali sebagai variabel EAS di environment `preview` (environment yang dipakai profil `release-apk`), dengan visibilitas secret:

```bash
npx eas-cli env:set --environment preview --name GOOGLE_MAPS_ANDROID_API_KEY --visibility secret   # nilai diminta saat dijalankan
npx eas-cli build -p android --profile release-apk
```

Tanpa key itu build tetap jadi, tetapi peta Google di Android tidak tampil.

## Navigasi

Saat dibuka, aplikasi menampilkan animasi pembuka sekitar 1,7 detik (logo memantul, huruf R tergambar sebagai rute dari titik awal lewat titik singgah ke tujuan, lalu nama RUAS muncul; dilewati bila pengaturan kurangi animasi aktif). Setelah itu layar pertama selalu **Login**, dengan pilihan Daftar atau "Lanjut tanpa akun" untuk fitur publik. Sesi tidak disimpan di perangkat, jadi setiap kali aplikasi dibuka pengguna masuk lagi. Rute aktif tetap dipulihkan bila akun yang sama masuk lagi dalam 12 jam. Logout dan sesi kedaluwarsa kembali ke Login.

Logo (`src/components/Logo.js`) adalah huruf R yang ditarik sebagai satu rute di dalam kotak bergradasi biru brand mark Figma "RUAS · Final": titik awal di kiri bawah, cincin titik singgah di cekungan R, dan titik tujuan di kanan bawah. Di bawah 20 px cincin digambar sebagai titik penuh. `assets/icon.png`, `assets/android-icon-*.png`, `assets/splash-icon.png`, dan `assets/favicon.png` dibuat dari geometri yang sama. Ikon aplikasi dan splash native baru terlihat di build native (APK atau development build).

Animasi antarmuka (`src/components/motion.js`) hanya menandai perubahan keadaan, berdurasi 150–300 ms, dan dimatikan bila "kurangi gerakan" aktif:

| Bagian | Gerak |
|---|---|
| Memuat (`LoadingState`) | Blok abu berdenyut; teks dan ikon muat tetap diam agar terbaca |
| Gagal, kosong (`ErrorState`, `EmptyState`) | Muncul memudar |
| Layanan mitra tidak tersedia (`PartnerBanner`) | Bergeser masuk dari atas |
| Pesan galat form (`Feedback`) | Getar singkat saat pesan baru muncul |
| Pesan berhasil (`Feedback success`), mis. laporan terkirim | Tanda centang membesar |
| Masuk, keluar, sesi kedaluwarsa | Tab utama atau Login memudar masuk |

Tab: Home, Peta, Lapor, Rute Saya, Profil.

**Akun admin hanya memoderasi.** Untuk ADMIN, tab Lapor dan Rute Saya menampilkan keterangan (bukan form), tombol konfirmasi di Detail Kejadian tidak tampil, dan Profil tidak memuat kredibilitas, statistik, riwayat laporan, maupun Plus. Paket Plus tetap bisa dilihat tanpa tombol bayar. Server juga menolak fitur itu untuk ADMIN (`403`).

**Saksi di lokasi.** Laporan dan konfirmasi hanya dikirim dari dekat kejadian. Saat menekan Kirim atau Masih terjadi/Sudah selesai, aplikasi mengambil posisi GPS akurasi tinggi (`getWitnessPosition`), menolak fix yang lebih tua dari 2 menit, lebih buruk dari 100 m, atau berasal dari aplikasi pemalsu lokasi (`mocked` di Android), lalu memeriksa jarak terhadap radius dari `GET /road-reports/rules` (300 m ditambah akurasi). Posisi dikirim ke server untuk diperiksa ulang dan tidak disimpan. Di pemilih lokasi laporan, lingkaran menandai radius dari posisi pengguna. Bila lokasi terakhir jelas di luar radius, kotak konfirmasi menampilkan jaraknya dan tombol Perbarui lokasi.

**Warna** (`ui.js`, `incidents.js`, `ruasAdapter.js`). Jenis kejadian memakai satu warna di ikon, legenda, dan penanda peta: Banjir biru air, Macet merah, Hambatan oranye. Status (tanpa ikon): Belum terkonfirmasi abu-biru, Terkonfirmasi biru muda, Terverifikasi biru pekat, Diperdebatkan kuning, Selesai abu, Kedaluwarsa abu kecokelatan. Di kartu gradien Detail Kejadian warnanya sama; Terverifikasi diberi garis putih tipis. Hijau tidak dipakai untuk status kejadian karena di RUAS hijau berarti aman (Risiko rendah, berhasil). Chip keparahan bertingkat (Ringan kuning, Sedang oranye, Berat merah). Tingkat pelapor: Baru abu, Tersertifikasi biru, Terpercaya hijau. Teks badge, Notice, dan banner mitra dijaga kontrasnya minimal 4,5:1 (`warningText`, `dangerText` di `theme`).

**Keyboard** ditangani `react-native-keyboard-controller` di `Screen`: isi digulir mengikuti animasi keyboard sehingga field yang aktif (mis. Deskripsi laporan) tetap terlihat di atas keyboard dan footer, dan footer naik bersama keyboard. Saat keyboard terbuka, baris kuota laporan disembunyikan. Pustaka ini modul native (memerlukan `react-native-reanimated`), jadi perilakunya dicek di APK atau development build.

| Layar | Isi | Endpoint |
| --- | --- | --- |
| Home | Cuaca saat ini dan 4 jam berikutnya, rute aktif, kejadian dalam 3 km; tombol notifikasi membuka Peringatan | `GET /environment/weather`, `GET /incidents` |
| Peringatan | Risiko rute tersimpan (Plus), diurutkan dari yang paling berisiko | `GET /saved-routes`, `GET /alerts` |
| Peta | Kejadian aktif dengan penanda per jenis, jumlah per jenis, filter jenis, pencarian jalan atau kawasan, tombol lokasi saya di kanan bawah; dimuat ulang setiap tab dibuka | `GET /incidents`, `GET /places/autocomplete` |
| Pilih lokasi (modal) | Cari tempat dengan saran saat mengetik, ketuk peta atau landmark (POI), atau tombol lokasi saya. Mengetuk peta tidak menggeser kamera. Tujuan dari "Mau ke mana?" dimulai kosong | `GET /places/autocomplete`, `GET /places/search` (perlu masuk) |
| Lapor | Lokasi (dalam radius saksi), jenis, keparahan, deskripsi, satu foto opsional yang dikompres di ponsel sampai di bawah 500 KB, banner sertifikasi, sisa kuota per jam | `POST /road-reports` (dengan `position`), `POST /road-reports/{id}/photo`, `GET /road-reports/rules`, `GET /credibility/me` |
| Rekomendasi Rute | Kendaraan atau jalan kaki, preferensi, jam berangkat (pilih jam persis atau tambah 15/30/60 menit berulang), rute alternatif dengan penanda tercepat, paling aman, dan memutar menghindari kejadian; ikon simpan berfungsi sebagai bookmark (ketuk lagi untuk menghapus); jam berangkat kembali ke Sekarang setiap asal atau tujuan berganti; ETA dan risiko terpisah, saran jam berangkat (Plus), simpan rute | `POST /routes/evaluate`, `POST /saved-routes` |
| Detail Kejadian | Jumlah laporan, status, masa berlaku, bobot kedua sisi, laporan warga tanpa identitas pelapor (laporan milik sendiri tampil sebagai "Anda"), konfirmasi "Masih terjadi" atau "Sudah selesai" dari dalam radius saksi (nonaktif untuk pelapor kejadian itu) | `GET /incidents/{id}`, `POST /incidents/{id}/confirmations` (dengan `position`) |
| Rute Saya | Rute tersimpan, peringatan (Plus), Lari Aman (jadwal luar ruangan dari TrainTracker) | `GET/DELETE /saved-routes`, `GET /alerts`, TrainTracker `GET /partners/outdoor-profile` |
| Profil | Nama akun (bisa diubah), tingkat pelapor, progres menuju Terpercaya, paket, halaman Riwayat Laporan dan Tentang RUAS, Ganti Password (tetap masuk di perangkat ini), menu Moderasi untuk ADMIN | `GET /auth/me/profile`, `PATCH /auth/me`, `GET /credibility/me`, `GET /road-reports/mine`, `POST /auth/me/password` |
| Ganti Password | Password saat ini dan password baru; setelah berhasil semua sesi diakhiri dan pengguna masuk lagi | `POST /auth/me/password` |
| Login, Registrasi | Email dan password; registrasi juga nama lengkap (1–50 karakter, hanya terlihat oleh pemilik dan admin) dan password 12–128 karakter | `POST /auth/token`, `POST /auth/register` |
| Sertifikasi Pelapor | Tingkat saat ini, progres menuju Terpercaya (ambang dari server), panduan, percobaan terakhir, lalu obrolan "Ajari Lumi": pelapor menjelaskan panduan kepada murid AI LumiSeal (minimal 2, maksimal 12 penjelasan), dinilai LumiSeal, lulus bila skor minimal 75, beserta masukannya | `GET /credibility/me`, `GET /credibility/guide`, layanan integrasi (`/certifications/sessions`, `/messages`, `/finish`) |
| Tautkan TrainTracker | Masuk ke akun TrainTracker langsung dari ponsel | TrainTracker `/auth/*` |
| Detail Jadwal Lari | Titik mulai, jam, jarak rata-rata, pace, risiko per jam, rute melingkar (Plus), keterangan bahwa jadwal diubah di aplikasi TrainTracker | `POST /running/assess` |
| Paket Plus, Pembayaran QRIS | Paket, checkout QRIS tiruan, hitung mundur, cek status | `GET /plans`, `POST /subscriptions/checkout`, `GET /subscriptions/me` |
| Antrean Moderasi, Tinjau Kejadian | Tab "Diperdebatkan" dan "Akun berisiko" (rasio laporan terbantah tinggi, bisa diblokir dengan alasan), laporan beserta pelapornya dan fotonya (nama akun, tingkat, rasio terbantah), hapus laporan spam, blokir akun pelapor, dan keputusan ADMIN; semua aksi wajib beralasan | `GET /admin/moderation-queue`, `GET /incidents/{id}`, `PATCH /incidents/{id}/resolution`, `PATCH /road-reports/{id}/moderation`, `PATCH /admin/users/{id}/status` |
| Kelola API Key | Daftar, buat (key tampil sekali), cabut dengan alasan | `GET/POST/DELETE /admin/api-keys` |

Setiap layar data punya keadaan memuat, gagal dengan tombol Coba lagi dan kode error, kosong, serta banner kuning bila layanan mitra (LumiSeal lewat layanan integrasi, TrainTracker, penyedia pembayaran) tidak tersedia.

## Layanan

| File | Isi |
| --- | --- |
| `src/services/ApiService.js` | Satu pintu ke semua API: `ruas` (microservice sendiri), `integration` (sertifikasi lewat LumiSeal), `trainTracker` (kelompok lain). `src/services/index.js` meneruskan modul ini |
| `src/services/createApiClient.js` | Client HTTP per layanan: path relatif terhadap base URL, timeout 15 detik, error berbahasa Indonesia dengan kode, `issues`, dan `Retry-After` |
| `src/services/authSession.js` | Sesi token: refresh token di expo-secure-store, token akses di memori, refresh satu proses dalam satu waktu, ulang request sekali setelah 401 |
| `src/services/ruasAdapter.js` | API RUAS v1.0.0 dan pemetaan respons ke istilah Indonesia |
| `src/services/integrationClient.js` | Layanan integrasi sertifikasi: mulai sesi, kirim penjelasan, selesaikan. Skor tidak pernah dikirim dari aplikasi |
| `src/services/trainTrackerClient.js` | TrainTracker: tautkan, putuskan, jadwal dengan cache terakhir |
| `src/services/trainTrackerAdapter.js` | Pemetaan respons TrainTracker (OpenAPI 1.2.0) ke model RUAS |
| `src/utils/photo.js` | Kompresi foto laporan di ponsel (expo-image-manipulator) sampai di bawah 500 KB |

### Sesi RUAS

- Refresh token dan token akses RUAS hanya di memori selama aplikasi berjalan; tidak ada sesi RUAS yang disimpan di perangkat. Refresh token dari versi lama (SecureStore) dicabut di server dan dihapus saat aplikasi dibuka.
- Respons 401 memicu satu refresh. Request lain yang ikut gagal menunggu refresh yang sama, lalu diulang sekali. Refresh paralel dihindari karena pemakaian ulang refresh token lama mencabut semua sesi akun.
- Refresh yang ditolak menghapus sesi dan menampilkan "Sesi RUAS berakhir" di layar Login. Gangguan jaringan tidak menghapus sesi.
- Logout memanggil `POST /auth/logout` lalu menghapus token dari perangkat, walau server tidak terjangkau.

### TrainTracker

Dipanggil langsung dari ponsel dengan token milik pengguna. Password hanya dikirim ke TrainTracker. Token dan jadwalnya hanya ada di memori selama aplikasi berjalan, diputus saat pengguna keluar dari RUAS atau sesi RUAS berakhir, dan tidak pernah dikirim ke RUAS. Token lama dari versi sebelumnya dicabut dan dihapus saat aplikasi dibuka. Yang dikirim ke RUAS hanya titik mulai, jam, jarak rata-rata, dan pace.

Kontrak dari OpenAPI TrainTracker 1.2.0 (dicek 9 Desember 2026): `POST /auth/login` dengan `{email, password}` mengembalikan `accessToken`, `refreshToken`, dan `expiresIn` (900 detik); `POST /auth/refresh` dan `POST /auth/logout` dengan `{refreshToken}`; login dibatasi 10 kali per 15 menit. Lari Aman memakai `GET /partners/outdoor-profile`, Open Host Service yang dibuat TrainTracker untuk RUAS: jadwal latihan luar ruangan, sesi berikutnya, dan ringkasan lari 30 hari (jarak rata-rata dan pace). Rincian di [docs/integration/traintracker.md](../docs/integration/traintracker.md).

Hanya sesi lari yang dinilai risikonya; olahraga luar ruangan lain diberi keterangan. Bila ringkasan lari kosong, pengguna mengisi jarak dan pace sendiri di Detail Jadwal Lari. Bila TrainTracker tidak bisa dihubungi, Rute Saya menampilkan jadwal dari cache terakhir beserta waktunya.

### Sertifikasi lewat LumiSeal

Pelapor mengajari Lumi, murid AI LumiSeal, tentang Panduan Pelaporan RUAS. Layanan integrasi membuka sesi mitra LumiSeal dengan API key RUAS, meneruskan tiap penjelasan ke sesi itu, lalu meminta LumiSeal menilai sesi dan meneruskan skornya ke core. Aplikasi tidak pernah mengirim skor. Rincian di [docs/integration/lumiseal.md](../docs/integration/lumiseal.md).

## Akun demo

Untuk penilai, gunakan akun data uji yang dibuat operator di server produksi (bukan data pribadi):

| Peran | Email | Password |
| --- | --- | --- |
| Pelapor (USER) | _diisi setelah deploy_ | _diisi setelah deploy_ |
| Moderator (ADMIN) | _diisi setelah deploy_ | _diisi setelah deploy_ |

Akun USER juga bisa dibuat sendiri dari layar Registrasi. Akun ADMIN hanya dibuat lewat CLI di server.

## Batasan v1.0.0

- Reset password lewat email tidak ada. Pengguna yang lupa password menghubungi admin, yang meresetnya lewat CLI server setelah memverifikasi identitas. Layar Ganti Password menjelaskan hal ini.
- RUAS tidak mengubah jadwal TrainTracker. Saran jam ditampilkan sebagai teks, dan pengguna mengubah jadwal di aplikasi TrainTracker.
- Peta interaktif tersedia di Android dan iOS. Pratinjau web menampilkan daftar kejadian.
- Rute aktif hanya disimpan di memori selama aplikasi terbuka.

## Tes

```bash
npm test
```

Jest mencakup client HTTP, refresh satu proses, adapter RUAS (termasuk antrean moderasi), klien sertifikasi, kompresi foto, validasi dan format, jarak aturan saksi, serta pemetaan dan cache TrainTracker. Tes tidak menggantikan uji langsung di perangkat untuk GPS, peta, keyboard, dan kamera.
