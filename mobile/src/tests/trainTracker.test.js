import { programsFrom, runningStats, tokensFrom, TRAINTRACKER_ACCESS_TTL_SECONDS } from '../services/trainTrackerAdapter';
import { createTrainTrackerClient } from '../services/trainTrackerClient';
import { ApiError } from '../services/createApiClient';

describe('pemetaan TrainTracker (field PERLU DICEK)', () => {
  test('token dikenali dari beberapa bentuk respons; masa berlaku bawaan 15 menit', () => {
    expect(tokensFrom({ accessToken: 'a', refreshToken: 'r' })).toEqual({ accessToken: 'a', refreshToken: 'r', expiresIn: TRAINTRACKER_ACCESS_TTL_SECONDS });
    expect(tokensFrom({ data: { tokens: { access_token: 'a', refresh_token: 'r', expires_in: 600 } } })).toEqual({ accessToken: 'a', refreshToken: 'r', expiresIn: 600 });
    expect(() => tokensFrom({ token: 'a' })).toThrow('tidak dikenali');
  });

  test('program Lari luar ruangan dinilai; gym dan home diberi keterangan dalam ruangan', () => {
    const programs = programsFrom({ data: [
      { id: 2, name: 'Lari sore', type: 'Lari', locationType: 'outdoor', scheduledAt: '2026-12-06T09:30:00Z', distanceKm: 7, location: { name: 'Saraga ITB', lat: -6.887, lng: 107.611 } },
      { id: 1, name: 'Lari pagi', type: 'running', scheduledAt: '2026-12-03T23:00:00Z', distance_meters: 5200 },
      { id: 3, name: 'Gym A', category: 'gym' },
      { id: 4, name: 'Treadmill', type: 'lari', location: 'Indoor' },
      { id: 5, name: 'Yoga', type: 'home' },
    ] });
    expect(programs.map(program => program.id)).toEqual(['1', '2', '3', '4', '5']);
    expect(programs[1]).toMatchObject({ assessable: true, targetDistanceMeters: 7000, locationLabel: 'Saraga ITB', coordinate: { latitude: -6.887, longitude: 107.611 } });
    expect(programs[0]).toMatchObject({ assessable: true, targetDistanceMeters: 5200 });
    for (const program of programs.slice(2)) {
      expect(program.assessable).toBe(false);
      expect(program.indoorNote).toContain('dalam ruangan');
    }
  });

  test('jarak rata-rata dan pace dari sesi lari terakhir; satuan ambigu tidak ditebak', () => {
    const stats = runningStats([
      { id: 'a', type: 'run', completedAt: '2026-12-01T23:00:00Z', distanceKm: 5, durationSeconds: 1800 },
      { id: 'b', type: 'Lari', completedAt: '2026-12-02T23:00:00Z', distance_meters: 7000, duration_minutes: 45 },
      { id: 'c', type: 'gym', completedAt: '2026-12-03T23:00:00Z', distanceKm: 3, durationSeconds: 900 },
      { id: 'd', type: 'run', completedAt: '2026-12-04T23:00:00Z', distance: 5, duration: 30 },
    ]);
    expect(stats).toEqual({ runs: 2, averageDistanceMeters: 6000, paceMinutesPerKm: 6.25 });
    expect(runningStats({ sessions: [] })).toBeNull();
  });

  test('hanya sesi terbaru yang dipakai', () => {
    const sessions = Array.from({ length: 7 }, (_, index) => ({ type: 'run', completedAt: `2026-12-0${index + 1}T00:00:00Z`, distanceKm: index + 1, durationMinutes: (index + 1) * 6 }));
    expect(runningStats(sessions, 5)).toMatchObject({ runs: 5, averageDistanceMeters: 5000, paceMinutesPerKm: 6 });
  });
});

describe('createTrainTrackerClient', () => {
  function setup({ request, linked = true, cached = null } = {}) {
    const cache = { value: cached, read: jest.fn(async () => cache.value), write: jest.fn(async value => { cache.value = value; }), clear: jest.fn(async () => { cache.value = null; }) };
    const session = {
      hasSession: jest.fn(async () => linked), setTokens: jest.fn(), clear: jest.fn(), currentRefreshToken: jest.fn(async () => 'rt-1'),
      authorized: jest.fn(call => call('tt-access')),
    };
    const client = { configured: true, request: jest.fn(request) };
    return { cache, session, client, api: createTrainTrackerClient({ client, session, cache, now: () => new Date('2026-12-05T00:05:00Z') }) };
  }

  test('jadwal disimpan ke cache dan token pengguna dikirim ke TrainTracker', async () => {
    const { api, client, cache } = setup({ request: async path => (path === '/programs' ? [{ id: 1, name: 'Lari', type: 'run' }] : [{ type: 'run', distanceKm: 5, durationMinutes: 30 }]) });
    const schedule = await api.schedule();
    expect(schedule).toMatchObject({ fromCache: false, fetchedAt: '2026-12-05T00:05:00.000Z', stats: { averageDistanceMeters: 5000, paceMinutesPerKm: 6 } });
    expect(client.request).toHaveBeenCalledWith('/programs', { headers: { Authorization: 'Bearer tt-access' } });
    expect(cache.write).toHaveBeenCalled();
  });

  test('bila TrainTracker tidak terjangkau, jadwal dari cache terakhir ditampilkan dengan waktunya', async () => {
    const cached = { programs: [{ id: '1', name: 'Lari pagi' }], stats: null, fetchedAt: '2026-12-02T00:05:00.000Z' };
    const { api } = setup({ cached, request: async () => { throw new ApiError('offline', { code: 'NETWORK_UNAVAILABLE' }); } });
    await expect(api.schedule()).resolves.toMatchObject({ fromCache: true, fetchedAt: '2026-12-02T00:05:00.000Z', programs: [{ name: 'Lari pagi' }] });
  });

  test('tanpa cache, kegagalan diteruskan ke layar', async () => {
    const { api } = setup({ request: async () => { throw new ApiError('offline', { code: 'REQUEST_TIMEOUT' }); } });
    await expect(api.schedule()).rejects.toMatchObject({ code: 'REQUEST_TIMEOUT' });
  });

  test('login 429 menjelaskan batas 10 kali per 15 menit', async () => {
    const { api } = setup({ request: async () => { throw new ApiError('x', { status: 429, retryAfter: 600 }); } });
    await expect(api.link({ email: 'a@b.id', password: 'x' })).rejects.toThrow('10 kali per 15 menit');
  });

  test('tautkan menyimpan token lewat sesi; putuskan memanggil logout dan menghapus token serta cache', async () => {
    const { api, session, client, cache } = setup({ request: async path => (path === '/auth/login' ? { accessToken: 'a', refreshToken: 'r' } : null) });
    await api.link({ email: ' a@b.id ', password: 'rahasia' });
    expect(client.request).toHaveBeenCalledWith('/auth/login', { method: 'POST', json: { email: 'a@b.id', password: 'rahasia' } });
    expect(session.setTokens).toHaveBeenCalledWith({ accessToken: 'a', refreshToken: 'r', expiresIn: TRAINTRACKER_ACCESS_TTL_SECONDS });
    await api.unlink();
    expect(client.request).toHaveBeenCalledWith('/auth/logout', { method: 'POST', json: { refreshToken: 'rt-1' } });
    expect(session.clear).toHaveBeenCalled();
    expect(cache.clear).toHaveBeenCalled();
  });
});
