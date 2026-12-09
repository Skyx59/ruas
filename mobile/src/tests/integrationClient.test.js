import { createIntegrationClient } from '../services/integrationClient';
import { ApiError } from '../services/createApiClient';

const sessionBody = {
  session_id: 'ruas-1', guide_version: '1.0', status: 'active', topic: 'Panduan Pelaporan RUAS versi 1.0', objectives: 'Tujuan',
  messages: [{ id: 'm0', sender: 'student', text: 'Halo! Aku Lumi.', created_at: '2026-12-09T10:00:00Z', reply_type: 'clarify' }],
  explanations: 0, max_explanations: 12, min_explanations_to_finish: 2, created_at: '2026-12-09T10:00:00Z',
};

function setup(handler) {
  const client = { configured: true, request: jest.fn(handler) };
  const session = { authorized: jest.fn(call => call('ruas-access')) };
  return { client, api: createIntegrationClient({ client, session }) };
}

describe('createIntegrationClient (sertifikasi lewat LumiSeal)', () => {
  test('mulai sesi memakai token RUAS dan memetakan transkrip', async () => {
    const { client, api } = setup(async () => sessionBody);
    const session = await api.startCertification();
    expect(client.request).toHaveBeenCalledWith('/certifications/sessions', { method: 'POST', headers: { Authorization: 'Bearer ruas-access' } });
    expect(session).toMatchObject({ sessionId: 'ruas-1', explanations: 0, maxExplanations: 12, minExplanationsToFinish: 2 });
    expect(session.messages[0]).toEqual({ id: 'm0', sender: 'student', text: 'Halo! Aku Lumi.', createdAt: '2026-12-09T10:00:00Z', replyType: 'clarify' });
  });

  test('penjelasan dikirim tanpa spasi tepi; skor tidak pernah dikirim dari aplikasi', async () => {
    const { client, api } = setup(async () => ({ ...sessionBody, explanations: 1 }));
    await api.sendExplanation('ruas-1', '  Banjir menutup jalan.  ');
    const [path, options] = client.request.mock.calls[0];
    expect(path).toBe('/certifications/sessions/ruas-1/messages');
    expect(options.json).toEqual({ text: 'Banjir menutup jalan.' });
    await api.finishCertification('ruas-1').catch(() => {});
    expect(client.request.mock.calls[1][1].json).toBeUndefined();
  });

  test('hasil penilaian memuat keputusan core dan masukan LumiSeal', async () => {
    const { api } = setup(async () => ({
      session: { ...sessionBody, status: 'completed', explanations: 2 },
      certification: { session_id: 'ruas-1', guide_version: '1.0', score: 85, passed: true, completed_at: '2026-12-09T10:05:00Z', tier: 'tersertifikasi' },
      feedback: { overall: 85, conceptual_accuracy: 77, completeness: 90, clarity: 72, use_of_examples: 100, misconceptions: [], concepts_to_improve: ['Kasus lanjutan'], recommendations: ['Pertahankan'] },
    }));
    const result = await api.finishCertification('ruas-1');
    expect(result.certification).toMatchObject({ score: 85, passed: true, tier: 'tersertifikasi' });
    expect(result.feedback).toMatchObject({ overall: 85, useOfExamples: 100, conceptsToImprove: ['Kasus lanjutan'] });
    expect(result.session.status).toBe('completed');
  });

  test.each([
    ['This account is already certified for the current guide version.', 'sudah tersertifikasi'],
    ['A failed attempt can be retried after 2026-12-10T10:00:00+00:00.', '24 jam'],
    ['Send at least 2 explanations before finishing.', 'lebih banyak penjelasan'],
    ['The explanation limit for this session is reached; finish the session to be assessed.', 'Batas penjelasan'],
  ])('409 "%s" dijelaskan dalam Bahasa Indonesia', async (serverMessage, expected) => {
    const { api } = setup(async () => { throw new ApiError('x', { status: 409, serverMessage }); });
    await expect(api.startCertification()).rejects.toThrow(expected);
  });

  test('respons tanpa transkrip ditolak', async () => {
    const { api } = setup(async () => ({ session_id: 'ruas-1' }));
    await expect(api.startCertification()).rejects.toMatchObject({ code: 'INVALID_RESPONSE' });
  });
});
