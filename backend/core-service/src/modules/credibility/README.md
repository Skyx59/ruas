# Contributor Credibility

Modul ini menghitung tingkat dan bobot setiap akun dari sertifikasi dan rekam jejaknya, setiap kali dibutuhkan (tanpa scheduler). Road Condition memakai hasilnya untuk bobot konfirmasi dan batas laporan per jam. Semua angka ada di `constants.py`.

## Tingkat dan bobot

| Tingkat (kode API) | Bobot | Syarat |
| --- | --- | --- |
| Baru (`baru`) | 1 | Belum tersertifikasi untuk versi panduan saat ini |
| Tersertifikasi (`tersertifikasi`) | 1,5 | Lulus sertifikasi LumiSeal untuk versi panduan saat ini |
| Terpercaya (`terpercaya`) | 2 | Tersertifikasi, minimal 5 laporan terdukung, dan laporan terbantah di bawah 20% |

Tingkat turun satu level bila laporan terbantah mencapai 20% dari minimal 5 laporan: dari tingkat yang semestinya Terpercaya menjadi Tersertifikasi, dan dari Tersertifikasi menjadi Baru.

## Rekam jejak

- **Laporan**: semua laporan akun yang masuk ke kejadian, termasuk yang dihapus sebagai spam. Laporan sebelum v1.0.0 (tanpa kejadian) tidak dihitung.
- **Terdukung**: laporan yang kejadiannya pernah `confirmed` atau `verified` (dicatat di `incidents.supported_at`).
- **Terbantah**: laporan yang (a) kejadiannya diselesaikan warga lewat aturan `resolved` dalam 30 menit sejak laporan dibuat, tanpa pelapor lain dan tanpa konfirmasi `ongoing` dari akun lain; (b) kejadiannya diputus selesai oleh ADMIN saat `disputed`; atau (c) dihapus sebagai spam.
- **Rasio terbantah** = terbantah ÷ laporan.

## Sertifikasi

- Lulus bila skor LumiSeal minimal 75 dan tidak ada miskonsepsi pada konsep kunci `incident_type` (jenis kejadian) dan `severity` (tingkat keparahan).
- Berlaku per versi panduan. Bila `RUAS_CERTIFICATION_GUIDE_VERSION` berganti, kelulusan versi lama tidak dihitung lagi.
- Setelah gagal, percobaan berikutnya baru diterima 24 jam kemudian.
- Yang disimpan hanya skor, status lulus, ID sesi, dan versi panduan (ditambah akun dan waktu untuk aturan 24 jam). Daftar miskonsepsi hanya dipakai untuk menentukan kelulusan lalu dibuang.
- Event `CertificationCompleted` dipancarkan saat hasil baru tercatat.

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/credibility/me` | Login | Tingkat, bobot, status sertifikasi, rekam jejak, sisa kuota laporan per jam, dan `progress` menuju Terpercaya (`certified`, `supported_reports`, `supported_required`, `refuted_ratio`, `refuted_max`, `next_level`). Ambang diambil dari `constants.py` |
| GET `/api/credibility/guide` | Publik | Versi dan URL PDF panduan dari env; `503 CONTRACT_UNAVAILABLE` bila belum dikonfigurasi |
| POST `/api/credibility/certifications` | API key `integrasi` (`certifications:write`) | Hasil satu sesi LumiSeal. Idempoten per `session_id`: `201` saat tercatat, `200` bila sesi yang sama dikirim ulang, `409` bila hasilnya berbeda, versi panduan bukan yang berlaku, atau jeda 24 jam belum lewat. `user_id` milik ADMIN ditolak `403` (ADMIN tidak melapor) |

Body sertifikasi:

```json
{
  "session_id": "id-sesi-lumiseal",
  "user_id": "uuid-akun-ruas",
  "guide_version": "versi-panduan",
  "score": 82.5,
  "misconceptions": ["route_planning"]
}
```

## Konfigurasi

| Variabel | Keterangan |
| --- | --- |
| `RUAS_CERTIFICATION_GUIDE_VERSION` | Versi panduan yang berlaku. Kosong = sertifikasi belum tersedia |
| `RUAS_CERTIFICATION_GUIDE_URL` | URL PDF panduan (http/https) |
