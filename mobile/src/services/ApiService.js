// ApiService: satu pintu ke semua API yang dipakai aplikasi RUAS.
// - ruas: microservice RUAS sendiri (https://antislop.stei.fun/api).
// - integration: layanan integrasi RUAS untuk sertifikasi lewat LumiSeal (kelompok lain).
// - trainTracker: API TrainTracker (kelompok lain), dipanggil langsung dengan token pengguna.
// Layar mengimpor dari sini (atau dari '../services', yang meneruskan modul ini).
import { apiBaseUrls, serviceNames } from './config';
import { createApiClient } from './createApiClient';
import { createAuthSession, memoryTokenStore, secureTokenStore } from './authSession';
import { createRuasApi } from './ruasAdapter';
import { createIntegrationClient } from './integrationClient';
import { clearLegacyScheduleCache, createTrainTrackerClient } from './trainTrackerClient';
import { tokensFrom } from './trainTrackerAdapter';

const listeners = new Set();
/** Memberi tahu layar saat sesi berakhir di luar kendali pengguna (refresh token ditolak). */
export function onSessionExpired(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
const expired = service => () => listeners.forEach(listener => listener(service));

const ruasClient = createApiClient(apiBaseUrls.ruas, serviceNames.ruas);
const integrationHttp = createApiClient(apiBaseUrls.integration, serviceNames.integration);
const trainTrackerHttp = createApiClient(apiBaseUrls.trainTracker, serviceNames.trainTracker);

const RUAS_TOKEN_KEY = 'ruas.refresh_token';

// Sesi RUAS tidak disimpan di perangkat: setiap kali aplikasi dibuka, pengguna masuk atau mendaftar lagi.
// Refresh token hanya ada di memori selama aplikasi berjalan (token akses tetap diperbarui otomatis).
export const ruasSession = createAuthSession({
  storageKey: RUAS_TOKEN_KEY,
  store: memoryTokenStore(),
  onExpired: expired('ruas'),
  async exchange(refreshToken) {
    const pair = await ruasClient.request('/auth/refresh', { method: 'POST', json: { refresh_token: refreshToken } });
    return { accessToken: pair.access_token, expiresIn: pair.expires_in, refreshToken: pair.refresh_token };
  },
});

const TRAINTRACKER_TOKEN_KEY = 'traintracker.refresh_token';

// Tautan TrainTracker juga hanya di memori: hilang saat aplikasi ditutup dan diputus saat keluar dari RUAS.
export const trainTrackerSession = createAuthSession({
  storageKey: TRAINTRACKER_TOKEN_KEY,
  store: memoryTokenStore(),
  onExpired: expired('trainTracker'),
  exchange: async refreshToken => tokensFrom(await trainTrackerHttp.request('/auth/refresh', { method: 'POST', json: { refreshToken } })),
});

export const ruas = createRuasApi({ client: ruasClient, session: ruasSession });

/** Mencabut token lama di server (bila terjangkau) lalu menghapusnya dari SecureStore. */
async function discardStoredToken(key, revoke) {
  let token = null;
  try { token = await secureTokenStore.get(key); } catch { return; }
  if (!token) return;
  try { await revoke(token); } catch { /* tetap dihapus dari perangkat */ }
  try { await secureTokenStore.remove(key); } catch { /* SecureStore tidak tersedia */ }
}

/**
 * Versi sebelumnya menyimpan refresh token RUAS dan TrainTracker serta jadwal TrainTracker di perangkat.
 * Semuanya dicabut dan dihapus saat aplikasi dibuka, supaya tidak ada sesi lama yang tertinggal.
 */
export async function discardStoredSessions() {
  await Promise.all([
    discardStoredToken(RUAS_TOKEN_KEY, token => ruasClient.request('/auth/logout', { method: 'POST', json: { refresh_token: token } })),
    discardStoredToken(TRAINTRACKER_TOKEN_KEY, token => trainTrackerHttp.request('/auth/logout', { method: 'POST', json: { refreshToken: token } })),
    clearLegacyScheduleCache(),
  ]);
}
export const integration = createIntegrationClient({ client: integrationHttp, session: ruasSession });
export const trainTracker = createTrainTrackerClient({ client: trainTrackerHttp, session: trainTrackerSession });

const ApiService = { ruas, integration, trainTracker, onSessionExpired, discardStoredSessions };
export default ApiService;
