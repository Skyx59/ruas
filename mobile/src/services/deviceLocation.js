import { Platform } from 'react-native';
import * as Location from 'expo-location';
import { isCoordinate } from '../utils/validation';

export async function describeLocation(coordinate) {
  if (!isCoordinate(coordinate) || Platform.OS === 'web') return 'Titik yang dipilih';
  let timer;
  try {
    const results = await Promise.race([
      Location.reverseGeocodeAsync(coordinate),
      new Promise(resolve => { timer = setTimeout(() => resolve([]), 3000); }),
    ]);
    const address = results[0];
    return address ? [...new Set([address.name, address.street, address.district, address.city].filter(Boolean))].join(', ') || 'Titik yang dipilih' : 'Titik yang dipilih';
  } catch { return 'Titik yang dipilih'; }
  finally { clearTimeout(timer); }
}

export async function getDeviceLocation() {
  const permission = await Location.requestForegroundPermissionsAsync();
  if (permission.status !== 'granted') throw new Error('Izin lokasi ditolak. Anda tetap dapat memilih lokasi dengan mengetuk peta.');
  if (!await Location.hasServicesEnabledAsync()) throw new Error('GPS perangkat belum aktif. Aktifkan GPS atau pilih lokasi di peta.');
  let timer;
  try {
    const position = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('GPS belum mendapat posisi. Pilih lokasi di peta atau coba lagi.')), 12000); }),
    ]);
    const coordinate = { latitude: position.coords.latitude, longitude: position.coords.longitude };
    if (!isCoordinate(coordinate)) throw new Error('Posisi GPS tidak valid. Pilih lokasi di peta.');
    const address = await describeLocation(coordinate);
    const accuracy = Number.isFinite(position.coords.accuracy) ? Math.round(position.coords.accuracy) : null;
    return { label: address === 'Titik yang dipilih' ? 'Lokasi saat ini' : address, coordinate, accuracy, source: 'gps' };
  } finally { clearTimeout(timer); }
}

/**
 * Posisi GPS pengirim untuk aturan saksi di lokasi (laporan dan konfirmasi). Memakai akurasi
 * tinggi dan menolak fix yang terlalu lama, kurang akurat, atau berasal dari aplikasi pemalsu
 * lokasi (Android menandainya `mocked`). `rules` dari GET /road-reports/rules; bila belum ada,
 * hanya server yang memeriksa.
 */
export async function getWitnessPosition(rules) {
  const permission = await Location.requestForegroundPermissionsAsync();
  if (permission.status !== 'granted') throw new Error('Izin lokasi diperlukan: laporan dan konfirmasi hanya diterima dari dekat kejadian.');
  if (!await Location.hasServicesEnabledAsync()) throw new Error('GPS perangkat belum aktif. Aktifkan GPS untuk melapor atau mengonfirmasi.');
  let timer;
  try {
    const position = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }),
      new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('GPS belum mendapat posisi. Coba lagi di tempat terbuka.')), 15000); }),
    ]);
    if (position.mocked) throw new Error('Lokasi berasal dari aplikasi pemalsu lokasi. Matikan aplikasi itu untuk melapor.');
    const coordinate = { latitude: position.coords.latitude, longitude: position.coords.longitude };
    if (!isCoordinate(coordinate)) throw new Error('Posisi GPS tidak valid. Coba lagi.');
    const accuracy = Number.isFinite(position.coords.accuracy) ? position.coords.accuracy : null;
    if (accuracy == null) throw new Error('Akurasi GPS tidak diketahui. Coba lagi di tempat terbuka.');
    if (rules?.maxAccuracyMeters && accuracy > rules.maxAccuracyMeters) {
      throw new Error(`Akurasi GPS ${Math.round(accuracy)} m, perlu ${rules.maxAccuracyMeters} m atau lebih baik. Pindah ke tempat terbuka lalu coba lagi.`);
    }
    if (rules?.maxAgeSeconds && Number.isFinite(position.timestamp) && Date.now() - position.timestamp > rules.maxAgeSeconds * 1000) {
      throw new Error('Posisi GPS sudah terlalu lama. Coba lagi.');
    }
    return { coordinate, accuracy: Math.max(1, Math.round(accuracy)) };
  } finally { clearTimeout(timer); }
}
