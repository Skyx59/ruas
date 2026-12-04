// Pemetaan respons TrainTracker (https://oktoirghi.stei.fun/api) ke model RUAS.
//
// SUDAH DIPASTIKAN (dicek 4 Desember 2026 dari pesan validasi API):
// - POST /auth/login body { email, password }
// - POST /auth/refresh dan POST /auth/logout body { refreshToken }
// - GET /auth/me, GET /programs, dan GET /sessions memerlukan token akses (401 tanpa token)
// - Format error { error: { code, message, details } }
// - Dari rancangan: token akses 15 menit, refresh token bergilir, login 10 kali per 15 menit
//
// PERLU DICEK: bentuk respons login, program, dan sesi belum didokumentasikan publik.
// Semua nama field di bawah yang diberi tanda "PERLU DICEK" adalah kandidat. Field yang tidak cocok
// tidak ditebak: nilainya null dan layar meminta data itu dari pengguna atau menyembunyikannya.
// Setelah dokumentasi TrainTracker tersedia, cukup sesuaikan file ini.

import { isCoordinate } from '../utils/validation';

export const TRAINTRACKER_ACCESS_TTL_SECONDS = 15 * 60;
/** Jumlah sesi lari terakhir untuk menghitung jarak rata-rata dan pace. Nilai awal usulan. */
export const RECENT_RUNS = 5;

const pick = (object, keys) => {
  for (const key of keys) {
    if (object?.[key] !== undefined && object[key] !== null) return object[key];
  }
  return null;
};
const finite = value => (typeof value === 'number' && Number.isFinite(value) ? value : typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value)) ? Number(value) : null);

/** Daftar bisa berupa array langsung atau dibungkus. PERLU DICEK: pembungkus mana yang dipakai. */
export function listFrom(body, key) {
  if (Array.isArray(body)) return body;
  for (const candidate of [key, 'items', 'data', 'results']) {
    if (Array.isArray(body?.[candidate])) return body[candidate];
    if (Array.isArray(body?.data?.[candidate])) return body.data[candidate];
  }
  return [];
}

/** Respons login atau refresh. PERLU DICEK: nama field token dan masa berlaku. */
export function tokensFrom(body) {
  const source = body?.data && typeof body.data === 'object' ? body.data : body;
  const tokens = source?.tokens && typeof source.tokens === 'object' ? source.tokens : source;
  const accessToken = pick(tokens, ['accessToken', 'access_token']);
  const refreshToken = pick(tokens, ['refreshToken', 'refresh_token']);
  if (typeof accessToken !== 'string' || typeof refreshToken !== 'string') {
    const error = new Error('Respons token TrainTracker tidak dikenali.');
    error.code = 'INVALID_RESPONSE';
    throw error;
  }
  const expiresIn = finite(pick(tokens, ['expiresIn', 'expires_in']));
  return { accessToken, refreshToken, expiresIn: expiresIn ?? TRAINTRACKER_ACCESS_TTL_SECONDS };
}

/** PERLU DICEK: bentuk GET /auth/me. Hanya nama dan email yang dibaca. */
export function accountFrom(body) {
  const user = body?.user || body?.data?.user || body?.data || body;
  return { name: pick(user, ['name', 'fullName', 'full_name']), email: pick(user, ['email']) };
}

function kindFrom(raw) {
  const text = String(raw || '').toLowerCase();
  if (/lari|run|jog/.test(text)) return 'run';
  if (/gym|fitnes/.test(text)) return 'gym';
  if (/home|rumah/.test(text)) return 'home';
  return null;
}

function outdoorFrom(raw) {
  const text = String(raw || '').toLowerCase();
  if (/outdoor|luar/.test(text)) return true;
  if (/indoor|dalam|gym|home|rumah|treadmill/.test(text)) return false;
  return null;
}

function distanceMetersFrom(item) {
  // Satuan hanya diambil dari nama field yang menyebut satuannya. PERLU DICEK.
  const km = finite(pick(item, ['distanceKm', 'distance_km', 'targetDistanceKm', 'target_distance_km']));
  if (km !== null) return km * 1000;
  return finite(pick(item, ['distanceMeters', 'distance_meters', 'distance_m', 'targetDistanceMeters', 'target_distance_meters']));
}

function durationSecondsFrom(item) {
  const seconds = finite(pick(item, ['durationSeconds', 'duration_seconds', 'duration_s', 'movingTimeSeconds']));
  if (seconds !== null) return seconds;
  const minutes = finite(pick(item, ['durationMinutes', 'duration_minutes', 'duration_min']));
  return minutes !== null ? minutes * 60 : null;
}

function isoFrom(value) {
  if (typeof value !== 'string') return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? new Date(time).toISOString() : null;
}

function coordinateFrom(item) {
  const location = item?.location && typeof item.location === 'object' ? item.location : item;
  const value = { latitude: finite(pick(location, ['latitude', 'lat'])), longitude: finite(pick(location, ['longitude', 'lng', 'lon'])) };
  return isCoordinate(value) ? value : null;
}

/** Program latihan. PERLU DICEK: semua field program. */
export function programFrom(item) {
  if (!item || typeof item !== 'object') return null;
  const id = pick(item, ['id', '_id', 'programId']);
  if (id === null) return null;
  const kind = kindFrom(pick(item, ['type', 'category', 'kind', 'activity', 'activityType']));
  const locationText = pick(item, ['locationType', 'location_type', 'environment', 'setting', 'place']);
  const locationLabel = typeof item.location === 'string' ? item.location : pick(item.location, ['name', 'label']) ?? pick(item, ['locationName', 'location_name']);
  let outdoor = outdoorFrom(locationText ?? (typeof item.location === 'string' ? item.location : null));
  if (outdoor === null && (kind === 'gym' || kind === 'home')) outdoor = false;
  return {
    id: String(id),
    name: pick(item, ['name', 'title']) || 'Program latihan',
    description: pick(item, ['description', 'subtitle']),
    kind,
    outdoor,
    scheduledAt: isoFrom(pick(item, ['scheduledAt', 'scheduled_at', 'startAt', 'start_at', 'nextSessionAt', 'next_session_at', 'date'])),
    targetDistanceMeters: distanceMetersFrom(item),
    locationLabel: locationLabel || null,
    coordinate: coordinateFrom(item),
  };
}

/** Program lari luar ruangan dinilai risikonya; gym, home, dan lari dalam ruangan diberi keterangan. */
export function programsFrom(body) {
  return listFrom(body, 'programs').map(programFrom).filter(Boolean).map(program => ({
    ...program,
    assessable: program.kind === 'run' && program.outdoor !== false,
    indoorNote: program.kind === 'run' && program.outdoor !== false ? null : 'Latihan dalam ruangan. Risiko jalan tidak dinilai.',
  })).sort((a, b) => (a.scheduledAt || '9999').localeCompare(b.scheduledAt || '9999'));
}

/** Sesi latihan yang sudah dilakukan. PERLU DICEK: semua field sesi. */
export function runningSessionFrom(item) {
  if (!item || typeof item !== 'object') return null;
  const kind = kindFrom(pick(item, ['type', 'category', 'kind', 'activity', 'activityType']));
  return {
    id: String(pick(item, ['id', '_id']) ?? ''),
    kind,
    performedAt: isoFrom(pick(item, ['completedAt', 'completed_at', 'performedAt', 'performed_at', 'startedAt', 'started_at', 'date'])),
    distanceMeters: distanceMetersFrom(item),
    durationSeconds: durationSecondsFrom(item),
  };
}

/** Jarak rata-rata dan pace dari maksimal RECENT_RUNS sesi lari terakhir yang lengkap datanya. */
export function runningStats(body, limit = RECENT_RUNS) {
  const runs = listFrom(body, 'sessions').map(runningSessionFrom)
    .filter(run => run && run.kind === 'run' && run.distanceMeters > 0 && run.durationSeconds > 0)
    .sort((a, b) => (b.performedAt || '').localeCompare(a.performedAt || ''))
    .slice(0, limit);
  if (!runs.length) return null;
  const distance = runs.reduce((sum, run) => sum + run.distanceMeters, 0);
  const duration = runs.reduce((sum, run) => sum + run.durationSeconds, 0);
  return {
    runs: runs.length,
    averageDistanceMeters: Math.round(distance / runs.length),
    paceMinutesPerKm: Math.round((duration / 60 / (distance / 1000)) * 100) / 100,
  };
}
