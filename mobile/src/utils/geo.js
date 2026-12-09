const EARTH_RADIUS_METERS = 6371008.8;
const radians = degrees => degrees * Math.PI / 180;

/**
 * Jarak garis lurus (haversine) antara dua koordinat, dalam meter. Hanya untuk memandu pengguna
 * sebelum mengirim (aturan saksi 300 m); server tetap yang memutuskan.
 */
export function distanceMeters(a, b) {
  const dLat = radians(b.latitude - a.latitude);
  const dLon = radians(b.longitude - a.longitude);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(radians(a.latitude)) * Math.cos(radians(b.latitude)) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_METERS * Math.asin(Math.min(1, Math.sqrt(h)));
}
