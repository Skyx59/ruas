// ApiService: satu pintu ke semua API yang dipakai aplikasi RUAS.
// - ruas: microservice RUAS sendiri (https://antislop.stei.fun/api).
// - integration: layanan integrasi RUAS untuk sertifikasi lewat LumiSeal (kelompok lain).
// - trainTracker: API TrainTracker (kelompok lain), dipanggil langsung dengan token pengguna.
// Layar mengimpor dari sini (atau dari '../services', yang meneruskan modul ini).
import { apiBaseUrls, serviceNames } from './config';
import { createApiClient } from './createApiClient';
import { createAuthSession } from './authSession';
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

// Sesi RUAS disimpan di SecureStore: refresh token bertahan saat aplikasi ditutup, token akses hanya di memori.
export const ruasSession = createAuthSession({
  storageKey: 'ruas.refresh_token',
  onExpired: expired('ruas'),
  async exchange(refreshToken) {
    const pair = await ruasClient.request('/auth/refresh', { method: 'POST', json: { refresh_token: refreshToken } });
    return { accessToken: pair.access_token, expiresIn: pair.expires_in, refreshToken: pair.refresh_token };
  },
});

// Tautan TrainTracker disimpan di SecureStore dan diputus saat pengguna keluar dari RUAS.
export const trainTrackerSession = createAuthSession({
  storageKey: 'traintracker.refresh_token',
  onExpired: expired('trainTracker'),
  exchange: async refreshToken => tokensFrom(await trainTrackerHttp.request('/auth/refresh', { method: 'POST', json: { refreshToken } })),
});

export const ruas = createRuasApi({ client: ruasClient, session: ruasSession });
export const integration = createIntegrationClient({ client: integrationHttp, session: ruasSession });
export const trainTracker = createTrainTrackerClient({ client: trainTrackerHttp, session: trainTrackerSession });

const ApiService = { ruas, integration, trainTracker, onSessionExpired };
export default ApiService;
