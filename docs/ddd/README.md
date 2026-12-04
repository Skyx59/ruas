# Domain-Driven Design RUAS v1.0.0

Domain utama RUAS adalah **memilih perjalanan yang lebih aman berdasarkan kondisi jalan terkini**. Warga melaporkan kondisi jalan; laporan sejenis digabung menjadi kejadian yang statusnya ditentukan bobot pelapor dan konfirmasi warga. Rute dari openrouteservice kemudian dinilai risikonya terhadap kejadian aktif dan cuaca pada jam pengguna melintas.

Semua bounded context adalah modul di satu core service (monolit modular, FastAPI dan SQLite) yang ringan untuk STB 2 GB. Aturan dan angka domain ada di [reporting-and-routing.md](reporting-and-routing.md), dan nilai awalnya disimpan di satu file `constants.py` per modul.

## Subdomain

| Jenis | Subdomain | Bounded context |
| --- | --- | --- |
| Core | Pelaporan dan Verifikasi Kondisi Jalan | Road Condition |
| Core | Kredibilitas Kontributor | Contributor Credibility |
| Core | Penilaian Risiko dan Rekomendasi Rute | Route Recommendation |
| Supporting | Integrasi Data Lingkungan | Environmental Data |
| Supporting | Rute Tersimpan dan Peringatan | Route Recommendation |
| Supporting | Layanan Data Mitra (Risk API) | Route Recommendation, dengan API key dari Identity and Access |
| Generic | Identitas dan Akses | Identity and Access |
| Generic | Pemetaan dan Geocoding | Dipakai Route Recommendation lewat adapter openrouteservice |
| Generic | Pembayaran dan Langganan | Subscription and Billing |

Ketiga subdomain core adalah pembeda RUAS dan dibangun sendiri. Subdomain generic memakai solusi siap pakai di balik adapter: JWT dan Argon2, openrouteservice, serta QRIS (saat ini penyedia tiruan).

## Bounded context

### Identity and Access (`modules/identity`, `modules/moderation`)

- **Isi:** akun (email, `display_name` privat, peran USER/ADMIN, status aktif), login, refresh token bergilir, ganti password, API key (jenis `mitra`, `bisnis`, `integrasi`, dengan cakupan dan kuota harian), serta log moderasi.
- **Aturan:**
  - Pemakaian ulang refresh token mencabut semua sesi.
  - Pemblokiran dan ganti password mencabut semua refresh token.
  - Setiap aksi ADMIN wajib beralasan dan dicatat di `moderation_logs`.
  - Reset password hanya lewat CLI oleh ADMIN.
- **Otorisasi lima lapis:** peran, kepemilikan, tingkat pelapor, paket, dan cakupan API key.

### Road Condition (`modules/road_conditions`)

- **Isi:**
  - Aggregate **Kejadian** (Incident): laporan sejenis dalam radius 150 m yang masih aktif.
  - **Laporan** (Road Report): klaim satu akun.
  - **Konfirmasi**: satu per akun per kejadian.
- **Aturan:**
  - Masa berlaku per jenis.
  - Status dievaluasi berurutan saat dibaca (`unconfirmed` → `verified` dan seterusnya).
  - Pelapor tidak bisa mengonfirmasi kejadiannya sendiri.
  - Batas laporan per jam mengikuti tingkat pelapor.
  - ADMIN memutus kejadian `disputed` dan menghapus spam, tetapi tidak bisa memberi `verified`.
- **Event:** `ReportSubmitted`, `IncidentStatusChanged`, `ReportModerated`.

### Contributor Credibility (`modules/credibility`)

- **Isi:** tingkat pelapor (Baru, Tersertifikasi, Terpercaya) dan bobotnya, sertifikasi per versi panduan, rekam jejak (laporan terdukung dan terbantah), serta progres menuju tingkat berikutnya.
- **Aturan:** lulus sertifikasi bila skor minimal 75 tanpa miskonsepsi kunci. Terpercaya butuh minimal 5 laporan terdukung dan rasio terbantah di bawah 20%; tingkat turun satu level bila rasio terbantah mencapai 20%.
- **Event:** `CertificationCompleted`.

### Route Recommendation (`modules/route_recommendation`)

- **Isi:** evaluasi rute (ETA dan jarak dari ORS, risiko dari kejadian aktif dan cuaca per jam melintas), preferensi fastest/safest/balanced, penghindaran jalan tertutup, saran jam berangkat (Plus), rute tersimpan dan peringatan, penilaian jadwal lari, serta Risk API untuk mitra.
- **Aturan:** ETA tanpa tambahan menit tetap. Kejadian yang kedaluwarsa sebelum pengguna tiba tidak dihitung.

### Environmental Data (`modules/environment`)

- **Isi:** prakiraan cuaca per jam (Open-Meteo) dan laporan banjir (PetaBencana), dengan cache SQLite yang mencatat `fetched_at`.
- **Aturan:** bila sumber gagal, cache terakhir dipakai beserta waktunya. Banjir PetaBencana dalam 300 m dan 1 jam menguatkan kejadian banjir menjadi `verified`.

### Subscription and Billing (`modules/billing`)

- **Isi:** paket Gratis dan Plus (Rp15.000, 30 hari), checkout QRIS di balik adapter penyedia, dan webhook bertanda tangan HMAC.
- **Aturan:**
  - Pembayaran setelah QR kedaluwarsa tidak mengaktifkan Plus.
  - Membayar lagi memperbarui masa aktif, tidak menumpuk.
  - Transaksi yang sudah final tidak berubah.
- **Event:** `SubscriptionActivated`.

## Context map

```mermaid
flowchart LR
  subgraph RUAS core
    IAM[Identity and Access]
    RC[Road Condition]
    CC[Contributor Credibility]
    RR[Route Recommendation]
    ENV[Environmental Data]
    BILL[Subscription and Billing]
  end
  INT[Layanan integrasi RUAS]
  MOB[Aplikasi mobile RUAS]
  LUMI[(LumiSeal)]
  TT[(TrainTracker)]
  ORS[(openrouteservice)]
  OM[(Open-Meteo)]
  PB[(PetaBencana)]
  QRIS[(Penyedia QRIS)]
  MITRA[Kelompok mitra]

  IAM -- akun, peran, API key --> RC & CC & RR & BILL
  CC -- tingkat dan bobot --> RC
  RC -- rekam jejak laporan --> CC
  RC -- kejadian aktif --> RR
  ENV -- cuaca dan banjir --> RR
  ENV -- bukti banjir --> RC
  BILL -- paket --> RR
  ORS -. ACL .-> RR
  OM -. ACL .-> ENV
  PB -. ACL .-> ENV
  QRIS -. ACL .-> BILL
  LUMI -. ACL .-> INT
  INT -- hasil sertifikasi, API key integrasi --> CC
  TT -. ACL di mobile .-> MOB
  MOB -- REST + Bearer --> IAM
  RR -- Risk API, OHS --> MITRA
```

| Relasi | Pola | Keterangan |
| --- | --- | --- |
| Identity → semua konteks | Upstream, konteks lain conformist | Model akun, peran, dan API key dipakai apa adanya |
| Credibility → Road Condition | Customer-supplier | Road Condition meminta tingkat dan bobot lewat `StandingProvider` untuk menghitung bobot dan batas laporan |
| Road Condition → Credibility | Shared kernel (tabel `road_reports` dan `incidents`) | Rekam jejak dihitung saat diminta dari tabel laporan dan kejadian; tidak ada salinan data |
| Road Condition dan Environmental Data → Route Recommendation | Customer-supplier | Route Recommendation membaca kejadian aktif, cuaca per jam, dan banjir |
| Billing → Route Recommendation | Customer-supplier | Batas rute tersimpan dan fitur Plus dibaca lewat `PlanProvider` |
| openrouteservice, Open-Meteo, PetaBencana, QRIS | Anti-corruption layer | Respons pihak ketiga diterjemahkan adapter; tanpa konfigurasi, `503 CONTRACT_UNAVAILABLE` |
| LumiSeal → RUAS | Anti-corruption layer di layanan integrasi (di luar STB) | Kontrak belum pasti; adapter menjawab `503`. Lihat [lumiseal.md](../integration/lumiseal.md) |
| TrainTracker → RUAS | Conformist dengan ACL di mobile | Token pengguna tidak melewati RUAS. Lihat [traintracker.md](../integration/traintracker.md) |
| RUAS → kelompok mitra | Open Host Service dan Published Language | Risk API `GET /api/road-risks` berformat JSON dengan `X-API-Key` dan kuota harian |

Event domain diterbitkan pada event bus in-process yang sinkron, setelah transaksi selesai. Saat ini belum ada pelanggan di kode produksi; konteks lain membaca data saat dibutuhkan. Event menjadi titik sambung bila nanti ada reaksi lintas konteks, seperti notifikasi.

## Ubiquitous language

| Istilah | Arti |
| --- | --- |
| Laporan | Klaim satu akun tentang kondisi jalan: lokasi, jenis, keparahan, deskripsi, foto opsional (P2) |
| Kejadian | Gabungan laporan sejenis dalam radius 150 m yang masih aktif; satuan penilaian rute |
| Konfirmasi | Jawaban warga "masih terjadi" (`ongoing`) atau "sudah selesai" (`cleared`) atas kejadian |
| Bobot | Nilai suara akun sesuai tingkat: Baru 1, Tersertifikasi 1,5, Terpercaya 2 |
| Masa berlaku | Batas waktu kejadian aktif sejak laporan atau konfirmasi "masih terjadi" terakhir |
| Terdukung / terbantah | Laporan yang kejadiannya pernah `confirmed`/`verified`, atau yang dibantah (selesai cepat tanpa pendukung, diputus selesai oleh ADMIN, atau spam) |
| Tingkat pelapor | Baru, Tersertifikasi (lulus sertifikasi), Terpercaya (rekam jejak baik) |
| Risiko | Poin keparahan × faktor keyakinan status, dijumlah sepanjang rute ditambah risiko cuaca; tingkat Rendah, Sedang, atau Tinggi |
| Jalan tertutup | Hambatan dengan keparahan `high`; areanya dihindari saat meminta rute |
| Moderator | ADMIN: memutus kejadian diperdebatkan, menghapus spam, memblokir akun, dan mengelola API key, selalu dengan alasan |
| Lari Aman | Penilaian risiko area dan jam lari dari jadwal TrainTracker |
