# Nilai awal Route Recommendation (ATURAN DOMAIN v1.0.0). Ubah di sini saja.
# Nilai yang tidak diberi angka oleh rancangan ditandai "nilai awal usulan".
from datetime import timedelta

# Profil ORS per mode
ORS_PROFILES = {"driving": "driving-car", "foot": "foot-walking"}
DEFAULT_ORS_BASE_URL = "https://api.heigit.org/openrouteservice"
DEFAULT_ORS_GEOCODE_BASE_URL = "https://api.heigit.org/pelias/v1"
ORS_ALTERNATIVES = {"target_count": 3, "weight_factor": 1.8, "share_factor": 0.8}
"""Nilai awal usulan untuk rute alternatif ORS. Bawaan ORS (weight_factor 1,4, share_factor 0,6) sering hanya
memberi satu rute untuk perjalanan pendek di kota, jadi alternatif boleh sampai 1,8 kali lebih lama dan
berbagi hingga 80% jalur dengan rute utama."""
ROUTE_CACHE_TTL = timedelta(minutes=5)
"""Respons ORS di-cache beberapa menit."""
PLACE_SEARCH_COUNTRY = "IDN"
PLACE_SEARCH_SIZE = 5

# Risiko kejadian
SEVERITY_POINTS = {"low": 1, "medium": 2, "high": 4}
CONFIDENCE_FACTORS = {"unconfirmed": 0.3, "disputed": 0.5, "confirmed": 0.8, "verified": 1.0}
ROUTE_INCIDENT_BUFFER_METERS = 30
"""Kejadian aktif dalam 30 m dari jalur dihitung."""
UNMATCHED_FLOOD_FACTOR = 0.8
UNMATCHED_FLOOD_SEVERITY = "medium"
"""Nilai awal usulan: laporan PetaBencana tidak memuat keparahan versi RUAS, dihitung sedang."""
CLOSURE_SEVERITY = "high"
CLOSURE_TYPE = "obstacle"
CLOSURE_AVOID_RADIUS_METERS = 30
"""Nilai awal usulan: radius poligon yang dihindari di sekitar obstacle high."""
HAZARD_AVOID_RADIUS_METERS = 80
"""Nilai awal usulan: radius poligon di sekitar kejadian di jalur saat mencari rute yang menghindarinya."""
SAME_ROUTE_TOLERANCE = 0.02
"""Nilai awal usulan: dua rute dianggap sama bila jarak dan waktu tempuhnya berbeda kurang dari 2%."""
CORRIDOR_MARGIN_METERS = 2_000
"""Area pencarian kejadian penutup jalan di sekitar asal-tujuan."""

# Risiko cuaca (nilai awal usulan; kategori intensitas hujan per jam BMKG)
WEATHER_RISK_BY_PRECIPITATION = ((10.0, 4), (5.0, 2), (1.0, 1))
"""(curah hujan mm/jam minimum, poin): lebat >= 10 = 4, sedang >= 5 = 2, ringan >= 1 = 1, lainnya 0."""
THUNDERSTORM_CODES = range(95, 100)
THUNDERSTORM_POINTS = 4

# Tingkat risiko (nilai awal usulan)
RISK_LEVELS = ((4.0, "Tinggi"), (2.0, "Sedang"), (0.0, "Rendah"))

# Preferensi balanced: gabungan ETA dan risiko yang dinormalkan
BALANCED_ETA_WEIGHT = 0.5
BALANCED_RISK_WEIGHT = 0.5

# Saran jam berangkat (Plus; nilai awal usulan)
DEPARTURE_SUGGESTION_STEP = timedelta(minutes=30)
DEPARTURE_SUGGESTION_HORIZON = timedelta(hours=3)
"""Jam berangkat lain yang dinilai: tiap 30 menit sampai 3 jam setelah jam berangkat."""
DEPARTURE_SUGGESTION_LIMIT = 3

# Rute tersimpan per paket: hak paket ditetapkan Subscription and Billing.
from src.modules.billing.constants import SAVED_ROUTE_LIMITS  # noqa: E402,F401

# Lari aman
RUNNING_RADIUS_MIN_METERS = 400
RUNNING_RADIUS_MAX_METERS = 1_500
"""Nilai awal usulan: area lari = jarak / pi (lintasan melingkar sepanjang jarak itu paling jauh sejauh
diameternya dari titik mulai), dibatasi 400 m sampai 1,5 km. Sebelumnya setengah jarak lari, sehingga
lari 10 km menilai radius 5 km."""
RUNNING_EDGE_FACTOR = 0.5
"""Nilai awal usulan: kejadian di tepi area lari dihitung setengah; kejadian di titik mulai dihitung penuh
(turun linear menurut jarak)."""
RUNNING_MAX_DISTANCE_METERS = 50_000
RUNNING_MIN_DISTANCE_METERS = 500
