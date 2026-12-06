"""Text and sample values shown in Swagger UI (/api/docs). No runtime behavior depends on this."""

QUICK_GUIDE_URL = "https://github.com/Skyx59/ruas/blob/main/docs/api/panduan-cepat.md"

# Sample coordinates in Bandung, used to prefill "Try it out".
SAMPLE_LAT = -6.9147
SAMPLE_LON = 107.6098
SAMPLE_DEST_LAT = -6.9026
SAMPLE_DEST_LON = 107.6188

API_DESCRIPTION = f"""
API RUAS (Risk-Aware Urban Route Recommendation System): laporan kondisi jalan dari warga,
penilaian risiko rute, cuaca, dan langganan.

**Contoh curl siap pakai:** [Panduan Cepat]({QUICK_GUIDE_URL})

### Cara mencoba di halaman ini

1. Endpoint bergembok membutuhkan login. Buat akun lewat `POST /api/auth/register`.
2. Klik tombol **Authorize** di kanan atas. Pada **RuasOAuth2**, isi `username` dengan email
   dan `password`, lalu klik **Authorize**. Token berlaku 30 menit.
3. Kelompok mitra memakai kotak **RuasApiKey** (header `X-API-Key`) untuk `GET /api/road-risks`.
4. Buka sebuah endpoint, klik **Try it out**. Contoh isian (koordinat Bandung) sudah terisi.
   Ubah seperlunya, lalu klik **Execute**.

Halaman ini terhubung ke server sungguhan: laporan yang dikirim akan terlihat oleh warga lain.

### Kode respons

| Kode | Arti |
| --- | --- |
| 200, 201, 204 | Berhasil |
| 401 | Belum login, token kedaluwarsa, atau API key salah |
| 403 | Tidak berhak (bukan ADMIN, fitur Plus, atau melapor sendiri) |
| 404 | Data tidak ditemukan |
| 409 | Bentrok, misalnya email sudah terdaftar |
| 422 | Isian tidak valid; lihat `error.issues` |
| 429 | Terlalu sering; tunggu sesuai header `Retry-After` |
| 503 | Layanan pihak ketiga belum tersedia (`CONTRACT_UNAVAILABLE`) |

Semua error berbentuk `{{"error": {{"code", "message", "issues"}}}}`.
"""


def sample(value: float | str, summary: str = "Contoh") -> dict:
    """An `openapi_examples` entry that Swagger UI uses to prefill a query parameter."""
    return {"contoh": {"summary": summary, "value": value}}
