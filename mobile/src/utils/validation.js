// Validasi isian di ponsel. Batas mengikuti API RUAS v1.0.0; server tetap memvalidasi ulang.
export const PASSWORD_MIN = 12;
export const PASSWORD_MAX = 128;
export const DESCRIPTION_MAX = 300;
export const REASON_MIN = 5;
export const DISPLAY_NAME_MAX = 50;

const typeValues = ['flood', 'traffic', 'obstacle'];
const severityValues = ['low', 'medium', 'high'];
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function isCoordinate(value) {
  return Boolean(value && Number.isFinite(value.latitude) && Number.isFinite(value.longitude) && Math.abs(value.latitude) <= 90 && Math.abs(value.longitude) <= 180);
}

export function validateTrip(trip) {
  const errors = {};
  if (!isCoordinate(trip.origin?.coordinate)) errors.origin = 'Gunakan GPS atau pilih titik asal di peta.';
  if (!isCoordinate(trip.destination?.coordinate)) errors.destination = 'Cari tujuan, contoh: Stasiun Bandung, atau pilih di peta.';
  if (isCoordinate(trip.origin?.coordinate) && isCoordinate(trip.destination?.coordinate)
    && Math.abs(trip.origin.coordinate.latitude - trip.destination.coordinate.latitude) < 0.00001
    && Math.abs(trip.origin.coordinate.longitude - trip.destination.coordinate.longitude) < 0.00001) errors.destination = 'Tujuan harus berbeda dengan titik asal.';
  return errors;
}

export function validateReport(draft) {
  const errors = {};
  if (!isCoordinate(draft.location?.coordinate)) errors.location = 'Pilih titik kejadian di peta atau gunakan GPS.';
  if (!typeValues.includes(draft.type)) errors.type = 'Pilih jenis kejadian.';
  if (!severityValues.includes(draft.severity)) errors.severity = 'Pilih tingkat keparahan.';
  const description = (draft.description || '').trim();
  if (!description) errors.description = 'Jelaskan kondisi jalan yang Anda temukan.';
  else if (description.length > DESCRIPTION_MAX) errors.description = `Deskripsi maksimal ${DESCRIPTION_MAX} karakter.`;
  return errors;
}

export function passwordStrength(password = '') {
  if (password.length < PASSWORD_MIN) return { level: 0, label: `Minimal ${PASSWORD_MIN} karakter` };
  const variety = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter(pattern => pattern.test(password)).length;
  if (password.length >= 16 && variety >= 3) return { level: 3, label: 'Kuat' };
  if (variety >= 2) return { level: 2, label: `Cukup kuat, minimal ${PASSWORD_MIN} karakter` };
  return { level: 1, label: 'Lemah, tambahkan angka atau simbol' };
}

export function validateDisplayName(name) {
  const text = (name || '').trim();
  if (!text) return 'Nama akun wajib diisi.';
  if (text.length > DISPLAY_NAME_MAX) return `Nama akun maksimal ${DISPLAY_NAME_MAX} karakter.`;
  return null;
}

export function validatePasswordChange({ currentPassword, newPassword, confirmPassword }) {
  const errors = {};
  if (!currentPassword) errors.currentPassword = 'Password saat ini wajib diisi.';
  if (!newPassword || newPassword.length < PASSWORD_MIN) errors.newPassword = `Password baru minimal ${PASSWORD_MIN} karakter.`;
  else if (newPassword.length > PASSWORD_MAX) errors.newPassword = `Password baru maksimal ${PASSWORD_MAX} karakter.`;
  else if (newPassword === currentPassword) errors.newPassword = 'Password baru harus berbeda dari password saat ini.';
  if (confirmPassword !== newPassword) errors.confirmPassword = 'Konfirmasi password harus sama.';
  return errors;
}

export function validateCredentials(values, registration = false) {
  const errors = {};
  if (registration) {
    const nameError = validateDisplayName(values.displayName);
    if (nameError) errors.displayName = nameError;
  }
  const email = (values.email || '').trim();
  if (!email) errors.email = 'Email wajib diisi.';
  else if (!EMAIL.test(email)) errors.email = 'Masukkan alamat email yang valid.';
  if (!values.password) errors.password = 'Password wajib diisi.';
  else if (registration && values.password.length < PASSWORD_MIN) errors.password = `Password minimal ${PASSWORD_MIN} karakter.`;
  else if (registration && values.password.length > PASSWORD_MAX) errors.password = `Password maksimal ${PASSWORD_MAX} karakter.`;
  if (registration && values.confirmPassword !== values.password) errors.confirmPassword = 'Konfirmasi password harus sama.';
  if (registration && !values.acceptedGuide) errors.acceptedGuide = 'Baca dan setujui Panduan Pelaporan RUAS.';
  return errors;
}

export function validateReason(reason) {
  const text = (reason || '').trim();
  if (text.length < REASON_MIN) return `Alasan minimal ${REASON_MIN} karakter.`;
  if (text.length > 500) return 'Alasan maksimal 500 karakter.';
  return null;
}

/** Catatan moderasi opsional (hapus spam, blokir akun): boleh kosong, paling panjang 500 karakter. */
export function validateNote(note) {
  return (note || '').trim().length > 500 ? 'Catatan maksimal 500 karakter.' : null;
}

export function validateRunInput({ averageDistanceMeters, paceMinutesPerKm }) {
  const errors = {};
  if (!Number.isFinite(averageDistanceMeters) || averageDistanceMeters < 500 || averageDistanceMeters > 50000) errors.distance = 'Jarak rata-rata antara 0,5 dan 50 km.';
  if (!Number.isFinite(paceMinutesPerKm) || paceMinutesPerKm <= 2 || paceMinutesPerKm > 20) errors.pace = 'Pace antara 2 dan 20 menit per km.';
  return errors;
}
