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
import { createTrainTrackerClient } from './trainTrackerClient';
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

export const trainTrackerSession = createAuthSession({
  storageKey: 'traintracker.refresh_token',
  onExpired: expired('trainTracker'),
  exchange: async refreshToken => tokensFrom(await trainTrackerHttp.request('/auth/refresh', { method: 'POST', json: { refreshToken } })),
});

export const ruas = createRuasApi({ client: ruasClient, session: ruasSession });

/**
 * Versi sebelumnya menyimpan refresh token RUAS di SecureStore. Token lama itu dicabut di server (bila
 * terjangkau) lalu dihapus dari perangkat, supaya sesi lama tidak tertinggal.
 */
export async function discardStoredRuasSession() {
  let token = null;
  try { token = await secureTokenStore.get(RUAS_TOKEN_KEY); } catch { return; }
  if (!token) return;
  try { await ruasClient.request('/auth/logout', { method: 'POST', json: { refresh_token: token } }); } catch { /* tetap dihapus dari perangkat */ }
  try { await secureTokenStore.remove(RUAS_TOKEN_KEY); } catch { /* SecureStore tidak tersedia */ }
}
export const integration = createIntegrationClient({ client: integrationHttp, session: ruasSession });
export const trainTracker = createTrainTrackerClient({ client: trainTrackerHttp, session: trainTrackerSession });

const ApiService = { ruas, integration, trainTracker, onSessionExpired, discardStoredRuasSession };
export default ApiService;
