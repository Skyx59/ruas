import { distanceMeters } from '../utils/geo';

describe('jarak untuk aturan saksi', () => {
  test('haversine sesuai jarak nyata dalam toleransi 1 m', () => {
    const origin = { latitude: -6.9147, longitude: 107.6098 };
    // 300 m ke utara: 300 / 111 195 derajat lintang
    expect(distanceMeters(origin, { latitude: origin.latitude + 300 / 111195, longitude: origin.longitude })).toBeCloseTo(300, 0);
    expect(distanceMeters(origin, origin)).toBe(0);
  });
});
