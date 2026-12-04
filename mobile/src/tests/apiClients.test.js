import { ApiError, createApiClient, isUnavailable } from '../services/createApiClient';

function jsonResponse(status, body, headers = {}) {
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: { get: name => headers[name] ?? null },
    json: async () => {
      if (body === undefined) throw new Error('no body');
      return body;
    },
  };
}

describe('createApiClient', () => {
  const originalFetch = global.fetch;
  beforeEach(() => { global.fetch = jest.fn(); });
  afterEach(() => { global.fetch = originalFetch; jest.useRealTimers(); });

  test.each(['RUAS', 'TrainTracker', 'Layanan sertifikasi'])('%s menolak request sebelum base URL dikonfigurasi', async name => {
    const client = createApiClient('', name);
    await expect(client.request('/health')).rejects.toMatchObject({ code: 'NOT_CONFIGURED' });
    expect(client.configured).toBe(false);
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test.each(['https://other.invalid/', '//other.invalid/', '/\\other.invalid/'])('menolak path lintas layanan: %s', async path => {
    await expect(createApiClient('https://service.invalid/api', 'Test').request(path)).rejects.toThrow('Path API');
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test.each(['file:///local', 'https://user:secret@service.invalid', 'https://service.invalid?token=value'])('menolak base URL tidak sesuai: %s', async baseUrl => {
    await expect(createApiClient(baseUrl, 'Test').request('/')).rejects.toThrow('Base URL');
    expect(global.fetch).not.toHaveBeenCalled();
  });

  test('menggabungkan base URL ber-prefix /api, query, dan body JSON', async () => {
    global.fetch.mockResolvedValue(jsonResponse(200, { ok: true }));
    const client = createApiClient('https://antislop.stei.fun/api', 'RUAS');
    await expect(client.request('/incidents', { method: 'POST', json: { a: 1 }, query: { lat: -6.9, status: ['unconfirmed', 'confirmed'], type: undefined } })).resolves.toEqual({ ok: true });
    const [url, init] = global.fetch.mock.calls[0];
    expect(url).toBe('https://antislop.stei.fun/api/incidents?lat=-6.9&status=unconfirmed&status=confirmed');
    expect(init.method).toBe('POST');
    expect(init.headers['Content-Type']).toBe('application/json');
    expect(init.body).toBe('{"a":1}');
  });

  test('mengirim form login sebagai x-www-form-urlencoded', async () => {
    global.fetch.mockResolvedValue(jsonResponse(200, {}));
    await createApiClient('https://x.invalid/api', 'RUAS').request('/auth/token', { method: 'POST', form: { username: 'a@b.id', password: 'p&q=r' } });
    const [, init] = global.fetch.mock.calls[0];
    expect(init.headers['Content-Type']).toBe('application/x-www-form-urlencoded');
    expect(init.body).toBe('username=a%40b.id&password=p%26q%3Dr');
  });

  test('204 mengembalikan null', async () => {
    global.fetch.mockResolvedValue(jsonResponse(204));
    await expect(createApiClient('https://x.invalid/api', 'RUAS').request('/auth/logout', { method: 'POST' })).resolves.toBeNull();
  });

  test('error RUAS dipetakan ke pesan Indonesia dengan kode, issues, dan pesan server', async () => {
    global.fetch.mockResolvedValue(jsonResponse(422, { error: { code: 'validation_error', message: 'Invalid request.', issues: [{ loc: ['body', 'email'] }] } }));
    const error = await createApiClient('https://x.invalid/api', 'RUAS').request('/auth/register').catch(caught => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: 'validation_error', serverMessage: 'Invalid request.', message: 'Data belum sesuai. Periksa kembali isian Anda.' });
    expect(error.issues).toHaveLength(1);
  });

  test('429 membaca Retry-After', async () => {
    global.fetch.mockResolvedValue(jsonResponse(429, { error: { code: 'too_many_requests', message: 'Slow down' } }, { 'Retry-After': '120' }));
    const error = await createApiClient('https://x.invalid/api', 'RUAS').request('/auth/token').catch(caught => caught);
    expect(error.retryAfter).toBe(120);
    expect(error.message).toContain('2 menit lagi');
  });

  test('error TrainTracker memakai details sebagai issues', async () => {
    global.fetch.mockResolvedValue(jsonResponse(422, { error: { code: 'VALIDATION_ERROR', message: 'Data tidak valid', details: { email: 'Required' } } }));
    const error = await createApiClient('https://tt.invalid/api', 'TrainTracker').request('/auth/login').catch(caught => caught);
    expect(error.issues).toEqual({ email: 'Required' });
  });

  test('503 CONTRACT_UNAVAILABLE dianggap layanan tidak tersedia', async () => {
    global.fetch.mockResolvedValue(jsonResponse(503, { error: { code: 'CONTRACT_UNAVAILABLE', message: 'not configured' } }));
    const error = await createApiClient('https://int.invalid/api', 'Layanan sertifikasi').request('/certifications/sessions').catch(caught => caught);
    expect(error.code).toBe('CONTRACT_UNAVAILABLE');
    expect(isUnavailable(error)).toBe(true);
    expect(error.message).toBe('Layanan sertifikasi belum tersedia untuk fitur ini.');
  });

  test('gangguan jaringan menjadi NETWORK_UNAVAILABLE', async () => {
    global.fetch.mockRejectedValue(new TypeError('Network request failed'));
    const error = await createApiClient('https://x.invalid/api', 'RUAS').request('/health').catch(caught => caught);
    expect(error.code).toBe('NETWORK_UNAVAILABLE');
    expect(isUnavailable(error)).toBe(true);
  });

  test('timeout menjadi REQUEST_TIMEOUT', async () => {
    jest.useFakeTimers();
    global.fetch.mockImplementation((url, { signal }) => new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' })));
    }));
    const pending = createApiClient('https://x.invalid/api', 'RUAS').request('/routes/evaluate', { timeoutMs: 15000 }).catch(caught => caught);
    jest.advanceTimersByTime(15000);
    const error = await pending;
    expect(error.code).toBe('REQUEST_TIMEOUT');
    expect(error.message).toContain('15 detik');
  });
});
