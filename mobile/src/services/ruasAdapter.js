import { isCoordinate } from '../utils/validation';
import { ApiError } from './createApiClient';
import { apiBaseUrls } from './config';

// Pemetaan istilah API RUAS v1.0.0 ke Bahasa Indonesia. Mobile hanya menampilkan;
// ETA, risiko, status kejadian, dan tingkat pelapor selalu berasal dari server.
export const incidentTypes = [
  { value: 'flood', label: 'Banjir', filter: 'Banjir' },
  { value: 'traffic', label: 'Kemacetan', filter: 'Macet' },
  { value: 'obstacle', label: 'Hambatan', filter: 'Hambatan' },
];
export const severityLevels = [
  { value: 'low', label: 'Ringan', tone: 'low', hint: 'Masih bisa dilewati dengan hati-hati.' },
  { value: 'medium', label: 'Sedang', tone: 'medium', hint: 'Sebagian lajur tertutup, kendaraan masih lewat.' },
  { value: 'high', label: 'Berat', tone: 'high', hint: 'Jalan tidak bisa dilewati sama sekali.' },
];
export const incidentStatus = {
  // Warna menandai kepastian dan masih-tidaknya bahaya. Hijau tidak dipakai: di RUAS hijau berarti aman.
  // Selesai (abu) dan Kedaluwarsa (abu kecokelatan) sama-sama tidak aktif, tetapi dibedakan warnanya.
  unconfirmed: { label: 'Belum terkonfirmasi', tone: 'neutral' },
  confirmed: { label: 'Terkonfirmasi', tone: 'primary' },
  verified: { label: 'Terverifikasi', tone: 'primarySolid' },
  disputed: { label: 'Diperdebatkan', tone: 'warning' },
  resolved: { label: 'Selesai', tone: 'success' },
  expired: { label: 'Kedaluwarsa', tone: 'aged' },
};
export const ACTIVE_STATUSES = ['unconfirmed', 'confirmed', 'verified', 'disputed'];
export const tierLabels = { baru: 'Baru', tersertifikasi: 'Tersertifikasi', terpercaya: 'Terpercaya' };
/** Warna tingkat pelapor, sama di semua layar: Baru abu, Tersertifikasi biru, Terpercaya hijau. */
export const tierTones = { baru: 'muted', tersertifikasi: 'primary', terpercaya: 'success' };
export const riskTones = { Rendah: 'success', Sedang: 'warning', Tinggi: 'danger' };
export const modeLabels = { driving: 'Kendaraan', foot: 'Jalan kaki' };
export const preferenceLabels = { fastest: 'Tercepat', balanced: 'Seimbang', safest: 'Teraman' };
export const planLabels = { gratis: 'Gratis', plus: 'Plus' };
export const transactionLabels = { pending: 'Menunggu pembayaran', paid: 'Lunas', failed: 'Gagal', expired: 'Kedaluwarsa' };
export const apiKeyKinds = { mitra: 'Mitra', bisnis: 'Bisnis', integrasi: 'Integrasi' };

const typeLabel = value => incidentTypes.find(type => type.value === value)?.label || 'Laporan';
const severityLabel = value => severityLevels.find(level => level.value === value)?.label || 'Tidak tercatat';

function invalid(what) {
  return new ApiError(`Respons ${what} dari RUAS tidak valid.`, { service: 'RUAS', code: 'INVALID_RESPONSE' });
}

export function accountFrom(user) {
  if (!user?.id || !user.username) throw invalid('akun');
  return {
    id: user.id, email: user.email || user.username, username: user.username, displayName: user.display_name || null,
    role: user.role, isActive: user.is_active === true,
  };
}

export function certificationFrom(certification = {}) {
  return {
    status: certification.status || 'not_certified',
    guideVersion: certification.guide_version ?? null,
    score: certification.score ?? null,
    completedAt: certification.completed_at ?? null,
    retryAvailableAt: certification.retry_available_at ?? null,
  };
}

export function profileFrom(profile) {
  if (!profile?.account) throw invalid('profil');
  return {
    account: accountFrom(profile.account),
    statistics: {
      reports: profile.statistics?.reports ?? null,
      verified: profile.statistics?.verified ?? null,
      confirmations: profile.statistics?.confirmations ?? null,
    },
    tier: profile.contributor?.tier || 'baru',
    weight: profile.contributor?.weight ?? null,
    certification: certificationFrom(profile.contributor?.certification),
    plan: { code: profile.plan?.code || 'gratis', activeUntil: profile.plan?.active_until ?? null },
  };
}

export function credibilityFrom(value) {
  if (!value?.tier) throw invalid('kredibilitas');
  return {
    tier: value.tier,
    weight: value.weight,
    certification: certificationFrom(value.certification),
    trackRecord: {
      reports: value.track_record?.reports ?? 0,
      supported: value.track_record?.supported ?? 0,
      disputed: value.track_record?.disputed ?? 0,
      disputedRatio: value.track_record?.disputed_ratio ?? 0,
    },
    progress: value.progress ? {
      certified: value.progress.certified === true,
      supportedReports: value.progress.supported_reports,
      supportedRequired: value.progress.supported_required,
      refutedRatio: value.progress.refuted_ratio,
      refutedMax: value.progress.refuted_max,
      nextLevel: value.progress.next_level || null,
    } : null,
    reportQuota: {
      limit: value.report_quota?.limit ?? null,
      remaining: value.report_quota?.remaining ?? null,
      resetsAt: value.report_quota?.resets_at ?? null,
    },
  };
}

/** GET /admin/moderation-queue: kejadian diperdebatkan dan akun berisiko (khusus ADMIN). */
export function moderationQueueFrom(value) {
  if (!Array.isArray(value?.disputed) || !Array.isArray(value?.risky_accounts)) throw invalid('antrean moderasi');
  return {
    disputed: value.disputed.map(incidentFrom),
    riskyAccounts: value.risky_accounts.map(account => ({
      id: account.id, displayName: account.display_name || null, email: account.email || null, isActive: account.is_active === true,
      level: account.level, levelLabel: tierLabels[account.level] || account.level, reports: account.reports,
      supported: account.supported, refuted: account.refuted, refutedRatio: account.refuted_ratio,
    })),
    refutedRatioThreshold: value.refuted_ratio_threshold,
    minReports: value.min_reports,
  };
}

export function incidentFrom(item) {
  if (!item?.id || !isCoordinate(item)) throw invalid('kejadian');
  return {
    id: item.id,
    type: item.incident_type,
    typeLabel: typeLabel(item.incident_type),
    severity: item.severity,
    severityLabel: severityLabel(item.severity),
    coordinate: { latitude: item.latitude, longitude: item.longitude },
    locationLabel: item.location_label || null,
    status: item.status,
    statusLabel: incidentStatus[item.status]?.label || item.status,
    statusTone: incidentStatus[item.status]?.tone || 'primary',
    active: ACTIVE_STATUSES.includes(item.status),
    reportCount: item.report_count,
    ongoingWeight: item.ongoing_weight,
    clearedWeight: item.cleared_weight,
    ongoingAccounts: item.ongoing_accounts,
    clearedAccounts: item.cleared_accounts,
    createdAt: item.created_at,
    lastActivityAt: item.last_activity_at || item.created_at,
    expiresAt: item.expires_at || null,
    distanceMeters: item.distance_meters ?? null,
    canConfirm: item.can_confirm ?? null,
    myConfirmation: item.my_confirmation ?? null,
  };
}

/** Laporan di dalam kejadian. `reporter` hanya terisi untuk ADMIN. */
export function incidentReportFrom(report) {
  return {
    id: report.id,
    createdAt: report.created_at,
    severity: report.severity,
    severityLabel: severityLabel(report.severity),
    description: report.description,
    hasPhoto: report.has_photo === true,
    isMine: report.is_mine === true,
    reporter: report.reporter ? {
      id: report.reporter.id,
      displayName: report.reporter.display_name || null,
      level: report.reporter.level,
      levelLabel: tierLabels[report.reporter.level] || report.reporter.level,
      refutedRatio: report.reporter.refuted_ratio,
    } : null,
  };
}

export function incidentDetailFrom(item) {
  return { ...incidentFrom(item), reports: Array.isArray(item.reports) ? item.reports.map(incidentReportFrom) : [] };
}

export function reportFrom(report) {
  if (!report?.id || !isCoordinate(report)) throw invalid('laporan');
  return {
    id: report.id,
    type: report.incident_type,
    typeLabel: typeLabel(report.incident_type),
    severityLabel: severityLabel(report.severity),
    description: report.description,
    coordinate: { latitude: report.latitude, longitude: report.longitude },
    locationLabel: report.location_label || null,
    createdAt: report.created_at,
    incidentId: report.incident_id || null,
    incidentStatus: report.incident_status || null,
    incidentStatusLabel: incidentStatus[report.incident_status]?.label || null,
    incidentStatusTone: incidentStatus[report.incident_status]?.tone || 'muted',
  };
}

const toLatLng = point => ({ latitude: point[1], longitude: point[0] });

function routeOptionFrom(route, index) {
  return {
    id: `rute-${index}`,
    name: `Rute ${String.fromCharCode(65 + index)}`,
    etaSeconds: route.eta_seconds,
    distanceMeters: route.distance_meters,
    arrivalAt: route.arrival_at,
    riskScore: route.risk_score,
    riskLevel: route.risk_level,
    riskTone: riskTones[route.risk_level] || 'primary',
    incidentRisk: route.incident_risk,
    weatherRisk: route.weather_risk,
    reasons: route.reasons || [],
    hazards: route.hazards || [],
    passesClosure: route.passes_closure === true,
    avoidsHazards: route.avoids_hazards === true,
    geometry: (route.geometry || []).map(toLatLng).filter(isCoordinate),
  };
}

export function freshnessFrom(value = {}) {
  return {
    incidents: value.incidents_evaluated_at || null,
    weather: value.weather_fetched_at || null,
    floods: value.floods_fetched_at || null,
  };
}

export function routeEvaluationFrom(value) {
  if (!Array.isArray(value?.routes)) throw invalid('rekomendasi rute');
  const routes = value.routes.map(routeOptionFrom);
  // Penanda untuk membandingkan alternatif: tercepat dan paling aman (hanya bila ada lebih dari satu rute).
  if (routes.length > 1) {
    const fastest = Math.min(...routes.map(route => route.etaSeconds));
    const safest = Math.min(...routes.map(route => route.riskScore));
    routes.forEach(route => {
      route.fastest = route.etaSeconds === fastest;
      route.safest = route.riskScore === safest && routes.some(other => other.riskScore > safest);
    });
  }
  return {
    mode: value.mode,
    preference: value.preference,
    departAt: value.depart_at,
    avoidedClosures: value.avoided_closures || 0,
    routes,
    departureSuggestions: value.departure_suggestions ? value.departure_suggestions.map(item => ({
      departAt: item.depart_at, arrivalAt: item.arrival_at, riskScore: item.risk_score, riskLevel: item.risk_level, riskTone: riskTones[item.risk_level],
    })) : null,
    departureNote: value.departure_note || null,
    dataUpdatedAt: freshnessFrom(value.data_updated_at),
  };
}

export function weatherFrom(value) {
  if (!value?.at) throw invalid('cuaca');
  return {
    at: value.at,
    temperature: value.temperature_c,
    precipitationMm: value.precipitation_mm,
    precipitationProbability: value.precipitation_probability,
    weatherCode: value.weather_code,
    windSpeed: value.wind_speed_kmh,
    source: value.source,
    fetchedAt: value.fetched_at,
    stale: value.stale === true,
  };
}

export function roadRiskFrom(value) {
  return {
    at: value.at,
    radiusMeters: value.radius_meters,
    riskScore: value.risk_score,
    riskLevel: value.risk_level,
    riskTone: riskTones[value.risk_level] || 'primary',
    reasons: value.reasons || [],
    hazards: value.hazards || [],
    dataUpdatedAt: freshnessFrom(value.data_updated_at),
  };
}

export function runningAssessmentFrom(value) {
  if (!value?.area) throw invalid('penilaian lari');
  return {
    startAt: value.start_at,
    durationMinutes: value.duration_minutes,
    radiusMeters: value.radius_meters,
    area: roadRiskFrom(value.area),
    betterHours: (value.better_hours || []).map(item => ({ startAt: item.start_at, riskScore: item.risk_score, riskLevel: item.risk_level, riskTone: riskTones[item.risk_level] })),
    loopRoute: value.loop_route ? routeOptionFrom(value.loop_route, 0) : null,
    loopRouteNote: value.loop_route_note || null,
  };
}

function pointFrom(point) {
  return { label: point.label || 'Titik tersimpan', coordinate: { latitude: point.latitude, longitude: point.longitude } };
}

export function savedRouteFrom(value) {
  return {
    id: value.id, name: value.name, origin: pointFrom(value.origin), destination: pointFrom(value.destination),
    mode: value.mode || 'driving', preference: value.preference || 'balanced', createdAt: value.created_at,
  };
}

export function planFrom(value) {
  return { code: value.code, name: value.name, price: value.price, currency: value.currency, periodDays: value.period_days, savedRouteLimit: value.saved_route_limit, features: value.features || [] };
}

export function checkoutFrom(value) {
  if (!value?.transaction_id || !value.qr_payload) throw invalid('checkout');
  return {
    transactionId: value.transaction_id, plan: value.plan, amount: value.amount, currency: value.currency,
    provider: value.provider, qrPayload: value.qr_payload, status: value.status, createdAt: value.created_at, expiresAt: value.expires_at,
  };
}

export function subscriptionFrom(value) {
  const latest = value?.latest_transaction;
  return {
    plan: value?.plan || 'gratis',
    activeUntil: value?.active_until ?? null,
    latestTransaction: latest ? { id: latest.id, status: latest.status, amount: latest.amount, expiresAt: latest.expires_at, paidAt: latest.paid_at } : null,
  };
}

export function apiClientFrom(value) {
  return {
    id: value.id, name: value.name, kind: value.kind, keyPrefix: value.key_prefix, scopes: value.scopes || [],
    dailyQuota: value.daily_quota, requestsToday: value.requests_today, totalRequests: value.total_requests,
    lastUsedAt: value.last_used_at, createdAt: value.created_at, revokedAt: value.revoked_at, apiKey: value.api_key || null,
  };
}

const point = value => ({ latitude: value.coordinate.latitude, longitude: value.coordinate.longitude, label: value.label?.trim().slice(0, 200) || null });

/** Body multipart/form-data dengan satu file JPEG, tanpa bergantung pada implementasi FormData. */
export function multipartJpeg(field, filename, bytes, boundary = `ruas-${Date.now().toString(16)}${Math.random().toString(16).slice(2, 10)}`) {
  const encoder = new TextEncoder();
  const head = encoder.encode(`--${boundary}\r\nContent-Disposition: form-data; name="${field}"; filename="${filename}"\r\nContent-Type: image/jpeg\r\n\r\n`);
  const tail = encoder.encode(`\r\n--${boundary}--\r\n`);
  const body = new Uint8Array(head.length + bytes.length + tail.length);
  body.set(head, 0);
  body.set(bytes, head.length);
  body.set(tail, head.length + bytes.length);
  return { body, contentType: `multipart/form-data; boundary=${boundary}` };
}

/** Mengganti pesan umum dengan pesan khusus operasi, berdasarkan status HTTP. */
export const ADMIN_MODERATES_ONLY = 'Akun admin khusus moderasi. Gunakan akun pengguna untuk fitur ini.';
const isAdminRefusal = error => /moderation only/i.test(error?.serverMessage || '');

/**
 * Pesan Indonesia untuk penolakan 422 pada `position`. "Terlalu jauh" hanya bila server menyebut
 * jaraknya; server yang belum mengenal `position` (versi sebelum aturan saksi) dijelaskan apa adanya.
 */
function witnessMessage(error) {
  const issue = (error?.issues || []).find(item => Array.isArray(item.field) && item.field[1] === 'position');
  if (!issue) return 'Data yang dikirim belum valid. Periksa kembali isian Anda.';
  const text = String(issue.message || '');
  if (/extra inputs/i.test(text)) return 'Server RUAS belum diperbarui ke versi yang memeriksa lokasi pelapor, jadi laporan dan konfirmasi belum bisa dikirim.';
  if (issue.field[2] === 'accuracy_meters') return 'Akurasi GPS terlalu rendah. Pindah ke tempat terbuka lalu coba lagi.';
  const match = text.match(/You are (\d+) m .*within (\d+) m/i);
  return match
    ? `Anda berjarak ${match[1]} m dari titik kejadian. Laporan dan konfirmasi hanya diterima dalam ${match[2]} m.`
    : 'Posisi GPS tidak valid. Coba lagi.';
}

const toPosition = position => ({ latitude: position.coordinate.latitude, longitude: position.coordinate.longitude, accuracy_meters: position.accuracy });
const placeFrom = place => ({ label: place.label, coordinate: { latitude: place.latitude, longitude: place.longitude }, source: 'search' });

async function explain(promise, messages) {
  try {
    return await promise;
  } catch (error) {
    const message = error?.status && messages[error.status];
    if (message) error.message = typeof message === 'function' ? message(error) : message;
    throw error;
  }
}

/**
 * API RUAS v1.0.0. `client` dari createApiClient; `session` dari createAuthSession.
 * Request bertoken memakai session.authorized sehingga 401 memicu satu refresh bersama.
 */
export function createRuasApi({ client, session }) {
  const authed = (path, options = {}) => session.authorized(token => client.request(path, { ...options, headers: { ...options.headers, Authorization: `Bearer ${token}` } }));
  // Endpoint publik yang memberi data tambahan bila ada token (misalnya can_confirm).
  async function optional(path, options = {}) {
    if (await session.hasSession()) {
      try { return await authed(path, options); } catch (error) { if (error?.status !== 401) throw error; }
    }
    return client.request(path, options);
  }
  async function storeTokens(pair) {
    if (!pair?.access_token || !pair.refresh_token) throw invalid('token');
    await session.setTokens({ accessToken: pair.access_token, expiresIn: pair.expires_in, refreshToken: pair.refresh_token });
  }

  const api = {
    // --- Identity and Access -----------------------------------------------------------
    async login({ email, password }) {
      const pair = await explain(client.request('/auth/token', { method: 'POST', form: { grant_type: 'password', username: email.trim(), password } }), {
        401: 'Email atau password salah.',
        403: 'Akun ini sedang diblokir. Hubungi admin RUAS.',
        429: error => `Terlalu banyak percobaan masuk. Coba lagi ${error.retryAfter ? `dalam ${Math.ceil(error.retryAfter / 60)} menit` : 'nanti'}.`,
      });
      await storeTokens(pair);
      return api.me();
    },
    async register({ email, password, displayName }) {
      await explain(client.request('/auth/register', { method: 'POST', json: { email: email.trim(), password, display_name: displayName.trim() } }), {
        409: 'Email ini sudah terdaftar. Silakan masuk.',
        422: 'Periksa nama (1 sampai 50 karakter), email, dan password (12 sampai 128 karakter).',
        429: 'Terlalu banyak pendaftaran dari jaringan ini. Coba lagi nanti.',
      });
      return api.login({ email, password });
    },
    async restore() {
      if (!(await session.hasSession())) return null;
      try { return await api.me(); } catch (error) { if (error?.status === 401) return null; throw error; }
    },
    async logout() {
      const refreshToken = await session.currentRefreshToken();
      try {
        if (refreshToken) await client.request('/auth/logout', { method: 'POST', json: { refresh_token: refreshToken } });
      } finally {
        await session.clear();
      }
    },
    me: async () => accountFrom(await authed('/auth/me')),
    async updateDisplayName(displayName) {
      return accountFrom(await explain(authed('/auth/me', { method: 'PATCH', json: { display_name: displayName.trim() } }), { 422: 'Nama akun 1 sampai 50 karakter.' }));
    },
    /** Setelah berhasil, server mencabut semua refresh token; sesi di perangkat ini ikut dihapus. */
    async changePassword({ currentPassword, newPassword }) {
      await explain(authed('/auth/me/password', { method: 'POST', json: { current_password: currentPassword, new_password: newPassword } }), {
        403: 'Password saat ini salah.',
        422: 'Password baru 12 sampai 128 karakter dan harus berbeda dari password saat ini.',
        429: error => `Terlalu banyak percobaan. Coba lagi ${error.retryAfter ? `dalam ${Math.ceil(error.retryAfter / 60)} menit` : 'nanti'}.`,
      });
      await session.clear();
    },
    profile: async () => profileFrom(await authed('/auth/me/profile')),

    // --- Road Condition -------------------------------------------------------------------
    async listIncidents({ coordinate, radius, type, statuses = ACTIVE_STATUSES, limit = 100 } = {}) {
      const page = await optional('/incidents', { query: { lat: coordinate?.latitude, lon: coordinate?.longitude, radius: coordinate ? radius : undefined, type, status: statuses, limit } });
      if (!Array.isArray(page?.items)) throw invalid('daftar kejadian');
      return page.items.map(incidentFrom);
    },
    getIncident: async id => incidentDetailFrom(await explain(optional(`/incidents/${encodeURIComponent(id)}`), { 404: 'Kejadian tidak ditemukan atau sudah dihapus.' })),
    async witnessRules() {
      const rules = await client.request('/road-reports/rules');
      if (!Number.isFinite(rules?.radius_meters)) throw invalid('aturan lokasi pelapor');
      return { radiusMeters: rules.radius_meters, maxAccuracyMeters: rules.max_accuracy_meters, maxAgeSeconds: rules.max_age_seconds };
    },
    /** `position` dari getWitnessPosition: posisi GPS pengirim, hanya diperiksa server. */
    async confirmIncident(id, state, position) {
      if (!['ongoing', 'cleared'].includes(state)) throw new Error('Pilihan konfirmasi tidak valid.');
      if (!isCoordinate(position?.coordinate)) throw new Error('Posisi GPS Anda diperlukan untuk mengonfirmasi.');
      return incidentFrom(await explain(authed(`/incidents/${encodeURIComponent(id)}/confirmations`, { method: 'POST', json: { state, position: toPosition(position) } }), {
        403: error => (isAdminRefusal(error) ? ADMIN_MODERATES_ONLY : 'Anda ikut melaporkan kejadian ini, jadi tidak bisa mengonfirmasinya.'),
        422: witnessMessage,
        409: 'Kejadian ini sudah tidak aktif.',
        429: 'Batas konfirmasi per jam tercapai. Coba lagi nanti.',
      }));
    },
    async createReport({ location, type, severity, description, position }) {
      if (!isCoordinate(location?.coordinate)) throw new Error('Pilih lokasi kejadian di peta.');
      if (!isCoordinate(position?.coordinate)) throw new Error('Posisi GPS Anda diperlukan untuk melapor.');
      const created = await explain(authed('/road-reports', {
        method: 'POST',
        json: {
          latitude: location.coordinate.latitude, longitude: location.coordinate.longitude,
          location_label: location.label?.trim().slice(0, 200) || null, description: description.trim(), incident_type: type, severity,
          position: toPosition(position),
        },
      }), {
        429: error => `Kuota laporan jam ini habis. Coba lagi ${error.retryAfter ? `dalam ${Math.ceil(error.retryAfter / 60)} menit` : 'nanti'}.`,
        403: error => (isAdminRefusal(error) ? ADMIN_MODERATES_ONLY : 'Akun Anda tidak dapat mengirim laporan saat ini.'),
        422: witnessMessage,
      });
      return reportFrom(created);
    },
    /** Foto laporan (P2): satu JPG terkompres (≤ 500 KB), hanya oleh pelapornya. */
    async uploadReportPhoto(reportId, photo, readFile = uri => fetch(uri).then(response => response.arrayBuffer())) {
      // Expo SDK 58 memakai expo/fetch sebagai fetch global, yang tidak mendukung lampiran gaya React Native
      // ({ uri, name, type }) di FormData: request gagal sebelum terkirim. Body multipart disusun sendiri.
      const { body, contentType } = multipartJpeg('photo', 'laporan.jpg', new Uint8Array(await readFile(photo.uri)));
      return explain(authed(`/road-reports/${encodeURIComponent(reportId)}/photo`, { method: 'POST', binary: body, headers: { 'Content-Type': contentType }, timeoutMs: 30000 }), {
        403: 'Hanya pelapor yang bisa menambahkan foto ke laporan ini.',
        409: 'Kejadian ini sudah tidak aktif, jadi foto tidak bisa ditambahkan.',
        413: 'Foto lebih dari 500 KB. Pilih foto lain.',
        415: 'Foto harus berformat JPG.',
        507: 'Penyimpanan foto RUAS sedang penuh. Laporan tetap tercatat tanpa foto.',
      });
    },
    reportPhotoUrl: reportId => `${apiBaseUrls.ruas}/road-reports/${encodeURIComponent(reportId)}/photo`,
    async myReports({ limit = 50 } = {}) {
      const page = await authed('/road-reports/mine', { query: { limit } });
      if (!Array.isArray(page?.items)) throw invalid('riwayat laporan');
      return page.items.map(reportFrom);
    },

    // --- Credibility ----------------------------------------------------------------------
    credibility: async () => credibilityFrom(await authed('/credibility/me')),
    async guide() {
      const guide = await client.request('/credibility/guide');
      if (!guide?.version || !guide.pdf_url) throw invalid('panduan');
      return { version: guide.version, pdfUrl: guide.pdf_url };
    },

    // --- Environmental Data ---------------------------------------------------------------
    weather: async (coordinate, at) => weatherFrom(await client.request('/environment/weather', { query: { lat: coordinate.latitude, lon: coordinate.longitude, at } })),

    // --- Route Recommendation -------------------------------------------------------------
    async searchPlaces(query, near) {
      const places = await authed('/places/search', { query: { q: query.trim(), lat: near?.latitude, lon: near?.longitude } });
      return (places || []).map(placeFrom);
    },
    /** Saran saat mengetik (minimal 3 huruf). `signal` membatalkan permintaan yang sudah usang. */
    async autocompletePlaces(query, near, signal) {
      const places = await authed('/places/autocomplete', { query: { q: query.trim(), lat: near?.latitude, lon: near?.longitude }, signal });
      return (places || []).map(placeFrom);
    },
    async evaluateRoutes({ origin, destination, mode, preference, departAt }) {
      const request = { origin: point(origin), destination: point(destination), mode, preference, depart_at: departAt || null };
      return routeEvaluationFrom(await explain(optional('/routes/evaluate', { method: 'POST', json: request, timeoutMs: 30000 }), {
        403: error => error.serverMessage || 'Fitur ini memerlukan paket Plus.',
        404: 'Tidak ada rute yang ditemukan di antara dua titik ini.',
        503: 'Layanan rute sedang tidak merespons. Peta dan laporan warga tetap bisa dipakai.',
      }));
    },
    async savedRoutes() {
      const list = await authed('/saved-routes');
      return { items: (list?.items || []).map(savedRouteFrom), limit: list?.limit ?? null };
    },
    async saveRoute({ name, origin, destination, mode, preference }) {
      return savedRouteFrom(await explain(authed('/saved-routes', { method: 'POST', json: { name: name.trim().slice(0, 60), origin: point(origin), destination: point(destination), mode, preference } }), {
        403: error => (isAdminRefusal(error) ? ADMIN_MODERATES_ONLY : 'Batas rute tersimpan untuk paket Anda sudah tercapai. Hapus rute lama atau gunakan RUAS Plus.'),
      }));
    },
    deleteSavedRoute: id => authed(`/saved-routes/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    async alerts() {
      const list = await explain(authed('/alerts', { timeoutMs: 30000 }), { 403: 'Peringatan rute tersedia di paket Plus.' });
      return (list?.items || []).map(item => ({ savedRouteId: item.saved_route_id, name: item.name, riskLevel: item.risk_level, riskTone: riskTones[item.risk_level], riskScore: item.risk_score, reasons: item.reasons || [], evaluatedAt: item.evaluated_at }));
    },
    async assessRunning({ coordinate, startAt, averageDistanceMeters, paceMinutesPerKm }) {
      return runningAssessmentFrom(await explain(authed('/running/assess', {
        method: 'POST', timeoutMs: 30000,
        json: { latitude: coordinate.latitude, longitude: coordinate.longitude, start_at: startAt, average_distance_meters: averageDistanceMeters, pace_minutes_per_km: paceMinutesPerKm },
      }), { 503: 'Layanan cuaca atau rute sedang tidak merespons. Coba lagi nanti.' }));
    },

    // --- Subscription and Billing ---------------------------------------------------------
    plans: async () => ((await client.request('/plans')) || []).map(planFrom),
    subscription: async () => subscriptionFrom(await authed('/subscriptions/me')),
    checkout: async () => checkoutFrom(await explain(authed('/subscriptions/checkout', { method: 'POST', json: { plan: 'plus' } }), {
      403: error => (isAdminRefusal(error) ? ADMIN_MODERATES_ONLY : 'Akun ini tidak dapat berlangganan Plus.'),
    })),

    // --- Moderasi (ADMIN) -----------------------------------------------------------------
    disputedIncidents: async () => api.listIncidents({ statuses: ['disputed'] }),
    moderationQueue: async () => moderationQueueFrom(await authed('/admin/moderation-queue')),
    async resolveIncident(id, decision, reason) {
      return incidentFrom(await explain(authed(`/incidents/${encodeURIComponent(id)}/resolution`, { method: 'PATCH', json: { decision, reason: reason.trim() } }), {
        403: 'Hanya admin yang tidak ikut melapor atau mengonfirmasi kejadian ini yang dapat memutuskannya.',
        409: 'Kejadian ini sudah tidak diperdebatkan.',
      }));
    },
    async removeSpamReport(reportId, reason) {
      await explain(authed(`/road-reports/${encodeURIComponent(reportId)}/moderation`, { method: 'PATCH', json: { status: 'spam', reason: (reason || '').trim() } }), {
        404: 'Laporan tidak ditemukan.',
        409: 'Laporan ini sudah dihapus sebagai spam.',
      });
    },
    async blockUser(userId, reason) {
      return accountFrom(await explain(authed(`/admin/users/${encodeURIComponent(userId)}/status`, { method: 'PATCH', json: { status: 'blocked', reason: (reason || '').trim() } }), {
        404: 'Akun tidak ditemukan.',
        409: 'Anda tidak dapat memblokir akun Anda sendiri.',
      }));
    },
    apiKeys: async () => ((await authed('/admin/api-keys')) || []).map(apiClientFrom),
    createApiKey: async ({ name, kind, reason }) => apiClientFrom(await authed('/admin/api-keys', { method: 'POST', json: { name: name.trim(), kind, reason: reason.trim() } })),
    revokeApiKey: async (id, reason) => apiClientFrom(await authed(`/admin/api-keys/${encodeURIComponent(id)}`, { method: 'DELETE', json: { reason: reason.trim() } })),
  };
  return api;
}
