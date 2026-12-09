# Nilai awal Environmental Data. Ubah di sini saja.
from datetime import timedelta

EXTERNAL_TIMEOUT_SECONDS = 5
"""Batas waktu satu request ke sumber eksternal; request pengguna tidak menunggu lebih lama."""

USER_AGENT = "RUAS/1.0"

# Open-Meteo (prakiraan per jam)
DEFAULT_OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_VARIABLES = ("temperature_2m", "precipitation", "precipitation_probability", "weather_code", "wind_speed_10m")
WEATHER_FORECAST_DAYS = 3
WEATHER_CACHE_TTL = timedelta(hours=1)
"""Open-Meteo memperbarui model per jam; cache lebih muda dari ini tidak diambil ulang."""
WEATHER_GRID_DEGREES = 0.05
"""Koordinat dibulatkan ke petak ~5,5 km agar titik berdekatan berbagi satu cache."""
WEATHER_CACHE_RETENTION = timedelta(days=2)

# PetaBencana (laporan banjir)
DEFAULT_PETABENCANA_BASE_URL = "https://data.petabencana.id"
FLOOD_FETCH_PERIOD_SECONDS = 24 * 3600
"""Rentang laporan yang diminta setiap pengambilan (API menerima maksimal 7 hari)."""
FLOOD_REFRESH_INTERVAL = timedelta(minutes=10)
"""Jeda minimum antar percobaan pengambilan, berhasil maupun gagal."""
FLOOD_REPORT_RETENTION = timedelta(days=7)

# GET /environment/floods (P2)
FLOOD_LIST_WINDOW = timedelta(hours=6)
"""Nilai awal usulan: laporan banjir yang ditampilkan adalah 6 jam terakhir, sama dengan masa
berlaku kejadian flood RUAS."""
FLOOD_LIST_DEFAULT_RADIUS_METERS = 2_000
FLOOD_LIST_MAX_RADIUS_METERS = 20_000
FLOOD_LIST_LIMIT = 100
