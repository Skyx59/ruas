import { localDate, nextOccurrence, outdoorProfileFrom, tokensFrom, TRAINTRACKER_ACCESS_TTL_SECONDS } from '../services/trainTrackerAdapter';
import { createTrainTrackerClient } from '../services/trainTrackerClient';
import { ApiError } from '../services/createApiClient';

// Contoh respons resmi GET /partners/outdoor-profile dari OpenAPI TrainTracker 1.2.0.
const OUTDOOR_PROFILE = {
  generatedAt: '2026-12-09T09:18:14.459Z', date: '2026-12-09',
  program: { id: '57eddb76-14f1-47d7-81b2-683ec7aeb4ee', title: 'Lari · Lari 5 km pertama', sport: 'running' },
  schedule: [
    { day: 'Selasa', sport: 'running', title: 'Daya tahan aerobik', startTime: '06:30', durationMin: 45 },
    { day: 'Kamis', sport: 'running', title: 'Tempo / ambang', startTime: '06:30', durationMin: 45 },
  ],
  nextOutdoorSession: { date: '2026-12-10', day: 'Kamis', sport: 'running', title: 'Tempo / ambang', startTime: '06:30', durationMin: 45 },
  running: { periodDays: 30, sessions: 1, totalDistanceKm: 3, avgDistanceMeters: 3000, avgPaceMinPerKm: 6.67, lastSessionDate: '2026-12-09' },
};
// Rabu 9 Desember 2026, 17.00 waktu lokal.
const NOW = new Date(2026, 11, 9, 17, 0);

describe('pemetaan TrainTracker (OpenAPI 1.2.0)', () => {
  test('token dari login; masa berlaku dari expiresIn', () => {
    expect(tokensFrom({ user: { id: 'u1' }, accessToken: 'a', refreshToken: 'r', expiresIn: 900, tokenType: 'Bearer' }))
      .toEqual({ accessToken: 'a', refreshToken: 'r', expiresIn: 900 });
    expect(tokensFrom({ accessToken: 'a', refreshToken: 'r' }).expiresIn).toBe(TRAINTRACKER_ACCESS_TTL_SECONDS);
    expect(() => tokensFrom({ token: 'a' })).toThrow('tidak dikenali');
  });

  test('jadwal luar ruangan diurutkan dari yang terdekat, dengan jam lokal', () => {
    const value = outdoorProfileFrom(OUTDOOR_PROFILE, NOW);
    expect(value.programTitle).toBe('Lari · Lari 5 km pertama');
    expect(value.programs.map(program => program.name)).toEqual(['Tempo / ambang', 'Daya tahan aerobik']);
    const [thursday, tuesday] = value.programs;
    expect(new Date(thursday.scheduledAt)).toEqual(new Date(2026, 11, 10, 6, 30));
    expect(new Date(tuesday.scheduledAt)).toEqual(new Date(2026, 11, 15, 6, 30));
    expect(thursday).toMatchObject({ sport: 'running', sportLabel: 'Lari', durationMinutes: 45, assessable: true, indoorNote: null, coordinate: null });
  });

  test('jarak rata-rata dan pace diambil dari ringkasan lari 30 hari TrainTracker', () => {
    expect(outdoorProfileFrom(OUTDOOR_PROFILE, NOW).stats).toEqual({ runs: 1, periodDays: 30, averageDistanceMeters: 3000, paceMinutesPerKm: 6.67, lastSessionDate: '2026-12-09' });
    expect(outdoorProfileFrom({ ...OUTDOOR_PROFILE, running: { periodDays: 30, sessions: 0, avgDistanceMeters: null, avgPaceMinPerKm: null } }, NOW).stats).toBeNull();
  });

  test('olahraga luar ruangan selain lari tidak dinilai', () => {
    const value = outdoorProfileFrom({ ...OUTDOOR_PROFILE, schedule: [{ day: 'Sabtu', sport: 'futsal', title: 'Futsal', startTime: '16:00', durationMin: 60 }], nextOutdoorSession: null }, NOW);
    expect(value.programs[0]).toMatchObject({ sportLabel: 'Futsal', assessable: false });
    expect(value.programs[0].indoorNote).toContain('Bukan sesi lari');
  });

  test('respons tanpa jadwal ditolak', () => {
    expect(() => outdoorProfileFrom({ program: null }, NOW)).toThrow('tidak dikenali');
  });

  test('kemunculan berikutnya dan tanggal lokal', () => {
    expect(localDate(NOW)).toBe('2026-12-09');
    expect(nextOccurrence('Rabu', '18:00', NOW)).toEqual(new Date(2026, 11, 9, 18, 0));
    expect(nextOccurrence('Rabu', '06:00', NOW)).toEqual(new Date(2026, 11, 16, 6, 0));
    expect(nextOccurrence('Hari Libur', '06:00', NOW)).toBeNull();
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
    return { cache, session, client, api: createTrainTrackerClient({ client, session, cache, now: () => NOW }) };
  }

  test('jadwal diambil dari Open Host Service TrainTracker dengan token pengguna, lalu disimpan ke cache', async () => {
    const { api, client, cache } = setup({ request: async () => OUTDOOR_PROFILE });
    const schedule = await api.schedule();
    expect(client.request).toHaveBeenCalledWith('/partners/outdoor-profile', { query: { date: '2026-12-09' }, headers: { Authorization: 'Bearer tt-access' } });
    expect(schedule).toMatchObject({ fromCache: false, programTitle: 'Lari · Lari 5 km pertama', stats: { averageDistanceMeters: 3000 } });
    expect(cache.write).toHaveBeenCalled();
  });

  test('bila TrainTracker tidak terjangkau, jadwal dari cache terakhir ditampilkan dengan waktunya', async () => {
    const cached = { programs: [{ id: 'x', name: 'Lari pagi' }], stats: null, fetchedAt: '2026-12-08T00:05:00.000Z' };
    const { api } = setup({ cached, request: async () => { throw new ApiError('offline', { code: 'NETWORK_UNAVAILABLE' }); } });
    await expect(api.schedule()).resolves.toMatchObject({ fromCache: true, fetchedAt: '2026-12-08T00:05:00.000Z' });
  });

  test('tanpa cache, kegagalan diteruskan ke layar', async () => {
    const { api } = setup({ request: async () => { throw new ApiError('offline', { code: 'REQUEST_TIMEOUT' }); } });
    await expect(api.schedule()).rejects.toMatchObject({ code: 'REQUEST_TIMEOUT' });
  });

  test('login 429 menjelaskan batas 10 kali per 15 menit', async () => {
    const { api } = setup({ request: async () => { throw new ApiError('x', { status: 429, retryAfter: 600 }); } });
    await expect(api.link({ email: 'a@b.id', password: 'x' })).rejects.toThrow('10 kali per 15 menit');
  });

  test('tautkan menyimpan token; putuskan memanggil logout dan menghapus token serta cache', async () => {
    const { api, session, client, cache } = setup({ request: async path => (path === '/auth/login' ? { accessToken: 'a', refreshToken: 'r', expiresIn: 900 } : null) });
    await api.link({ email: ' a@b.id ', password: 'rahasia' });
    expect(client.request).toHaveBeenCalledWith('/auth/login', { method: 'POST', json: { email: 'a@b.id', password: 'rahasia' } });
    expect(session.setTokens).toHaveBeenCalledWith({ accessToken: 'a', refreshToken: 'r', expiresIn: 900 });
    await api.unlink();
    expect(client.request).toHaveBeenCalledWith('/auth/logout', { method: 'POST', json: { refreshToken: 'rt-1' } });
    expect(session.clear).toHaveBeenCalled();
    expect(cache.clear).toHaveBeenCalled();
  });
});
