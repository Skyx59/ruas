import { ApiError } from './createApiClient';

// Layanan integrasi RUAS: Sertifikasi Pelapor lewat LumiSeal. Pelapor menjelaskan Panduan
// Pelaporan RUAS kepada murid AI LumiSeal ("Lumi"); layanan integrasi menyimpan transkrip,
// meminta penilaian LumiSeal, dan meneruskan skor ke core RUAS. Memakai token akses RUAS yang sama.
// Skor tidak pernah dikirim dari aplikasi: server yang meminta penilaian atas transkrip tersimpan.

const SERVICE = 'Layanan sertifikasi';

function invalid() {
  return new ApiError('Respons layanan sertifikasi tidak valid.', { service: SERVICE, code: 'INVALID_RESPONSE' });
}

export function sessionFrom(value) {
  if (!value?.session_id || !Array.isArray(value.messages)) throw invalid();
  return {
    sessionId: value.session_id,
    guideVersion: value.guide_version,
    status: value.status,
    topic: value.topic,
    objectives: value.objectives,
    messages: value.messages.map(message => ({
      id: message.id, sender: message.sender, text: message.text, createdAt: message.created_at, replyType: message.reply_type || null,
    })),
    explanations: value.explanations ?? 0,
    maxExplanations: value.max_explanations ?? null,
    minExplanationsToFinish: value.min_explanations_to_finish ?? null,
    createdAt: value.created_at || null,
  };
}

export function finishFrom(value) {
  if (!value?.session || !value.certification || !value.feedback) throw invalid();
  const { certification, feedback } = value;
  return {
    session: sessionFrom(value.session),
    certification: {
      score: certification.score, passed: certification.passed === true, completedAt: certification.completed_at,
      tier: certification.tier, guideVersion: certification.guide_version,
    },
    feedback: {
      overall: feedback.overall,
      conceptualAccuracy: feedback.conceptual_accuracy ?? null,
      completeness: feedback.completeness ?? null,
      clarity: feedback.clarity ?? null,
      useOfExamples: feedback.use_of_examples ?? null,
      misconceptions: feedback.misconceptions || [],
      conceptsToImprove: feedback.concepts_to_improve || [],
      recommendations: feedback.recommendations || [],
    },
  };
}

/** Pesan 409 dari layanan integrasi, dalam Bahasa Indonesia. */
function explainConflict(error) {
  const text = error?.serverMessage || '';
  if (text.includes('already certified')) return 'Akun Anda sudah tersertifikasi untuk versi panduan ini.';
  if (text.includes('can be retried')) return 'Percobaan berikutnya belum bisa dimulai. Tunggu 24 jam setelah percobaan yang gagal.';
  if (text.includes('already finished')) return 'Sesi ini sudah selesai dinilai.';
  if (text.includes('limit')) return 'Batas penjelasan untuk sesi ini sudah tercapai. Selesaikan sesi untuk dinilai.';
  if (text.includes('at least')) return 'Kirim lebih banyak penjelasan sebelum menyelesaikan sesi.';
  if (text.includes('changed meanwhile')) return 'Sesi berubah di perangkat lain. Muat ulang lalu coba lagi.';
  return text || 'Permintaan bertentangan dengan keadaan sesi saat ini.';
}

export function createIntegrationClient({ client, session }) {
  const authed = async (path, options = {}) => {
    try {
      return await session.authorized(token => client.request(path, { ...options, headers: { Authorization: `Bearer ${token}` } }));
    } catch (error) {
      if (error?.status === 409) error.message = explainConflict(error);
      if (error?.status === 502) error.message = 'LumiSeal memberi respons yang tidak dikenali. Coba lagi nanti.';
      throw error;
    }
  };
  const path = id => `/certifications/sessions/${encodeURIComponent(id)}`;
  return {
    configured: client.configured,
    startCertification: async () => sessionFrom(await authed('/certifications/sessions', { method: 'POST' })),
    getCertification: async id => sessionFrom(await authed(path(id))),
    sendExplanation: async (id, text) => sessionFrom(await authed(`${path(id)}/messages`, { method: 'POST', json: { text: text.trim() }, timeoutMs: 30000 })),
    finishCertification: async id => finishFrom(await authed(`${path(id)}/finish`, { method: 'POST', timeoutMs: 30000 })),
  };
}
