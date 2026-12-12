import { createRuasApi, multipartJpeg, moderationQueueFrom, credibilityFrom, incidentDetailFrom, incidentFrom, profileFrom, routeEvaluationFrom } from '../services/ruasAdapter';

const incident = {
  id: '6f1c2b8e-1111-4a2b-9c3d-000000000001', incident_type: 'flood', severity: 'medium', latitude: -6.91, longitude: 107.61,
  location_label: 'Jl. Merdeka', status: 'unconfirmed', report_count: 2, ongoing_weight: 2.5, cleared_weight: 0, ongoing_accounts: 2,
  cleared_accounts: 0, created_at: '2026-12-04T08:00:00Z', last_activity_at: '2026-12-04T08:12:00Z', expires_at: '2026-12-04T14:12:00Z',
  distance_meters: 350, can_confirm: false, my_confirmation: null,
};
const user = { id: 'u-1', username: 'rezky@example.com', email: 'rezky@example.com', display_name: 'Rezky Batubara', role: 'USER', is_active: true, created_at: '2026-12-01T00:00:00Z' };

function fakeSession() {
  const state = { refreshToken: null, accessToken: null };
  return {
    state,
    setTokens: jest.fn(async tokens => { Object.assign(state, tokens); }),
    clear: jest.fn(async () => { state.refreshToken = null; state.accessToken = null; }),
    hasSession: jest.fn(async () => Boolean(state.refreshToken)),
    currentRefreshToken: jest.fn(async () => state.refreshToken),
    authorized: jest.fn(call => call(state.accessToken || 'token')),
  };
}

const witness = { coordinate: { latitude: -6.9005, longitude: 107.6 }, accuracy: 12 };

function fakeClient(routes) {
  return {
    configured: true,
    request: jest.fn(async (path, options = {}) => {
      const handler = routes[`${options.method || 'GET'} ${path}`];
      if (!handler) throw new Error(`unexpected ${options.method || 'GET'} ${path}`);
      return typeof handler === 'function' ? handler(options) : handler;
    }),
  };
}

describe('pemetaan respons RUAS v1.0.0', () => {
  test('kejadian dipetakan ke istilah Indonesia tanpa menghitung ulang status', () => {
    expect(incidentFrom(incident)).toMatchObject({
      typeLabel: 'Banjir', severityLabel: 'Sedang', status: 'unconfirmed', statusLabel: 'Belum terkonfirmasi', statusTone: 'neutral',
      active: true, reportCount: 2, ongoingWeight: 2.5, canConfirm: false, coordinate: { latitude: -6.91, longitude: 107.61 },
    });
    expect(incidentFrom({ ...incident, status: 'expired' })).toMatchObject({ active: false, statusTone: 'aged' });
    // Hijau tidak dipakai untuk status kejadian: di RUAS hijau berarti aman.
    expect(incidentFrom({ ...incident, status: 'verified' })).toMatchObject({ statusTone: 'primarySolid' });
    expect(incidentFrom({ ...incident, status: 'resolved' })).toMatchObject({ statusTone: 'success' });
    expect(incidentFrom({ ...incident, status: 'disputed' }).statusTone).toBe('warning');
    expect(() => incidentFrom({ id: 'x' })).toThrow('tidak valid');
  });

  test('geometri rute [lon, lat] dibalik untuk peta; ETA dan risiko diambil apa adanya', () => {
    const evaluation = routeEvaluationFrom({
      mode: 'driving', preference: 'balanced', depart_at: '2026-12-04T07:00:00Z', avoided_closures: 1,
      routes: [{ eta_seconds: 1260, distance_meters: 5100, arrival_at: '2026-12-04T07:21:00Z', risk_score: 0.6, risk_level: 'Rendah', incident_risk: 0.6, weather_risk: 0,
        hazards: [], reasons: ['Menghindari genangan terkonfirmasi'], passes_closure: false, geometry: [[107.61, -6.89], [107.62, -6.9]] }],
      departure_suggestions: null, departure_note: 'Saran jam berangkat tersedia di paket Plus.',
      data_updated_at: { incidents_evaluated_at: '2026-12-04T06:58:00Z', weather_fetched_at: null, floods_fetched_at: null },
    });
    expect(evaluation.routes[0]).toMatchObject({ name: 'Rute A', etaSeconds: 1260, riskLevel: 'Rendah', riskTone: 'success', geometry: [{ latitude: -6.89, longitude: 107.61 }, { latitude: -6.9, longitude: 107.62 }] });
    expect(evaluation.avoidedClosures).toBe(1);
    expect(evaluation.departureNote).toContain('Plus');
    expect(evaluation.dataUpdatedAt.incidents).toBe('2026-12-04T06:58:00Z');
  });

  test('profil memuat tingkat, bobot, sertifikasi, dan paket', () => {
    const profile = profileFrom({
      account: user, statistics: { reports: 12, verified: 9, confirmations: 21 },
      contributor: { tier: 'tersertifikasi', weight: 1.5, certification: { status: 'certified', guide_version: '1.0', score: 82, completed_at: '2026-11-28T10:00:00Z', retry_available_at: null } },
      plan: { code: 'plus', active_until: '2026-12-30T00:00:00Z' },
    });
    expect(profile).toMatchObject({ tier: 'tersertifikasi', weight: 1.5, plan: { code: 'plus' }, certification: { status: 'certified', score: 82 }, statistics: { confirmations: 21 } });
    expect(profile.account.email).toBe('rezky@example.com');
  });
});

describe('tambahan: laporan per kejadian dan progres', () => {
  const reports = [
    { id: 'r-1', created_at: '2026-12-04T08:05:00Z', severity: 'medium', description: 'Air sebetis', has_photo: false, reporter: null },
    { id: 'r-2', created_at: '2026-12-04T08:31:00Z', severity: 'high', description: 'Banjir parah', has_photo: false,
      reporter: { id: 'u-4821', display_name: null, level: 'baru', refuted_ratio: 0.67 } },
  ];

  test('laporan publik tanpa pelapor; untuk ADMIN memuat tingkat dan rasio terbantah', () => {
    const detail = incidentDetailFrom({ ...incident, reports });
    expect(detail.reports[0]).toMatchObject({ severityLabel: 'Sedang', reporter: null, hasPhoto: false });
    expect(detail.reports[1].reporter).toEqual({ id: 'u-4821', displayName: null, level: 'baru', levelLabel: 'Baru', refutedRatio: 0.67 });
    expect(incidentDetailFrom(incident).reports).toEqual([]);
  });

  test('progres menuju Terpercaya diambil apa adanya dari server', () => {
    const value = credibilityFrom({
      tier: 'tersertifikasi', weight: 1.5, certification: { status: 'certified' }, track_record: { reports: 4, supported: 3, disputed: 0, disputed_ratio: 0 },
      report_quota: { limit: 6, remaining: 6, resets_at: null },
      progress: { certified: true, supported_reports: 3, supported_required: 5, refuted_ratio: 0, refuted_max: 0.2, next_level: 'terpercaya' },
    });
    expect(value.progress).toEqual({ certified: true, supportedReports: 3, supportedRequired: 5, refutedRatio: 0, refutedMax: 0.2, nextLevel: 'terpercaya' });
  });
});

describe('createRuasApi', () => {
  test('registrasi mengirim nama akun', async () => {
    const session = fakeSession();
    const client = fakeClient({
      'POST /auth/register': options => { expect(options.json).toEqual({ email: 'rezky@example.com', password: 'kata-sandi-panjang', display_name: 'Rezky Batubara' }); return user; },
      'POST /auth/token': { access_token: 'a1', token_type: 'bearer', expires_in: 1800, refresh_token: 'r1', refresh_expires_in: 2592000 },
      'GET /auth/me': user,
    });
    const account = await createRuasApi({ client, session }).register({ email: 'rezky@example.com', password: 'kata-sandi-panjang', displayName: ' Rezky Batubara ' });
    expect(account.displayName).toBe('Rezky Batubara');
  });

  test('ganti password menghapus sesi lokal karena server mencabut semua refresh token', async () => {
    const session = fakeSession();
    const client = fakeClient({ 'POST /auth/me/password': options => { expect(options.json).toEqual({ current_password: 'lama-yang-panjang', new_password: 'baru-yang-panjang' }); return null; } });
    await createRuasApi({ client, session }).changePassword({ currentPassword: 'lama-yang-panjang', newPassword: 'baru-yang-panjang' });
    expect(session.clear).toHaveBeenCalled();
  });

  test('password saat ini salah (403) tidak menghapus sesi', async () => {
    const session = fakeSession();
    const client = fakeClient({ 'POST /auth/me/password': () => { throw Object.assign(new Error('x'), { status: 403 }); } });
    await expect(createRuasApi({ client, session }).changePassword({ currentPassword: 'salah', newPassword: 'baru-yang-panjang' })).rejects.toThrow('Password saat ini salah.');
    expect(session.clear).not.toHaveBeenCalled();
  });

  test('ADMIN menghapus laporan spam dan memblokir akun dengan alasan', async () => {
    const client = fakeClient({
      'PATCH /road-reports/r-2/moderation': options => { expect(options.json).toEqual({ status: 'spam', reason: 'Isi iklan, bukan kondisi jalan' }); return null; },
      'PATCH /admin/users/u-4821/status': options => { expect(options.json).toEqual({ status: 'blocked', reason: 'Laporan palsu berulang' }); return { ...user, id: 'u-4821', is_active: false }; },
    });
    const api = createRuasApi({ client, session: fakeSession() });
    await expect(api.removeSpamReport('r-2', ' Isi iklan, bukan kondisi jalan ')).resolves.toBeUndefined();
    await expect(api.blockUser('u-4821', 'Laporan palsu berulang')).resolves.toMatchObject({ id: 'u-4821', isActive: false });
  });

  test('memblokir akun sendiri (409) dijelaskan', async () => {
    const client = fakeClient({ 'PATCH /admin/users/u-1/status': () => { throw Object.assign(new Error('x'), { status: 409 }); } });
    await expect(createRuasApi({ client, session: fakeSession() }).blockUser('u-1', 'Uji coba alasan')).rejects.toThrow('akun Anda sendiri');
  });

  test('nama akun diubah lewat PATCH /auth/me', async () => {
    const client = fakeClient({ 'PATCH /auth/me': options => { expect(options.json).toEqual({ display_name: 'Rezky B.' }); return { ...user, display_name: 'Rezky B.' }; } });
    await expect(createRuasApi({ client, session: fakeSession() }).updateDisplayName(' Rezky B. ')).resolves.toMatchObject({ displayName: 'Rezky B.' });
  });

  test('login mengirim email sebagai username, menyimpan token, lalu membaca akun', async () => {
    const session = fakeSession();
    const client = fakeClient({
      'POST /auth/token': options => {
        expect(options.form).toEqual({ grant_type: 'password', username: 'rezky@example.com', password: 'kata-sandi-panjang' });
        return { access_token: 'a1', token_type: 'bearer', expires_in: 1800, refresh_token: 'r1', refresh_expires_in: 2592000 };
      },
      'GET /auth/me': user,
    });
    const account = await createRuasApi({ client, session }).login({ email: ' rezky@example.com ', password: 'kata-sandi-panjang' });
    expect(session.setTokens).toHaveBeenCalledWith({ accessToken: 'a1', expiresIn: 1800, refreshToken: 'r1' });
    expect(account).toMatchObject({ id: 'u-1', role: 'USER' });
  });

  test('login gagal 401 memberi pesan yang jelas', async () => {
    const client = fakeClient({ 'POST /auth/token': () => { throw Object.assign(new Error('x'), { status: 401 }); } });
    await expect(createRuasApi({ client, session: fakeSession() }).login({ email: 'a@b.id', password: 'x' })).rejects.toThrow('Email atau password salah.');
  });

  test('logout mencabut refresh token di server lalu menghapusnya dari perangkat', async () => {
    const session = fakeSession();
    session.state.refreshToken = 'r1';
    const client = fakeClient({ 'POST /auth/logout': options => { expect(options.json).toEqual({ refresh_token: 'r1' }); return null; } });
    await createRuasApi({ client, session }).logout();
    expect(session.clear).toHaveBeenCalled();
  });

  test('logout tetap menghapus sesi lokal walau server tidak terjangkau', async () => {
    const session = fakeSession();
    session.state.refreshToken = 'r1';
    const client = fakeClient({ 'POST /auth/logout': () => { throw Object.assign(new Error('offline'), { code: 'NETWORK_UNAVAILABLE' }); } });
    await expect(createRuasApi({ client, session }).logout()).rejects.toThrow('offline');
    expect(session.clear).toHaveBeenCalled();
  });

  test('laporan dikirim dengan istilah API dan respons memuat incident_id', async () => {
    const client = fakeClient({
      'POST /road-reports': options => {
        expect(options.json).toEqual({ latitude: -6.9, longitude: 107.6, location_label: 'Jl. Dipatiukur', description: 'Air setinggi mata kaki', incident_type: 'flood', severity: 'medium',
          position: { latitude: -6.9005, longitude: 107.6, accuracy_meters: 12 } });
        expect(options.headers.Authorization).toBe('Bearer token');
        return { id: 'r-1', latitude: -6.9, longitude: 107.6, description: 'Air setinggi mata kaki', incident_type: 'flood', severity: 'medium', location_label: 'Jl. Dipatiukur', created_at: '2026-12-04T08:00:00Z', incident_id: incident.id, incident_status: 'unconfirmed' };
      },
    });
    const report = await createRuasApi({ client, session: fakeSession() }).createReport({ location: { label: 'Jl. Dipatiukur', coordinate: { latitude: -6.9, longitude: 107.6 } }, type: 'flood', severity: 'medium', description: ' Air setinggi mata kaki ', position: witness });
    expect(report).toMatchObject({ incidentId: incident.id, incidentStatusLabel: 'Belum terkonfirmasi' });
  });

  test('laporan tanpa posisi GPS pengirim ditolak sebelum dikirim', async () => {
    const client = fakeClient({});
    await expect(createRuasApi({ client, session: fakeSession() }).createReport({ location: { coordinate: { latitude: -6.9, longitude: 107.6 } }, type: 'flood', severity: 'medium', description: 'x' })).rejects.toThrow('Posisi GPS');
    expect(client.request).not.toHaveBeenCalled();
  });

  test('penolakan aturan saksi (422 pada position) dijelaskan dengan jarak dan radius', async () => {
    const tooFar = Object.assign(new Error('x'), { status: 422, issues: [{ field: ['body', 'position'], message: 'You are 1250 m from the incident; reports and confirmations are accepted within 300 m plus GPS accuracy.' }] });
    const vague = Object.assign(new Error('x'), { status: 422, issues: [{ field: ['body', 'position', 'accuracy_meters'], message: 'less than or equal to 100' }] });
    const api = createRuasApi({ client: fakeClient({ 'POST /road-reports': () => { throw tooFar; }, [`POST /incidents/${incident.id}/confirmations`]: () => { throw vague; } }), session: fakeSession() });
    await expect(api.createReport({ location: { coordinate: { latitude: -6.9, longitude: 107.6 } }, type: 'flood', severity: 'medium', description: 'x', position: witness })).rejects.toThrow('Anda berjarak 1250 m dari titik kejadian. Laporan dan konfirmasi hanya diterima dalam 300 m.');
    await expect(api.confirmIncident(incident.id, 'ongoing', witness)).rejects.toThrow('Akurasi GPS terlalu rendah');
  });

  test('server lama yang belum mengenal position tidak dilaporkan sebagai "terlalu jauh"', async () => {
    const outdated = Object.assign(new Error('x'), { status: 422, issues: [{ field: ['body', 'position'], message: 'Extra inputs are not permitted' }] });
    const api = createRuasApi({ client: fakeClient({ 'POST /road-reports': () => { throw outdated; } }), session: fakeSession() });
    const sending = api.createReport({ location: { coordinate: { latitude: -6.9, longitude: 107.6 } }, type: 'flood', severity: 'medium', description: 'x', position: witness });
    await expect(sending).rejects.toThrow('Server RUAS belum diperbarui');
  });

  test('akun admin yang ditolak (403 moderation only) mendapat pesan moderasi', async () => {
    const refused = Object.assign(new Error('x'), { status: 403, serverMessage: 'Admin accounts are for moderation only. Use a user account for this feature.' });
    const api = createRuasApi({ client: fakeClient({ 'POST /road-reports': () => { throw refused; }, 'POST /subscriptions/checkout': () => { throw refused; } }), session: fakeSession() });
    await expect(api.createReport({ location: { coordinate: { latitude: -6.9, longitude: 107.6 } }, type: 'flood', severity: 'medium', description: 'x', position: witness })).rejects.toThrow('Akun admin khusus moderasi');
    await expect(api.checkout()).rejects.toThrow('Akun admin khusus moderasi');
  });

  test('aturan saksi dan saran tempat diambil dari server', async () => {
    const signal = new AbortController().signal;
    const client = fakeClient({
      'GET /road-reports/rules': { radius_meters: 300, max_accuracy_meters: 100, max_age_seconds: 120 },
      'GET /places/autocomplete': options => {
        expect(options.query).toEqual({ q: 'Stasiun Band', lat: -6.9, lon: 107.6 });
        expect(options.signal).toBe(signal);
        return [{ label: 'Stasiun Bandung', latitude: -6.9147, longitude: 107.6026 }];
      },
    });
    const api = createRuasApi({ client, session: fakeSession() });
    await expect(api.witnessRules()).resolves.toEqual({ radiusMeters: 300, maxAccuracyMeters: 100, maxAgeSeconds: 120 });
    await expect(api.autocompletePlaces(' Stasiun Band ', { latitude: -6.9, longitude: 107.6 }, signal)).resolves.toEqual([
      { label: 'Stasiun Bandung', coordinate: { latitude: -6.9147, longitude: 107.6026 }, source: 'search' },
    ]);
  });

  test('laporan milik sendiri ditandai tanpa membuka identitas pelapor lain', () => {
    const detail = incidentDetailFrom({ ...incident, reports: [
      { id: 'a', created_at: '2026-12-04T08:00:00Z', severity: 'medium', description: 'x', has_photo: false, reporter: null, is_mine: true },
      { id: 'b', created_at: '2026-12-04T08:05:00Z', severity: 'low', description: 'y', has_photo: false, reporter: null, is_mine: false },
    ] });
    expect(detail.reports.map(item => [item.isMine, item.reporter])).toEqual([[true, null], [false, null]]);
  });

  test('konfirmasi oleh pelapor sendiri (403) dijelaskan ke pengguna', async () => {
    const client = fakeClient({ [`POST /incidents/${incident.id}/confirmations`]: options => {
      expect(options.json).toEqual({ state: 'ongoing', position: { latitude: -6.9005, longitude: 107.6, accuracy_meters: 12 } });
      throw Object.assign(new Error('x'), { status: 403 });
    } });
    await expect(createRuasApi({ client, session: fakeSession() }).confirmIncident(incident.id, 'ongoing', witness)).rejects.toThrow('ikut melaporkan');
  });

  test('daftar kejadian publik tidak mengirim token bila belum masuk', async () => {
    const session = fakeSession();
    const client = fakeClient({ 'GET /incidents': options => { expect(options.headers).toBeUndefined(); expect(options.query.status).toEqual(['unconfirmed', 'confirmed', 'verified', 'disputed']); return { items: [incident], limit: 100, offset: 0 }; } });
    const items = await createRuasApi({ client, session }).listIncidents({ coordinate: { latitude: -6.9, longitude: 107.6 }, radius: 3000 });
    expect(items).toHaveLength(1);
    expect(session.authorized).not.toHaveBeenCalled();
  });

  test('batas rute tersimpan (403) menyarankan RUAS Plus', async () => {
    const client = fakeClient({ 'POST /saved-routes': () => { throw Object.assign(new Error('x'), { status: 403 }); } });
    const point = { label: 'A', coordinate: { latitude: -6.9, longitude: 107.6 } };
    await expect(createRuasApi({ client, session: fakeSession() }).saveRoute({ name: 'Rumah ke Kampus', origin: point, destination: point, mode: 'driving', preference: 'balanced' })).rejects.toThrow('RUAS Plus');
  });
});

describe('antrean moderasi (ADMIN)', () => {
  test('kejadian diperdebatkan dan akun berisiko dipetakan', () => {
    const queue = moderationQueueFrom({
      disputed: [{ ...incident, status: 'disputed' }],
      risky_accounts: [{ id: 'u-9', display_name: 'Akun Uji', email: 'uji@example.com', is_active: true, level: 'baru', reports: 3, supported: 0, refuted: 1, refuted_ratio: 0.3333 }],
      refuted_ratio_threshold: 0.2, min_reports: 3,
    });
    expect(queue.disputed[0]).toMatchObject({ status: 'disputed', statusLabel: 'Diperdebatkan' });
    expect(queue.riskyAccounts[0]).toEqual({ id: 'u-9', displayName: 'Akun Uji', email: 'uji@example.com', isActive: true, level: 'baru', levelLabel: 'Baru', reports: 3, supported: 0, refuted: 1, refutedRatio: 0.3333 });
    expect(queue).toMatchObject({ refutedRatioThreshold: 0.2, minReports: 3 });
    expect(() => moderationQueueFrom({ disputed: [] })).toThrow('tidak valid');
  });
});


describe('unggah foto laporan', () => {
  test('body multipart disusun sendiri: satu file JPEG bernama laporan.jpg', () => {
    const { body, contentType } = multipartJpeg('photo', 'laporan.jpg', new Uint8Array([0xff, 0xd8, 0xff]), 'batas');
    expect(contentType).toBe('multipart/form-data; boundary=batas');
    const text = new TextDecoder('latin1').decode(body);
    expect(text).toBe('--batas\r\nContent-Disposition: form-data; name="photo"; filename="laporan.jpg"\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8\xff\r\n--batas--\r\n');
  });

  test('foto dikirim sebagai byte dengan Content-Type multipart, tanpa FormData', async () => {
    const client = fakeClient({ 'POST /road-reports/r1/photo': { report_id: 'r1', bytes: 3 } });
    const api = createRuasApi({ client, session: fakeSession() });
    await api.uploadReportPhoto('r1', { uri: 'file:///foto.jpg' }, async () => new Uint8Array([1, 2, 3]).buffer);
    const options = client.request.mock.calls[0][1];
    expect(options.binary).toBeInstanceOf(Uint8Array);
    expect(options.multipart).toBeUndefined();
    expect(options.headers['Content-Type']).toMatch(/^multipart\/form-data; boundary=ruas-/);
  });
});
