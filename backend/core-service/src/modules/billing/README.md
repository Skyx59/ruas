# Subscription and Billing

Paket Gratis dan Plus, pembayaran QRIS tiruan, dan pemakaian API key. Semua angka ada di `constants.py`; nilai yang tidak diberi angka oleh rancangan ditandai "nilai awal usulan".

## Paket

| Paket | Harga | Hak |
| --- | --- | --- |
| Gratis | Rp0 | 1 rute tersimpan, penilaian risiko jadwal lari |
| Plus | Rp15.000 per 30 hari | 10 rute tersimpan, peringatan rute, saran jam berangkat, rute lari melingkar |

Paket dibaca saat diminta (`SubscriptionPlans`): akun berstatus Plus selama masih ada periode langganan yang `ends_at`-nya di masa depan. Tidak ada scheduler; Plus berakhir dengan sendirinya. Route Recommendation membaca paket lewat `plan_provider`, dan `/api/auth/me/profile` menampilkannya.

## Pembayaran

1. `POST /api/subscriptions/checkout` membuat tagihan lewat `PaymentProvider`. Penyedia saat ini adalah `MockQrisProvider` (QRIS tiruan): payload QR berisi ID transaksi dan nominal, tetapi tidak bisa dibayar dengan aplikasi bank. QR berlaku 15 menit (nilai awal usulan). Selama masih ada tagihan `pending` yang belum kedaluwarsa, checkout mengembalikan tagihan itu (200), bukan membuat yang baru.
2. Penyedia mengirim hasil ke `POST /api/payments/webhook` dengan header `X-Signature` berisi HMAC-SHA256 (hex) atas body mentah, memakai `PAYMENT_WEBHOOK_SECRET`.
3. Status `paid` wajib menyertakan `paid_at`, yaitu waktu penyedia menerima pembayaran (dengan zona waktu). Pembayaran hanya diakui bila `paid_at` tidak melewati masa berlaku QR, seperti QRIS dinamis yang tidak bisa dibayar setelah kedaluwarsa. Waktu penyedia yang dipakai, bukan waktu webhook tiba, jadi keterlambatan jaringan tidak membatalkan pembayaran yang sah. `paid` dengan `paid_at` setelah kedaluwarsa dicatat sebagai `expired` dan tidak mengaktifkan Plus.
4. Pembayaran sukses membuat Plus aktif 30 hari sejak webhook diterima. Membayar lagi saat Plus masih aktif memperbarui masa aktif menjadi 30 hari sejak webhook itu (renew, tidak ditumpuk). Event `SubscriptionActivated` diterbitkan setelah transaksi tersimpan.
5. Transaksi yang sudah `paid`, `failed`, atau `expired` bersifat final. Pengiriman ulang atau notifikasi yang bertentangan dijawab 200 dengan hasil tersimpan agar penyedia berhenti mengirim ulang; notifikasi yang bertentangan dicatat di log. Nominal harus sama dengan tagihan (409 bila berbeda).

Tagihan `pending` yang melewati masa berlaku QR ditampilkan `expired` saat dibaca; status tersimpan berubah ketika hasil dari penyedia tiba.

Body webhook (kontrak QRIS tiruan):

```json
{"transaction_id": "<uuid>", "status": "paid", "amount": 15000, "paid_at": "2026-12-04T13:45:00Z"}
```

Simulasi pembayaran di lingkungan pengembangan:

```bash
BODY="{\"transaction_id\":\"<uuid>\",\"status\":\"paid\",\"amount\":15000,\"paid_at\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"}"
SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$PAYMENT_WEBHOOK_SECRET" -hex | sed 's/^.* //')
curl -X POST http://localhost/api/payments/webhook -H "Content-Type: application/json" -H "X-Signature: $SIG" -d "$BODY"
```

Tanpa `PAYMENT_WEBHOOK_SECRET`, checkout dan webhook mengembalikan `503 CONTRACT_UNAVAILABLE`, karena hasil pembayaran tidak bisa diverifikasi.

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/plans` | Publik | Harga, masa aktif, batas rute tersimpan, dan fitur tiap paket |
| POST `/api/subscriptions/checkout` | USER (ADMIN `403`, hanya memoderasi) | Body `{"plan":"plus"}`; mengembalikan `transaction_id`, `qr_payload`, nominal, dan `expires_at` |
| GET `/api/subscriptions/me` | Login | Paket, `active_until`, dan transaksi terakhir (untuk memantau pembayaran) |
| POST `/api/payments/webhook` | Tanda tangan HMAC | Hasil pembayaran dari penyedia |
| GET `/api/developer/usage` | `X-API-Key` | Kuota harian, pemakaian hari ini, sisa, dan waktu reset (00.00 WIB); tidak memotong kuota |

## Tabel

- `payment_transactions`: satu baris per tagihan QRIS (`pending`, `paid`, `failed`, `expired`).
- `subscriptions`: satu periode Plus per pembayaran sukses (`transaction_id` unik, jadi satu pembayaran tidak bisa mengaktifkan dua periode).

## Konfigurasi

| Variabel | Bawaan |
| --- | --- |
| `PAYMENT_WEBHOOK_SECRET` | Kosong (pembayaran belum tersedia); minimal 32 karakter |
