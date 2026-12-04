// Base URL tiap layanan sudah memuat prefix /api, misalnya https://antislop.stei.fun/api.
// Expo hanya menyisipkan EXPO_PUBLIC_* yang dibaca secara statis, jadi tiap variabel ditulis lengkap.
const clean = value => (value || '').trim().replace(/\/+$/, '');

export const apiBaseUrls = {
  ruas: clean(process.env.EXPO_PUBLIC_RUAS_API_BASE_URL),
  integration: clean(process.env.EXPO_PUBLIC_INTEGRATION_API_BASE_URL),
  trainTracker: clean(process.env.EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL),
};

export const serviceNames = { ruas: 'RUAS', integration: 'Layanan sertifikasi', trainTracker: 'TrainTracker' };

export const REQUEST_TIMEOUT_MS = 15000;
