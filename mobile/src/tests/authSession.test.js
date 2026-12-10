import { createAuthSession, memoryTokenStore, singleFlight } from '../services/authSession';

function memoryStore(initial = {}) {
  const values = { ...initial };
  return {
    values,
    get: jest.fn(async key => values[key] ?? null),
    set: jest.fn(async (key, value) => { values[key] = value; }),
    remove: jest.fn(async key => { delete values[key]; }),
  };
}

const unauthorized = () => Object.assign(new Error('401'), { status: 401 });

describe('singleFlight', () => {
  test('pemanggil paralel berbagi satu proses', async () => {
    let resolve;
    const task = jest.fn(() => new Promise(done => { resolve = done; }));
    const run = singleFlight(task);
    const results = Promise.all([run(), run(), run()]);
    await new Promise(done => setTimeout(done, 0));
    resolve('ok');
    await expect(results).resolves.toEqual(['ok', 'ok', 'ok']);
    expect(task).toHaveBeenCalledTimes(1);
    const next = run();
    await new Promise(done => setTimeout(done, 0));
    resolve('lagi');
    await expect(next).resolves.toBe('lagi');
    expect(task).toHaveBeenCalledTimes(2);
  });
});

describe('createAuthSession', () => {
  test('refresh token disimpan di store, token akses hanya di memori', async () => {
    const store = memoryStore();
    const session = createAuthSession({ storageKey: 'ruas.refresh_token', store, exchange: jest.fn() });
    await session.setTokens({ accessToken: 'access-1', expiresIn: 1800, refreshToken: 'refresh-1' });
    expect(store.values).toEqual({ 'ruas.refresh_token': 'refresh-1' });
    await expect(session.getAccessToken()).resolves.toBe('access-1');
  });

  test('banyak 401 bersamaan hanya memicu satu refresh, lalu tiap request diulang sekali', async () => {
    const store = memoryStore({ key: 'refresh-1' });
    let release;
    const exchange = jest.fn(() => new Promise(done => { release = () => done({ accessToken: 'access-2', expiresIn: 900, refreshToken: 'refresh-2' }); }));
    const session = createAuthSession({ storageKey: 'key', store, exchange });
    await session.setTokens({ accessToken: 'access-1', expiresIn: 900, refreshToken: 'refresh-1' });
    const seen = [];
    const call = jest.fn(async token => {
      seen.push(token);
      if (token === 'access-1') throw unauthorized();
      return token;
    });
    const results = Promise.all([session.authorized(call), session.authorized(call), session.authorized(call)]);
    await new Promise(done => setTimeout(done, 0));
    release();
    await expect(results).resolves.toEqual(['access-2', 'access-2', 'access-2']);
    expect(exchange).toHaveBeenCalledTimes(1);
    expect(exchange).toHaveBeenCalledWith('refresh-1');
    expect(store.values.key).toBe('refresh-2');
    expect(seen.filter(token => token === 'access-2')).toHaveLength(3);
  });

  test('401 dari token lama setelah refresh selesai memakai token baru tanpa refresh kedua', async () => {
    const store = memoryStore();
    const exchange = jest.fn(async () => ({ accessToken: 'access-2', expiresIn: 900, refreshToken: 'refresh-2' }));
    const session = createAuthSession({ storageKey: 'key', store, exchange });
    await session.setTokens({ accessToken: 'access-1', expiresIn: 900, refreshToken: 'refresh-1' });
    await expect(session.refresh('access-1')).resolves.toBe('access-2');
    await expect(session.refresh('access-1')).resolves.toBe('access-2');
    expect(exchange).toHaveBeenCalledTimes(1);
  });

  test('token akses yang hampir kedaluwarsa diperbarui sebelum request', async () => {
    let now = 0;
    const exchange = jest.fn(async () => ({ accessToken: 'access-2', expiresIn: 900, refreshToken: 'refresh-2' }));
    const session = createAuthSession({ storageKey: 'key', store: memoryStore(), exchange, now: () => now });
    await session.setTokens({ accessToken: 'access-1', expiresIn: 900, refreshToken: 'refresh-1' });
    now = 880_000;
    await expect(session.getAccessToken()).resolves.toBe('access-2');
  });

  test('refresh yang ditolak menghapus sesi dan memberi tahu layar', async () => {
    const store = memoryStore();
    const onExpired = jest.fn();
    const session = createAuthSession({ storageKey: 'key', store, onExpired, exchange: jest.fn(async () => { throw unauthorized(); }) });
    await session.setTokens({ accessToken: 'access-1', expiresIn: 900, refreshToken: 'refresh-1' });
    await expect(session.authorized(async () => { throw unauthorized(); })).rejects.toMatchObject({ status: 401 });
    expect(onExpired).toHaveBeenCalledTimes(1);
    expect(store.values).toEqual({});
    await expect(session.hasSession()).resolves.toBe(false);
  });

  test('gangguan jaringan saat refresh tidak menghapus sesi', async () => {
    const store = memoryStore();
    const session = createAuthSession({ storageKey: 'key', store, exchange: jest.fn(async () => { throw Object.assign(new Error('offline'), { code: 'NETWORK_UNAVAILABLE' }); }) });
    await session.setTokens({ accessToken: 'access-1', expiresIn: 900, refreshToken: 'refresh-1' });
    await expect(session.refresh(null)).rejects.toMatchObject({ code: 'NETWORK_UNAVAILABLE' });
    expect(store.values.key).toBe('refresh-1');
  });

  test('sesi dipulihkan dari store setelah aplikasi dibuka ulang', async () => {
    const store = memoryStore({ key: 'refresh-9' });
    const exchange = jest.fn(async () => ({ accessToken: 'access-9', expiresIn: 900, refreshToken: 'refresh-10' }));
    const session = createAuthSession({ storageKey: 'key', store, exchange });
    await expect(session.hasSession()).resolves.toBe(true);
    await expect(session.getAccessToken()).resolves.toBe('access-9');
    expect(store.values.key).toBe('refresh-10');
  });
});

describe('memoryTokenStore', () => {
  test('menyimpan token hanya di memori; store baru (aplikasi dibuka ulang) selalu kosong', async () => {
    const first = memoryTokenStore();
    const session = createAuthSession({ storageKey: 'ruas', store: first, exchange: jest.fn() });
    await session.setTokens({ accessToken: 'a', refreshToken: 'r', expiresIn: 1800 });
    expect(await session.hasSession()).toBe(true);
    const reopened = createAuthSession({ storageKey: 'ruas', store: memoryTokenStore(), exchange: jest.fn() });
    expect(await reopened.hasSession()).toBe(false);
  });
});
