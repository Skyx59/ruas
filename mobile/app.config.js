// Konfigurasi dinamis di atas app.json. Key Google Maps Android dibaca dari environment saat build
// (mobile/.env atau secret EAS) dan tidak pernah ditulis ke repo.
module.exports = ({ config }) => {
  const apiKey = process.env.GOOGLE_MAPS_ANDROID_API_KEY?.trim();
  if (!apiKey) return config;
  return {
    ...config,
    android: {
      ...config.android,
      config: { ...config.android?.config, googleMaps: { apiKey } },
    },
  };
};
