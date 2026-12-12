// Format tampilan saja. Tidak ada perhitungan ETA atau risiko di sini.

const days = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
const shortDays = ['MIN', 'SEN', 'SEL', 'RAB', 'KAM', 'JUM', 'SAB'];
const months = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
const pad = value => String(value).padStart(2, '0');
const toDate = value => (value instanceof Date ? value : value ? new Date(value) : null);
const valid = date => date && Number.isFinite(date.getTime());

export function formatTime(value) {
  const date = toDate(value);
  return valid(date) ? `${pad(date.getHours())}.${pad(date.getMinutes())}` : '—';
}

export function formatDate(value, { weekday = true } = {}) {
  const date = toDate(value);
  if (!valid(date)) return '—';
  return `${weekday ? `${days[date.getDay()]}, ` : ''}${date.getDate()} ${months[date.getMonth()]}`;
}

export function dayBadge(value) {
  const date = toDate(value);
  return valid(date) ? { day: shortDays[date.getDay()], date: String(date.getDate()) } : null;
}

function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** "18.40 hari ini", "07.00 besok", atau "6 Des 07.00". */
export function formatMoment(value, now = new Date()) {
  const date = toDate(value);
  if (!valid(date)) return '—';
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (sameDay(date, now)) return `${formatTime(date)} hari ini`;
  if (sameDay(date, tomorrow)) return `${formatTime(date)} besok`;
  return `${formatDate(date, { weekday: false })} ${formatTime(date)}`;
}

const fullMonths = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];

/** Tanggal lengkap, mis. "11 Januari 2027", atau "Sabtu, 13 Desember 2026" dengan `weekday`. */
export function formatFullDate(value, { weekday = false } = {}) {
  const date = toDate(value);
  if (!valid(date)) return '—';
  return `${weekday ? `${days[date.getDay()]}, ` : ''}${date.getDate()} ${fullMonths[date.getMonth()]} ${date.getFullYear()}`;
}

/** Tanggal dan jam, mis. "9 Des 14.30" (tahun ditulis bila bukan tahun ini). */
export function formatDateTime(value, now = new Date()) {
  const date = toDate(value);
  if (!valid(date)) return '—';
  const year = date.getFullYear() === now.getFullYear() ? '' : ` ${date.getFullYear()}`;
  return `${formatDate(date, { weekday: false })}${year} ${formatTime(date)}`;
}

/** Jam ("08.40") untuk 24 jam terakhir; lebih lama menjadi tanggal ("10 Des", dengan tahun bila beda tahun). */
export function formatStamp(value, now = new Date()) {
  const date = toDate(value);
  if (!valid(date)) return '—';
  if (now.getTime() - date.getTime() < 24 * 3600_000) return formatTime(date);
  return `${formatDate(date, { weekday: false })}${date.getFullYear() === now.getFullYear() ? '' : ` ${date.getFullYear()}`}`;
}

/** "baru saja", "12 menit lalu", "3 jam lalu"; lewat 24 jam menjadi tanggal dan jam aslinya. */
export function relativeTime(value, now = new Date()) {
  const date = toDate(value);
  if (!valid(date)) return '—';
  const minutes = Math.round((now.getTime() - date.getTime()) / 60000);
  if (minutes < 1) return 'baru saja';
  if (minutes < 60) return `${minutes} menit lalu`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} jam lalu`;
  return formatDateTime(date, now);
}

export function formatDuration(seconds) {
  if (!Number.isFinite(seconds)) return '—';
  const minutes = Math.max(1, Math.round(seconds / 60));
  if (minutes < 60) return `${minutes} mnt`;
  return `${Math.floor(minutes / 60)} j ${minutes % 60} mnt`;
}

export function formatDistance(meters) {
  if (!Number.isFinite(meters)) return '—';
  if (meters < 1000) return `${Math.round(meters)} m`;
  return `${(meters / 1000).toFixed(1).replace('.', ',')} km`;
}

export function formatNumber(value, digits = 1) {
  if (!Number.isFinite(value)) return '—';
  return Number.isInteger(value) ? String(value) : value.toFixed(digits).replace('.', ',');
}

export function formatPace(minutesPerKm) {
  if (!Number.isFinite(minutesPerKm) || minutesPerKm <= 0) return '—';
  let minutes = Math.floor(minutesPerKm);
  let seconds = Math.round((minutesPerKm - minutes) * 60);
  if (seconds === 60) { minutes += 1; seconds = 0; }
  return `${minutes}:${pad(seconds)} /km`;
}

export function formatRupiah(amount) {
  if (!Number.isFinite(amount)) return '—';
  return `Rp${Math.round(amount).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.')}`;
}

export function initials(text) {
  const words = String(text || '').split(/[\s@._-]+/).filter(Boolean);
  return (words.length > 1 ? words[0][0] + words[1][0] : (words[0] || '?').slice(0, 2)).toUpperCase();
}

// Kode cuaca WMO dari Open-Meteo (lewat RUAS) ke label dan ikon.
const weatherCodes = [
  [[0], 'Cerah', 'sun'],
  [[1, 2], 'Cerah berawan', 'cloud'],
  [[3], 'Berawan', 'cloud'],
  [[45, 48], 'Berkabut', 'cloud'],
  [[51, 53, 55, 56, 57], 'Gerimis', 'cloud-drizzle'],
  [[61, 66, 80], 'Hujan ringan', 'cloud-rain'],
  [[63, 81], 'Hujan sedang', 'cloud-rain'],
  [[65, 67, 82], 'Hujan lebat', 'cloud-rain'],
  [[71, 73, 75, 77, 85, 86], 'Salju', 'cloud-snow'],
  [[95, 96, 99], 'Badai petir', 'cloud-lightning'],
];

export function describeWeather(code) {
  const match = weatherCodes.find(([codes]) => codes.includes(code));
  return match ? { label: match[1], icon: match[2], rain: match[2] === 'cloud-rain' || match[2] === 'cloud-drizzle' || match[2] === 'cloud-lightning' } : { label: 'Tidak diketahui', icon: 'cloud', rain: false };
}
