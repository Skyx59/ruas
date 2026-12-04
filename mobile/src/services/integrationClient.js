import { ApiError } from './createApiClient';

// Layanan integrasi RUAS (sertifikasi pelapor lewat LumiSeal). Memakai token akses RUAS yang sama;
// layanan itu memvalidasinya ke core. Selama kontrak LumiSeal belum ada, layanan menjawab
// 503 CONTRACT_UNAVAILABLE dan layar menampilkan banner layanan mitra tidak tersedia.

function sessionFrom(value) {
  if (!value?.session_id || !value.session_url) throw new ApiError('Respons sesi sertifikasi tidak valid.', { service: 'Layanan sertifikasi', code: 'INVALID_RESPONSE' });
  const certification = value.certification;
  return {
    sessionId: value.session_id,
    sessionUrl: value.session_url,
    guideVersion: value.guide_version,
    status: value.status || 'pending',
    createdAt: value.created_at || null,
    certification: certification ? {
      score: certification.score, passed: certification.passed === true, completedAt: certification.completed_at,
      tier: certification.tier, guideVersion: certification.guide_version,
    } : null,
  };
}

export function createIntegrationClient({ client, session }) {
  const authed = (path, options = {}) => session.authorized(token => client.request(path, { ...options, headers: { Authorization: `Bearer ${token}` } }));
  return {
    configured: client.configured,
    async startCertification() {
      try {
        return sessionFrom(await authed('/certifications/sessions', { method: 'POST' }));
      } catch (error) {
        if (error?.status === 409) error.message = error.serverMessage?.includes('already certified')
          ? 'Akun Anda sudah tersertifikasi untuk versi panduan ini.'
          : 'Percobaan berikutnya belum bisa dimulai. Tunggu 24 jam setelah percobaan yang gagal.';
        throw error;
      }
    },
    async certificationStatus(sessionId) {
      return sessionFrom(await authed(`/certifications/sessions/${encodeURIComponent(sessionId)}`));
    },
  };
}
