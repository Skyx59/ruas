// Pemetaan respons TrainTracker (https://oktoirghi.stei.fun/api) ke model RUAS.
//
// Sumber: OpenAPI TrainTracker 1.2.0 (https://oktoirghi.stei.fun/api/docs, dicek 9 Desember 2026).
// - POST /auth/login {email, password} -> {user, accessToken, refreshToken, expiresIn (900 detik), tokenType}
// - POST /auth/refresh dan /auth/logout dengan {refreshToken}; refresh token bergilir.
// - GET /partners/outdoor-profile?date=YYYY-MM-DD: Open Host Service yang dibuat TrainTracker untuk
//   RUAS. Isinya jadwal latihan luar ruangan, sesi luar ruangan berikutnya, dan ringkasan lari 30 hari
//   (jarak rata-rata dan pace). Tidak berisi data tubuh atau tidur.
// - Format error {error: {code, message, details}}.
// Skema respons di OpenAPI mereka bertipe bebas; field di bawah mengikuti contoh respons resmi mereka.

export const TRAINTRACKER_ACCESS_TTL_SECONDS = 15 * 60;

const DAY_INDEX = { Minggu: 0, Senin: 1, Selasa: 2, Rabu: 3, Kamis: 4, Jumat: 5, Sabtu: 6 };
const SPORT_LABELS = { running: 'Lari', basketball: 'Basket', futsal: 'Futsal', gym: 'Gym' };

const finite = value => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/** Respons login atau refresh. */
export function tokensFrom(body) {
  const accessToken = body?.accessToken;
  const refreshToken = body?.refreshToken;
  if (typeof accessToken !== 'string' || typeof refreshToken !== 'string') {
    const error = new Error('Respons token TrainTracker tidak dikenali.');
    error.code = 'INVALID_RESPONSE';
    throw error;
  }
  return { accessToken, refreshToken, expiresIn: finite(body.expiresIn) ?? TRAINTRACKER_ACCESS_TTL_SECONDS };
}

/** GET /auth/me. Hanya nama dan email yang dibaca. */
export function accountFrom(body) {
  const user = body?.user || body;
  return { name: user?.name || null, email: user?.email || null };
}

/** Tanggal lokal ponsel (YYYY-MM-DD), dipakai TrainTracker sebagai "hari ini". */
export function localDate(now = new Date()) {
  const pad = value => String(value).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function at(dateText, time) {
  const [year, month, day] = dateText.split('-').map(Number);
  const [hours, minutes] = String(time || '').split(':').map(Number);
  if (![year, month, day, hours, minutes].every(Number.isFinite)) return null;
  return new Date(year, month - 1, day, hours, minutes);
}

/** Kemunculan berikutnya dari hari (nama Indonesia) dan jam lokal, mulai `now`. */
export function nextOccurrence(dayName, startTime, now = new Date()) {
  const target = DAY_INDEX[dayName];
  const [hours, minutes] = String(startTime || '').split(':').map(Number);
  if (target === undefined || !Number.isFinite(hours) || !Number.isFinite(minutes)) return null;
  const date = new Date(now.getFullYear(), now.getMonth(), now.getDate(), hours, minutes);
  let ahead = (target - now.getDay() + 7) % 7;
  if (ahead === 0 && date <= now) ahead = 7;
  date.setDate(date.getDate() + ahead);
  return date;
}

function runningSummary(running) {
  const sessions = finite(running?.sessions);
  const distance = finite(running?.avgDistanceMeters);
  const pace = finite(running?.avgPaceMinPerKm);
  if (!sessions || !distance || !pace) return null;
  return { runs: sessions, periodDays: finite(running.periodDays), averageDistanceMeters: Math.round(distance), paceMinutesPerKm: pace, lastSessionDate: running.lastSessionDate || null };
}

/**
 * GET /partners/outdoor-profile -> jadwal untuk Lari Aman.
 * Hanya sesi lari yang dinilai risikonya; olahraga luar ruangan lain diberi keterangan.
 */
export function outdoorProfileFrom(body, now = new Date()) {
  if (!body || typeof body !== 'object' || !Array.isArray(body.schedule)) {
    const error = new Error('Respons jadwal TrainTracker tidak dikenali.');
    error.code = 'INVALID_RESPONSE';
    throw error;
  }
  const next = body.nextOutdoorSession;
  const nextAt = next?.date && next.startTime ? at(next.date, next.startTime) : null;
  const programs = body.schedule.map((item, index) => {
    const scheduled = nextAt && next.day === item.day && next.startTime === item.startTime ? nextAt : nextOccurrence(item.day, item.startTime, now);
    const running = item.sport === 'running';
    return {
      id: `${item.day}-${item.startTime}-${index}`,
      name: item.title || 'Latihan',
      description: body.program?.title || null,
      sport: item.sport || null,
      sportLabel: SPORT_LABELS[item.sport] || item.sport || 'Latihan',
      scheduledAt: scheduled ? scheduled.toISOString() : null,
      durationMinutes: finite(item.durationMin),
      targetDistanceMeters: null,
      locationLabel: null,
      coordinate: null,
      assessable: running,
      indoorNote: running ? null : 'Bukan sesi lari. Lari Aman hanya menilai risiko jalan untuk jadwal lari.',
    };
  }).sort((a, b) => (a.scheduledAt || '9999').localeCompare(b.scheduledAt || '9999'));
  return {
    programTitle: body.program?.title || null,
    programs,
    stats: runningSummary(body.running),
    generatedAt: body.generatedAt || null,
  };
}
