import { REQUEST_TIMEOUT_MS } from './config';

/** Error dari layanan mana pun, dengan pesan Bahasa Indonesia untuk layar. */
export class ApiError extends Error {
  constructor(message, { service, status = null, code = null, issues = null, retryAfter = null, serverMessage = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.service = service;
    this.status = status;
    this.code = code;
    this.issues = issues;
    this.retryAfter = retryAfter;
    this.serverMessage = serverMessage;
  }
}

/** Layanan tidak bisa dipakai saat ini: belum dikonfigurasi, kontrak belum tersedia, mati, atau tidak terjangkau. */
export function isUnavailable(error) {
  return Boolean(error && (error.code === 'CONTRACT_UNAVAILABLE' || error.code === 'NOT_CONFIGURED'
    || error.code === 'NETWORK_UNAVAILABLE' || error.code === 'REQUEST_TIMEOUT' || error.status === 503 || error.status === 502));
}

export function waitLabel(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) return 'beberapa saat lagi';
  if (seconds < 60) return `${Math.ceil(seconds)} detik lagi`;
  return `${Math.ceil(seconds / 60)} menit lagi`;
}

function messageFor(status, code, service, retryAfter) {
  if (code === 'CONTRACT_UNAVAILABLE') return `${service} belum tersedia untuk fitur ini.`;
  switch (status) {
    case 400: return 'Permintaan tidak valid.';
    case 401: return 'Sesi Anda berakhir. Masuk kembali.';
    case 403: return 'Anda tidak memiliki akses untuk tindakan ini.';
    case 404: return 'Data tidak ditemukan.';
    case 409: return 'Permintaan bertentangan dengan data saat ini.';
    case 413: return 'Ukuran data terlalu besar.';
    case 422: return 'Data belum sesuai. Periksa kembali isian Anda.';
    case 429: return `Terlalu banyak permintaan. Coba lagi ${waitLabel(retryAfter)}.`;
    case 502:
    case 503: return `${service} sedang tidak tersedia. Coba lagi nanti.`;
    default: return status >= 500 ? `${service} sedang bermasalah. Coba lagi nanti.` : `${service} menolak permintaan (HTTP ${status}).`;
  }
}

function retryAfterSeconds(response) {
  const value = response.headers?.get?.('Retry-After');
  if (!value) return null;
  const seconds = Number(value);
  if (Number.isFinite(seconds)) return seconds;
  const date = Date.parse(value);
  return Number.isFinite(date) ? Math.max(0, (date - Date.now()) / 1000) : null;
}

function encodeForm(values) {
  return Object.entries(values).map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`).join('&');
}

/**
 * Client HTTP satu layanan. Path selalu relatif terhadap base URL (yang sudah memuat /api),
 * sehingga request tidak bisa diarahkan ke host lain. Mengembalikan JSON, atau null untuk 204.
 */
export function createApiClient(baseUrl, serviceName) {
  return {
    serviceName,
    configured: Boolean(baseUrl),
    async request(path, options = {}) {
      if (!baseUrl) throw new ApiError(`Base URL ${serviceName} belum dikonfigurasi.`, { service: serviceName, code: 'NOT_CONFIGURED' });
      const base = new URL(baseUrl);
      if (!['http:', 'https:'].includes(base.protocol) || base.username || base.password || base.search || base.hash) {
        throw new ApiError(`Base URL ${serviceName} harus berupa URL HTTP(S) tanpa kredensial, query, atau fragment.`, { service: serviceName, code: 'NOT_CONFIGURED' });
      }
      if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//') || path.includes('\\')) {
        throw new Error('Path API harus relatif terhadap base URL dan diawali satu garis miring.');
      }
      const { method = 'GET', headers = {}, json, form, multipart, binary, query, timeoutMs = REQUEST_TIMEOUT_MS, signal } = options;
      if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) throw new Error('Batas waktu request harus positif.');
      const search = query ? Object.entries(query).filter(([, value]) => value !== undefined && value !== null && value !== '')
        .flatMap(([key, value]) => (Array.isArray(value) ? value : [value]).map(item => `${encodeURIComponent(key)}=${encodeURIComponent(item)}`)).join('&') : '';
      const init = { method, headers: { Accept: 'application/json', ...headers } };
      if (json !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(json); }
      else if (form !== undefined) { init.headers['Content-Type'] = 'application/x-www-form-urlencoded'; init.body = encodeForm(form); }
      // FormData: Content-Type beserta boundary diisi fetch sendiri.
      else if (multipart !== undefined) init.body = multipart;
      // Body byte yang sudah jadi (mis. multipart buatan sendiri); Content-Type diberikan pemanggil lewat headers.
      else if (binary !== undefined) init.body = binary;

      const controller = new AbortController();
      const cancel = () => controller.abort();
      if (signal?.aborted) cancel();
      else signal?.addEventListener?.('abort', cancel, { once: true });
      let timedOut = false;
      const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeoutMs);
      let response;
      try {
        response = await fetch(`${baseUrl}${path}${search ? `?${search}` : ''}`, { ...init, signal: controller.signal });
      } catch (cause) {
        if (timedOut) throw new ApiError(`${serviceName} belum merespons setelah ${Math.round(timeoutMs / 1000)} detik.`, { service: serviceName, code: 'REQUEST_TIMEOUT' });
        if (cause?.name === 'AbortError') throw cause;
        throw new ApiError(`${serviceName} tidak dapat dihubungi. Periksa koneksi Anda.`, { service: serviceName, code: 'NETWORK_UNAVAILABLE' });
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener?.('abort', cancel);
      }
      if (response.status === 204) return null;
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      if (!response.ok) {
        const detail = body?.error || {};
        const retryAfter = retryAfterSeconds(response);
        throw new ApiError(messageFor(response.status, detail.code, serviceName, retryAfter), {
          service: serviceName, status: response.status, code: detail.code || null,
          issues: detail.issues || detail.details || null, retryAfter, serverMessage: detail.message || null,
        });
      }
      return body;
    },
  };
}
