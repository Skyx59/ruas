import * as SecureStore from 'expo-secure-store';

/** Penyimpanan token di Keychain/Keystore perangkat (expo-secure-store). */
export const secureTokenStore = {
  get: key => SecureStore.getItemAsync(key),
  set: (key, value) => SecureStore.setItemAsync(key, value),
  remove: key => SecureStore.deleteItemAsync(key),
};

/** Penyimpanan token di memori saja: hilang saat aplikasi ditutup, sehingga pengguna selalu masuk ulang. */
export function memoryTokenStore() {
  const values = new Map();
  return {
    get: async key => values.get(key) ?? null,
    set: async (key, value) => { values.set(key, value); },
    remove: async key => { values.delete(key); },
  };
}

/** Menjalankan satu proses untuk banyak pemanggil sekaligus; pemanggil berikutnya menunggu hasil yang sama. */
export function singleFlight(task) {
  let running = null;
  return (...args) => {
    if (!running) running = Promise.resolve().then(() => task(...args)).finally(() => { running = null; });
    return running;
  };
}

const ACCESS_MARGIN_MS = 30_000;

/**
 * Sesi token akses + refresh token bergilir.
 *
 * - Refresh token hanya disimpan di SecureStore; token akses hanya di memori.
 * - Refresh selalu satu proses dalam satu waktu. Kedua layanan (RUAS dan TrainTracker) mencabut
 *   semua sesi bila refresh token lama dipakai ulang, jadi dua refresh paralel akan mengeluarkan pengguna.
 * - Respons 401 memicu satu kali refresh lalu request diulang sekali.
 * - Refresh yang ditolak (401) menghapus sesi. Gangguan jaringan tidak menghapus sesi.
 *
 * `exchange(refreshToken)` mengembalikan { accessToken, expiresIn (detik), refreshToken }.
 */
export function createAuthSession({ storageKey, exchange, store = secureTokenStore, onExpired, now = () => Date.now() }) {
  let accessToken = null;
  let accessExpiresAt = 0;
  let refreshToken = null;
  let loaded = false;

  async function load() {
    if (!loaded) {
      refreshToken = (await store.get(storageKey)) || null;
      loaded = true;
    }
    return refreshToken;
  }

  async function setTokens(tokens) {
    if (!tokens?.accessToken || !tokens?.refreshToken) throw new Error('Token sesi tidak lengkap.');
    await store.set(storageKey, tokens.refreshToken);
    refreshToken = tokens.refreshToken;
    loaded = true;
    accessToken = tokens.accessToken;
    accessExpiresAt = Number.isFinite(tokens.expiresIn) ? now() + tokens.expiresIn * 1000 : 0;
  }

  async function clear() {
    accessToken = null;
    accessExpiresAt = 0;
    refreshToken = null;
    loaded = true;
    await store.remove(storageKey);
  }

  const runRefresh = singleFlight(async () => {
    const current = await load();
    if (!current) {
      const error = new Error('Belum masuk.');
      error.status = 401;
      throw error;
    }
    try {
      await setTokens(await exchange(current));
      return accessToken;
    } catch (error) {
      if (error?.status === 401) {
        await clear();
        onExpired?.();
      }
      throw error;
    }
  });

  /** Refresh, kecuali sesi sudah diperbarui oleh pemanggil lain sejak `usedToken` dipakai. */
  async function refresh(usedToken) {
    if (usedToken && accessToken && accessToken !== usedToken && now() < accessExpiresAt - ACCESS_MARGIN_MS) return accessToken;
    return runRefresh();
  }

  async function getAccessToken() {
    if (accessToken && (!accessExpiresAt || now() < accessExpiresAt - ACCESS_MARGIN_MS)) return accessToken;
    return refresh(null);
  }

  /** Menjalankan `call(token)`; bila 401, refresh sekali lalu ulangi sekali. */
  async function authorized(call) {
    const token = await getAccessToken();
    try {
      return await call(token);
    } catch (error) {
      if (error?.status !== 401) throw error;
      return call(await refresh(token));
    }
  }

  return {
    load,
    setTokens,
    clear,
    refresh,
    getAccessToken,
    authorized,
    hasSession: async () => Boolean(await load()),
    currentRefreshToken: async () => load(),
  };
}
