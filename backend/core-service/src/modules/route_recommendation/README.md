# Route Recommendation

Rute, ETA, dan jarak selalu berasal dari [openrouteservice](https://openrouteservice.org/) (ORS) tanpa tambahan menit tetap. RUAS menambahkan penilaian risiko di atasnya. Semua angka ada di `constants.py`; nilai yang tidak diberi angka oleh rancangan ditandai "nilai awal usulan".

## ORS

- Directions: `POST {ORS_BASE_URL}/v2/directions/{driving-car|foot-walking}/geojson` dengan rute alternatif. Geocoding: `GET {ORS_GEOCODE_BASE_URL}/search` dibatasi Indonesia. Path mengikuti pengumuman migrasi ORS ke `api.heigit.org` (April 2026); geocoding berada di `https://api.heigit.org/pelias/v1`, terpisah dari base directions.
- Key dikirim di header `Authorization` tanpa awalan `Bearer`. Tanpa `ORS_API_KEY`, endpoint yang butuh ORS mengembalikan `503 CONTRACT_UNAVAILABLE`.
- Respons ORS di-cache 5 menit di SQLite (`ors_cache`). Tidak ada mesin routing lokal.
- Tampilkan atribusi "© openrouteservice.org by HeiGIT | Map data © OpenStreetMap contributors" di aplikasi.

## Penilaian risiko

- **Risiko kejadian** = poin keparahan (low 1, medium 2, high 4) × faktor keyakinan (unconfirmed 0,3, disputed 0,5, confirmed 0,8, verified 1,0).
- **Risiko rute** = jumlah risiko kejadian aktif dalam 30 m dari jalur + risiko cuaca. Banjir PetaBencana yang tidak cocok dengan kejadian flood mana pun (300 m dan 1 jam) dihitung sebagai kejadian dengan faktor 0,8 dan keparahan sedang (nilai awal usulan).
- **Jam melintas** tiap titik = jam berangkat + durasi kumulatif segmen ORS (dibagi per step sebanding jarak). Kejadian yang kedaluwarsa sebelum pengguna tiba tidak dihitung.
- **Risiko cuaca** (nilai awal usulan, kategori intensitas hujan per jam BMKG): < 1 mm = 0, ringan 1–5 mm = 1, sedang 5–10 mm = 2, lebat ≥ 10 mm atau badai petir (WMO 95–99) = 4. Diambil nilai tertinggi di sepanjang jalur pada jam melintas. Bila cuaca tidak tersedia, risiko cuaca 0 dan alasan menyebutkannya.
- **Tingkat risiko** (nilai awal usulan): Rendah < 2, Sedang 2 sampai < 4, Tinggi ≥ 4.
- **Jalan tertutup**: obstacle berkeparahan high. Bila rute melewatinya, area di sekitarnya dikirim sebagai `avoid_polygons` dan rute diminta ulang.
- **Saran jam berangkat** (Plus): rute pertama dinilai ulang untuk keberangkatan tiap 30 menit sampai 3 jam berikutnya (nilai awal usulan). Jam dengan risiko lebih rendah dikembalikan di `departure_suggestions`, paling banyak 3. ETA ORS tidak bergantung jam, jadi yang berubah hanya kejadian yang masih aktif saat tiba dan cuaca. Pengguna Gratis mendapat `departure_note`.
- **Preferensi**: `fastest` urut ETA; `safest` urut risiko lalu ETA; `balanced` gabungan ETA dan risiko yang masing-masing dibagi nilai terbesar di antara alternatif (bobot 0,5 : 0,5).

## Endpoint

| Method dan path | Akses | Keterangan |
| --- | --- | --- |
| GET `/api/places/search?q=` | Login | Pencarian tempat (ORS geocoding), opsional `lat`/`lon` sebagai fokus |
| GET `/api/places/autocomplete?q=` | Login | Saran saat mengetik (ORS autocomplete untuk teks setengah jadi, minimal 3 huruf), maks. 5, bentuk sama dengan search, cache 5 menit |
| POST `/api/routes/evaluate` | Publik (round trip: Plus) | `origin`, `destination`, `mode` (`driving`/`foot`), `preference`, `depart_at`, `round_trip` opsional (foot) |
| GET `/api/road-risks?lat&lon&radius&at` | Token RUAS atau `X-API-Key` (`risk:read`) | Risk API; kuota API key hanya terpotong untuk request yang valid |
| GET/POST/DELETE `/api/saved-routes` | USER | Gratis 1 rute, Plus 10 (batas di `billing/constants.py`); hanya milik sendiri |
| GET `/api/alerts` | USER, Plus | Dihitung saat diminta: rute tersimpan dengan risiko Sedang/Tinggi |
| POST `/api/running/assess` | USER | Risiko area (radius setengah jarak rata-rata) pada jam lari, jam lain di hari yang sama yang lebih rendah risikonya, dan rute melingkar foot-walking untuk Plus |

Keluaran per rute: `eta_seconds`, `distance_meters`, `risk_score`, `risk_level`, kejadian yang dilewati beserta statusnya, `reasons`, dan `data_updated_at` (waktu evaluasi kejadian, pengambilan cuaca, dan pengambilan banjir).

## Konfigurasi

| Variabel | Bawaan |
| --- | --- |
| `ORS_API_KEY` | Kosong (routing belum tersedia) |
| `ORS_BASE_URL` | `https://api.heigit.org/openrouteservice` |
| `ORS_GEOCODE_BASE_URL` | `https://api.heigit.org/pelias/v1` |
