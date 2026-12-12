# Panduan Cepat API RUAS (contoh curl)

Semua contoh di bawah bisa langsung disalin ke terminal. Ganti bagian `<...>` dengan nilai milik Anda.

- **Base URL:** `https://antislop.stei.fun/api`
- **Format data:** JSON, waktu ISO 8601 dengan zona (contoh `2026-12-08T06:30:00+07:00`), koordinat derajat desimal.
- Daftar lengkap field ada di [kontrak API](README.md) dan Swagger UI (`/api/docs`).

| Penanda | Arti | Cara mendapatkan |
| --- | --- | --- |
| tanpa header | Endpoint publik | — |
| `Authorization: Bearer <TOKEN>` | Pengguna aplikasi (berlaku 30 menit) | Contoh nomor 11 (login) |
| `X-API-Key: <API_KEY>` | Kelompok mitra dan layanan integrasi | Diberikan ADMIN RUAS (contoh nomor 34) |

---

## A. Publik (tanpa login)

```sh
# 1. Cek server hidup
curl "https://antislop.stei.fun/api/health"

# 2. Daftar paket langganan (Gratis dan Plus)
curl "https://antislop.stei.fun/api/plans"

# 3. Cuaca per jam di satu titik (Open-Meteo)
curl "https://antislop.stei.fun/api/environment/weather?lat=-6.9147&lon=107.6098"

# 4. Cuaca pada jam tertentu
curl "https://antislop.stei.fun/api/environment/weather?lat=-6.9147&lon=107.6098&at=2026-12-08T17:00:00%2B07:00"

# 5. Daftar laporan warga terbaru (filter opsional: type, since, lat, lon, radius dalam meter)
curl "https://antislop.stei.fun/api/road-reports?limit=10"
curl "https://antislop.stei.fun/api/road-reports?type=flood&lat=-6.9147&lon=107.6098&radius=3000"

# 6. Detail 1 laporan
curl "https://antislop.stei.fun/api/road-reports/<REPORT_ID>"

# 7. Daftar kejadian aktif di sekitar titik (gabungan laporan sejenis dalam 150 m)
curl "https://antislop.stei.fun/api/incidents?lat=-6.9147&lon=107.6098&radius=5000"

# 8. Detail 1 kejadian beserta laporan-laporannya
curl "https://antislop.stei.fun/api/incidents/<INCIDENT_ID>"

# 8b. Laporan banjir PetaBencana 6 jam terakhir di sekitar titik (radius bawaan 2000 m)
curl "https://antislop.stei.fun/api/environment/floods?lat=-6.9147&lon=107.6098&radius=5000"

# 8c. Foto laporan (JPEG), selama kejadiannya masih aktif
curl -o foto.jpg "https://antislop.stei.fun/api/road-reports/<REPORT_ID>/photo"

# 9. Rekomendasi rute dengan penilaian risiko (preference: fastest | balanced | safest; mode: driving | foot)
curl -X POST -H "Content-Type: application/json" \
  -d '{"origin":{"latitude":-6.9147,"longitude":107.6098},"destination":{"latitude":-6.9026,"longitude":107.6188},"mode":"driving","preference":"safest"}' \
  "https://antislop.stei.fun/api/routes/evaluate"
```

Respons nomor 9 berisi `routes[]`. Tiap rute memuat `eta_seconds`, `distance_meters`, `arrival_at`, `risk_score`, `risk_level` (`Rendah`/`Sedang`/`Tinggi`), `hazards`, `reasons`, dan `geometry` (`[longitude, latitude]`).

## B. Akun

```sh
# 10. Daftar akun baru (password 12–128 karakter)
curl -X POST -H "Content-Type: application/json" \
  -d '{"email":"budi@example.com","password":"PasswordRahasia123","display_name":"Budi"}' \
  "https://antislop.stei.fun/api/auth/register"

# 11. Login -> mendapat access_token (30 menit) dan refresh_token (30 hari)
curl -X POST -d "username=budi@example.com&password=PasswordRahasia123" \
  "https://antislop.stei.fun/api/auth/token"

# 12. Lihat akun sendiri
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/auth/me"

# 13. Profil lengkap: statistik laporan, tingkat pelapor, paket
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/auth/me/profile"

# 14. Ganti nama tampilan
curl -X PATCH -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"display_name":"Budi S."}' \
  "https://antislop.stei.fun/api/auth/me"

# 15. Ganti password
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"current_password":"PasswordRahasia123","new_password":"PasswordBaru45678"}' \
  "https://antislop.stei.fun/api/auth/me/password"

# 16. Perpanjang sesi (refresh token lama tidak bisa dipakai lagi)
curl -X POST -H "Content-Type: application/json" \
  -d '{"refresh_token":"<REFRESH_TOKEN>"}' \
  "https://antislop.stei.fun/api/auth/refresh"

# 17. Logout
curl -X POST -H "Content-Type: application/json" \
  -d '{"refresh_token":"<REFRESH_TOKEN>"}' \
  "https://antislop.stei.fun/api/auth/logout"
```

> **Tips:** simpan token ke variabel agar tidak perlu menyalin manual.
>
> ```sh
> TOKEN=$(curl -s -X POST -d "username=budi@example.com&password=PasswordRahasia123" \
>   "https://antislop.stei.fun/api/auth/token" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
> curl -H "Authorization: Bearer $TOKEN" "https://antislop.stei.fun/api/auth/me"
> ```

## C. Lapor dan konfirmasi kondisi jalan

```sh
# 18. Kirim laporan (incident_type: flood | traffic | obstacle; severity: low | medium | high)
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"latitude":-6.9147,"longitude":107.6098,"incident_type":"flood","severity":"medium","description":"Genangan setinggi mata kaki","location_label":"Jl. Asia Afrika","position":{"latitude":-6.9149,"longitude":107.6099,"accuracy_meters":12}}' \
  "https://antislop.stei.fun/api/road-reports"

# 18b. Lampirkan foto ke laporan sendiri (1 JPEG, maks. 500 KB)
curl -X POST -H "Authorization: Bearer <TOKEN>" -F "photo=@foto.jpg;type=image/jpeg" \
  "https://antislop.stei.fun/api/road-reports/<REPORT_ID>/photo"

# 19. Riwayat laporan milik sendiri
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/road-reports/mine"

# 20. Konfirmasi kejadian dari warga lain (state: ongoing = masih terjadi | cleared = sudah selesai)
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"state":"ongoing","position":{"latitude":-6.9149,"longitude":107.6099,"accuracy_meters":12}}' \
  "https://antislop.stei.fun/api/incidents/<INCIDENT_ID>/confirmations"

# 21. Tingkat dan kuota pelapor (Baru / Tersertifikasi / Terpercaya)
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/credibility/me"

# 22. Panduan sertifikasi pelapor (versi dan URL PDF)
curl "https://antislop.stei.fun/api/credibility/guide"
```

Respons nomor 18 memuat `incident_id` dan `incident_status`, yaitu kejadian tempat laporan itu digabungkan.

`position` adalah posisi GPS pengirim. Laporan dan konfirmasi hanya diterima dalam 300 m dari titik kejadian (ditambah akurasi GPS, maks. 100 m); lebih jauh mendapat `422`. Posisi ini tidak disimpan. Akun ADMIN mendapat `403` karena hanya memoderasi.

## D. Rute, lokasi, dan lari

```sh
# 23. Cari tempat berdasarkan nama
curl -G -H "Authorization: Bearer <TOKEN>" --data-urlencode "q=Gedung Sate" \
  "https://antislop.stei.fun/api/places/search"

# 23b. Saran tempat saat mengetik (minimal 3 huruf)
curl -G -H "Authorization: Bearer <TOKEN>" --data-urlencode "q=Stasiun Band" \
  "https://antislop.stei.fun/api/places/autocomplete"

# 24. Risiko area di sekitar titik (radius dalam meter, bawaan 2000)
curl -H "Authorization: Bearer <TOKEN>" \
  "https://antislop.stei.fun/api/road-risks?lat=-6.9147&lon=107.6098&radius=2000"

# 25. Simpan rute favorit (Gratis 1 rute, Plus 10 rute)
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"name":"Rumah ke Kampus","origin":{"latitude":-6.9147,"longitude":107.6098},"destination":{"latitude":-6.8915,"longitude":107.6107},"mode":"driving","preference":"balanced"}' \
  "https://antislop.stei.fun/api/saved-routes"

# 26. Daftar rute tersimpan
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/saved-routes"

# 27. Hapus rute tersimpan
curl -X DELETE -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/saved-routes/<ROUTE_ID>"

# 28. Peringatan risiko untuk semua rute tersimpan (khusus paket Plus)
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/alerts"

# 29. Lari Aman: risiko area pada jam lari dan saran jam lain
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"latitude":-6.8915,"longitude":107.6107,"start_at":"2026-12-08T06:00:00+07:00","average_distance_meters":5000,"pace_minutes_per_km":7}' \
  "https://antislop.stei.fun/api/running/assess"
```

## E. Langganan Plus

```sh
# 30. Mulai pembayaran Plus (QRIS tiruan, berlaku 15 menit)
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"plan":"plus"}' \
  "https://antislop.stei.fun/api/subscriptions/checkout"

# 31. Status langganan sendiri
curl -H "Authorization: Bearer <TOKEN>" "https://antislop.stei.fun/api/subscriptions/me"
```

## F. Untuk kelompok mitra (Risk API, pakai API key)

```sh
# 32. Risiko jalan di sekitar titik pada jam tertentu
curl -H "X-API-Key: <API_KEY>" \
  "https://antislop.stei.fun/api/road-risks?lat=-6.9147&lon=107.6098&radius=2000&at=2026-12-08T17:00:00%2B07:00"

# 33. Sisa kuota API key hari ini (tidak mengurangi kuota)
curl -H "X-API-Key: <API_KEY>" "https://antislop.stei.fun/api/developer/usage"
```

Kuota harian: Mitra 1.000, Bisnis 50.000 request. Direset tengah malam WIB. Lewat kuota: `429` dengan header `Retry-After`.

## G. ADMIN (token akun ADMIN)

Memutus kejadian dan membuat atau mencabut API key wajib menyertakan `reason` (5–500 karakter). Untuk menandai spam dan memblokir akun, `reason` boleh dikosongkan (maks. 500 karakter); aksinya tetap dicatat di log moderasi.

```sh
# 33b. Antrean moderasi: kejadian disputed dan akun berisiko
curl -H "Authorization: Bearer <TOKEN_ADMIN>" "https://antislop.stei.fun/api/admin/moderation-queue"

# 34. Buat API key (kind: mitra | bisnis | integrasi). Nilai api_key hanya tampil SEKALI
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN_ADMIN>" \
  -d '{"name":"Kelompok 5","kind":"mitra","reason":"Akses Risk API untuk tugas integrasi"}' \
  "https://antislop.stei.fun/api/admin/api-keys"

# 35. Daftar API key
curl -H "Authorization: Bearer <TOKEN_ADMIN>" "https://antislop.stei.fun/api/admin/api-keys"

# 36. Cabut API key
curl -X DELETE -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN_ADMIN>" \
  -d '{"reason":"Kelompok sudah selesai memakai"}' \
  "https://antislop.stei.fun/api/admin/api-keys/<CLIENT_ID>"

# 37. Blokir / aktifkan akun (status: blocked | active)
curl -X PATCH -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN_ADMIN>" \
  -d '{"status":"blocked","reason":"Mengirim laporan palsu berulang"}' \
  "https://antislop.stei.fun/api/admin/users/<USER_ID>/status"

# 38. Tandai laporan sebagai spam
curl -X PATCH -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN_ADMIN>" \
  -d '{"status":"spam","reason":"Foto dan lokasi tidak sesuai"}' \
  "https://antislop.stei.fun/api/road-reports/<REPORT_ID>/moderation"

# 39. Putuskan kejadian yang disputed (decision: confirmed | resolved)
curl -X PATCH -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN_ADMIN>" \
  -d '{"decision":"resolved","reason":"Dicek petugas, genangan sudah surut"}' \
  "https://antislop.stei.fun/api/incidents/<INCIDENT_ID>/resolution"
```

## H. Antarlayanan (bukan untuk aplikasi)

```sh
# 40. Kirim hasil sertifikasi LumiSeal (API key jenis integrasi)
curl -X POST -H "Content-Type: application/json" -H "X-API-Key: <API_KEY_INTEGRASI>" \
  -d '{"session_id":"sesi-001","user_id":"<USER_ID>","guide_version":"<VERSI_PANDUAN>","score":82,"misconceptions":[]}' \
  "https://antislop.stei.fun/api/credibility/certifications"

# 41. Webhook pembayaran (header X-Signature = HMAC-SHA256 hex atas body, dengan PAYMENT_WEBHOOK_SECRET)
BODY='{"transaction_id":"<TRANSACTION_ID>","status":"paid","amount":15000,"paid_at":"2026-12-08T10:00:00+07:00"}'
SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "<PAYMENT_WEBHOOK_SECRET>" | sed 's/^.* //')
curl -X POST -H "Content-Type: application/json" -H "X-Signature: $SIG" -d "$BODY" \
  "https://antislop.stei.fun/api/payments/webhook"
```

## I. Sertifikasi lewat layanan integrasi (token RUAS yang sama)

```sh
# 42. Buka sesi mitra LumiSeal; respons memuat session_id (psess_...), expires_at, dan sapaan pembuka Lumi
curl -X POST -H "Authorization: Bearer <TOKEN>" "https://antislop-int.stei.fun/api/certifications/sessions"

# 43. Kirim penjelasan (1–1.000 karakter); respons memuat pertanyaan lanjutan
curl -X POST -H "Content-Type: application/json" -H "Authorization: Bearer <TOKEN>" \
  -d '{"text":"Laporan yang baik dikirim dari lokasi kejadian, dengan jenis dan tingkat keparahan yang sesuai."}' \
  "https://antislop-int.stei.fun/api/certifications/sessions/<SESSION_ID>/messages"

# 44. Selesai (minimal 2 penjelasan): LumiSeal menilai, lulus bila skor overall minimal 75
curl -X POST -H "Authorization: Bearer <TOKEN>" \
  "https://antislop-int.stei.fun/api/certifications/sessions/<SESSION_ID>/finish"
```

---

## Kode respons yang sering muncul

| Kode | Arti |
| --- | --- |
| `200` / `201` / `204` | Berhasil (`201` data baru dibuat, `204` berhasil tanpa isi) |
| `401` | Token atau API key tidak ada, salah, atau kedaluwarsa. Login ulang (nomor 11) atau refresh (nomor 16) |
| `403` | Tidak berhak, misalnya bukan ADMIN, fitur khusus Plus, atau mengonfirmasi kejadian yang dilaporkan sendiri |
| `404` | Data tidak ditemukan |
| `409` | Bentrok, misalnya email sudah terdaftar atau kejadian sudah tidak aktif |
| `422` | Isi request tidak valid. Lihat `error.issues` untuk field yang salah |
| `413` / `415` | Foto terlalu besar (> 500 KB) atau bukan JPEG |
| `429` | Terlalu sering (batas akun atau batas gateway per IP). Tunggu sesuai header `Retry-After` (detik) |
| `503` | Layanan pihak ketiga belum tersedia (`CONTRACT_UNAVAILABLE`) |

Semua error berbentuk:

```json
{"error": {"code": "unauthorized", "message": "An access token or API key is required."}}
```
