import AsyncStorage from '@react-native-async-storage/async-storage';
import { isUnavailable } from './createApiClient';
import { accountFrom, localDate, outdoorProfileFrom, tokensFrom } from './trainTrackerAdapter';

// TrainTracker dipanggil langsung dari ponsel dengan token milik pengguna. Token dan jadwal hanya
// disimpan di memori selama aplikasi berjalan, tidak pernah di perangkat, dan tidak pernah dikirim ke RUAS.

const LEGACY_CACHE_KEY = 'traintracker.schedule.v2';

/** Jadwal terakhir di memori, dipakai bila TrainTracker sementara tidak bisa dihubungi. */
export function memoryScheduleCache() {
  let value = null;
  return {
    read: async () => value,
    write: async next => { value = next; },
    clear: async () => { value = null; },
  };
}
export const scheduleCache = memoryScheduleCache();

/** Versi sebelumnya menyimpan jadwal di AsyncStorage; dihapus saat aplikasi dibuka. */
export const clearLegacyScheduleCache = () => AsyncStorage.removeItem(LEGACY_CACHE_KEY).catch(() => {});

export function createTrainTrackerClient({ client, session, cache = scheduleCache, now = () => new Date() }) {
  const authed = (path, options = {}) => session.authorized(token => client.request(path, { ...options, headers: { Authorization: `Bearer ${token}` } }));

  return {
    configured: client.configured,
    isLinked: () => session.hasSession(),
    async link({ email, password }) {
      let body;
      try {
        body = await client.request('/auth/login', { method: 'POST', json: { email: email.trim(), password } });
      } catch (error) {
        if (error?.status === 401) error.message = 'Email atau password TrainTracker salah.';
        if (error?.status === 429) error.message = `Batas masuk TrainTracker (10 kali per 15 menit) tercapai. Coba lagi ${error.retryAfter ? `dalam ${Math.ceil(error.retryAfter / 60)} menit` : 'sekitar 15 menit lagi'}.`;
        throw error;
      }
      await session.setTokens(tokensFrom(body));
      await cache.clear();
    },
    async unlink() {
      const refreshToken = await session.currentRefreshToken();
      try {
        if (refreshToken) await client.request('/auth/logout', { method: 'POST', json: { refreshToken } });
      } catch {
        // Token tetap dihapus dari perangkat walau TrainTracker tidak bisa dihubungi.
      } finally {
        await session.clear();
        await cache.clear();
      }
    },
    account: async () => accountFrom(await authed('/auth/me')),
    /**
     * Jadwal latihan luar ruangan dan ringkasan lari 30 hari dari Open Host Service TrainTracker
     * untuk RUAS. Bila TrainTracker tidak bisa dihubungi, jadwal dari cache terakhir dikembalikan
     * dengan `fromCache: true` dan waktu pengambilannya.
     */
    async schedule() {
      try {
        const today = now();
        const body = await authed('/partners/outdoor-profile', { query: { date: localDate(today) } });
        const value = { ...outdoorProfileFrom(body, today), fetchedAt: today.toISOString() };
        await cache.write(value);
        return { ...value, fromCache: false };
      } catch (error) {
        if (!isUnavailable(error)) throw error;
        const cached = await cache.read();
        if (!cached) throw error;
        return { ...cached, fromCache: true, error };
      }
    },
  };
}
