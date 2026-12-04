# Identity and Access Management

Modul ini menangani akun, login, sesi, peran, API key, dan aksi ADMIN atas akun. Semua angka (masa berlaku token, batas login dan registrasi, kuota API key) ada di `constants.py`.

## Akun dan login

- `POST /api/auth/register` membuat akun USER dari `email`, `password` (12–128 karakter), dan `display_name` (1–50 karakter, wajib). Email disimpan huruf kecil, harus unik, dan juga mengisi kolom username internal. Email yang sudah terdaftar menghasilkan `409`. Registrasi dibatasi 20 per jam per IP klien, termasuk percobaan dengan email yang sudah terpakai.
- `POST /api/auth/token` memakai form OAuth2 password flow. Field `username` berisi email (huruf besar/kecil tidak berpengaruh). Akun lama yang dibuat sebelum v1.0.0 dan belum punya email tetap login dengan username (peka huruf besar/kecil). Respons berisi `access_token` JWT HS256 (30 menit) dan `refresh_token` (30 hari).
- Password salah, akun tak dikenal, dan akun nonaktif menghasilkan pesan `401` yang sama. Hash pengganti dipakai untuk akun yang tak dikenal agar waktu respons serupa.
- Server memeriksa signature serta klaim `sub`, `iat`, `exp`, `iss`, `aud`, dan `token_use`. Role dan status aktif dibaca dari SQLite setiap kali endpoint terlindungi dipanggil, sehingga perubahan role atau pemblokiran berlaku pada request berikutnya.

## Refresh token

- Refresh token adalah string acak 256-bit yang hanya disimpan sebagai hash SHA-256 di tabel `refresh_tokens`.
- Satu login memulai satu sesi yang berlaku **mutlak 30 hari sejak login**. `refresh_expires_in` berisi sisa masa sesi itu. Setelah habis, pengguna login ulang.
- `POST /api/auth/refresh` dengan `{"refresh_token": "..."}` menukar token dengan pasangan baru. Setiap refresh token hanya bisa dipakai sekali (bergilir); token pengganti mewarisi masa berlaku sesi.
- Memakai ulang token yang **sudah pernah dirotasi** dianggap tanda kebocoran: semua refresh token akun itu dicabut dan semua perangkat harus login ulang. Klien wajib menjalankan hanya satu proses refresh dalam satu waktu; dua refresh bersamaan dengan token yang sama akan memicu pencabutan ini.
- Token yang dicabut karena logout, pemblokiran akun, atau pencabutan massal sebelumnya hanya dianggap tidak valid (`401`) dan tidak mencabut sesi lain. Dengan begitu perangkat yang menyimpan token lama tidak bisa mengeluarkan sesi yang dibuat setelahnya.
- `POST /api/auth/logout` dengan `{"refresh_token": "..."}` mencabut token itu dan selalu mengembalikan `204`.
- Token kedaluwarsa dihapus saat ada login baru. Karena semua token dalam satu sesi kedaluwarsa bersamaan, penghapusan ini tidak menghilangkan riwayat rotasi sesi yang masih berjalan.
- Login yang sedang memeriksa password ketika akun diblokir tidak mendapat refresh token (`401`), karena pembuatan token memeriksa ulang status akun dalam transaksi yang sama.

## Profil dan nama akun

- `display_name` hanya terlihat oleh pemilik akun (`GET`/`PATCH /api/auth/me`, `GET /api/auth/me/profile`) dan oleh ADMIN (daftar pelapor di detail kejadian). Respons publik tidak pernah memuatnya. Akun yang dibuat sebelum kolom ini ada bernilai `null` sampai pemiliknya mengisi.
- `PATCH /api/auth/me` dengan `{"display_name": "..."}` mengubah nama akun.

`GET /api/auth/me/profile` memuat `account`, `statistics`, `contributor` (tingkat `baru`/`tersertifikasi`/`terpercaya`, bobot, dan status sertifikasi), serta `plan` (`gratis`/`plus`). Tingkat dan bobot dihitung modul Contributor Credibility dari sertifikasi dan rekam jejak. Sampai langganan tersedia (Fase 6), semua akun berpaket `gratis`.

## Ganti dan lupa password

- `POST /api/auth/me/password` dengan `{"current_password", "new_password"}` (password baru 12–128 karakter dan harus berbeda). Berhasil: `204`, lalu **semua refresh token akun dicabut** sehingga semua perangkat, termasuk yang dipakai, harus login ulang. Access token yang sudah terbit tetap berlaku sampai habis (paling lama 30 menit).
- Password lama yang salah menghasilkan `403`, bukan `401`, supaya klien tidak mengira sesinya berakhir. Percobaan memakai anggaran login per akun yang sama, sehingga password lama tidak bisa ditebak lebih cepat lewat endpoint ini.
- **Tidak ada reset password lewat email.** Akun yang lupa password direset ADMIN lewat CLI setelah memverifikasi pemiliknya di luar RUAS (lihat bagian CLI). Password baru diserahkan lewat kanal aman.

## Aksi ADMIN

Semua endpoint di bawah `/api/admin` hanya untuk ADMIN dan setiap aksi wajib menyertakan `reason` (5–500 karakter). Aksi dan alasannya dicatat di tabel `moderation_logs` dalam transaksi yang sama dengan perubahannya.

- `PATCH /api/admin/users/{id}/status` dengan `{"status": "blocked" | "active", "reason": "..."}`. Pemblokiran langsung menolak access token yang ada dan mencabut semua refresh token akun itu. ADMIN tidak dapat mengubah status akunnya sendiri. Permintaan yang tidak mengubah status tidak dicatat.
- `GET /api/admin/api-keys` menampilkan semua klien API (termasuk yang dicabut) tanpa key dan tanpa hash.
- `POST /api/admin/api-keys` dengan `name`, `kind` (`mitra`, `bisnis`, `integrasi`), `reason`, serta opsional `scopes` dan `daily_quota`. Key ditampilkan **sekali** di respons ini lalu hanya disimpan sebagai hash.
- `DELETE /api/admin/api-keys/{id}` dengan body `{"reason": "..."}` mencabut key. Datanya disimpan untuk audit.

## API key

Endpoint untuk pemegang API key memakai header `X-API-Key` dan dependency `require_api_key(scope)`. Key yang tidak ada atau dicabut menghasilkan `401`, cakupan yang tidak sesuai `403`, dan kuota harian habis `429` dengan `Retry-After` sampai tengah malam WIB. Request yang ditolak tidak dihitung. Pemotongan kuota dilakukan dalam satu pernyataan SQL sehingga request bersamaan tidak bisa melewati kuota.

| Jenis | Cakupan | Kuota per hari |
| --- | --- | --- |
| `mitra` | `risk:read` | 1.000 |
| `bisnis` | `risk:read` | 50.000 |
| `integrasi` | `certifications:write` | 10.000 (nilai awal) |

## Pembatas login dan registrasi

- Login dibatasi **per IP klien** (20 percobaan per 60 detik untuk semua akun; klien IPv6 dihitung per prefiks /64) dan **per akun** (10 percobaan per 60 detik dari semua IP). Untuk akun yang ada, jatah dihitung per akun, sehingga username dan email akun yang sama berbagi satu jatah. Untuk identitas yang tidak dikenal, jatah dihitung per nilai yang dicari (email dinormalisasi, username persis). Percobaan yang ditolak tidak dihitung. Jika batas tercapai, API mengembalikan `429` dengan `Retry-After` (jeda terpanjang dari batas yang terlampaui).
- Login dan registrasi berbagi batas **dua hash Argon2id berjalan bersamaan** sebagai pelindung memori container.
- IP klien diambil dari header `X-Real-IP` yang ditulis Nginx, hanya bila koneksi langsung berasal dari jaringan loopback atau privat (gateway Compose). Nginx mengisi alamat itu dari `CF-Connecting-IP` Cloudflare Tunnel untuk koneksi lokal atau privat saja. Header IP yang dikirim klien langsung ke core dari alamat publik diabaikan.
- State pembatas berada di memori satu worker dan direset saat worker direstart. Kunci yang sudah keluar dari jendelanya dibuang setiap 60 detik, dan tiap dimensi melacak paling banyak 20.000 kunci. Bila penuh, klien baru mendapat `429` sampai ruang tersedia, agar memori container tidak habis.

## Membuat akun lewat CLI

Jalankan dari terminal interaktif. Password diisi dua kali tanpa echo (12–128 karakter). Username peka huruf besar/kecil, unik, dan terbatas pada 3–64 huruf ASCII, angka, titik, underscore, atau tanda hubung. `--email` opsional dan membuat akun bisa login dengan email.

```sh
docker compose exec core-service python -m src.modules.identity.cli demo.user --role USER --email demo@example.com
docker compose exec core-service python -m src.modules.identity.cli demo.admin --role ADMIN --email admin@example.com
```

`--display-name` opsional untuk mengisi nama akun.

Reset password akun yang lupa (khusus ADMIN). `--admin` harus akun ADMIN aktif dan `--reason` wajib (5–500 karakter). Password baru diisi dua kali tanpa echo, semua refresh token akun itu dicabut, dan reset dicatat di `moderation_logs` sebagai `user.password_reset`:

```sh
docker compose exec core-service python -m src.modules.identity.cli reset-password warga@example.com --admin admin@example.com --reason "Verifikasi identitas di sekretariat"
```

Untuk Python lokal, jalankan perintah yang sama dengan `.venv/bin/python -m src.modules.identity.cli` dari `backend/core-service/` dengan path SQLite dan environment yang sama dengan server. ADMIN hanya dapat dibuat lewat CLI.

## Kunci dan hash

- Argon2id menggunakan 19 MiB, dua iterasi, dan satu lane per hash.
- `RUAS_JWT_SECRET` wajib diisi dengan generator kriptografis, misalnya `secrets.token_hex(32)`. Validasi `iat`/`exp` memberi toleransi selisih jam 30 detik (`JWT_CLOCK_SKEW_SECONDS`). Menukar kunci membuat semua access token sebelumnya tidak valid (refresh token tetap berlaku karena disimpan di database). Gunakan kunci berbeda untuk staging dan production.

[Dokumentasi OAuth2 JWT FastAPI](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/).
