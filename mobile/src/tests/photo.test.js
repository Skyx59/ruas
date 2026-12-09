jest.mock('expo-image-manipulator', () => ({ manipulateAsync: jest.fn(), SaveFormat: { JPEG: 'jpeg' } }));

import { compressPhoto, PHOTO_MAX_BYTES } from '../utils/photo';

describe('kompresi foto laporan (≤ 500 KB)', () => {
  test('berhenti pada percobaan pertama yang ukurannya cukup', async () => {
    const manipulate = jest.fn(async (uri, actions, options) => ({ uri: `hasil-${options.compress}`, width: 1600, height: 1200 }));
    const sizes = { 'hasil-0.7': 900 * 1024, 'hasil-0.6': 480 * 1024 };
    const result = await compressPhoto({ uri: 'asli.jpg', width: 4000, height: 3000 }, { manipulate, measure: async uri => sizes[uri] });
    expect(result).toEqual({ uri: 'hasil-0.6', bytes: 480 * 1024, width: 1600, height: 1200 });
    expect(manipulate).toHaveBeenCalledTimes(2);
    expect(manipulate.mock.calls[0][1]).toEqual([{ resize: { width: 1600 } }]);
    expect(manipulate.mock.calls[0][2]).toEqual({ compress: 0.7, format: 'jpeg' });
  });

  test('foto kecil tidak diperbesar', async () => {
    const manipulate = jest.fn(async () => ({ uri: 'kecil', width: 600, height: 400 }));
    await compressPhoto({ uri: 'asli.jpg', width: 600, height: 400 }, { manipulate, measure: async () => 100 * 1024 });
    expect(manipulate.mock.calls[0][1]).toEqual([]);
  });

  test('gagal dengan pesan jelas bila tetap di atas batas', async () => {
    const manipulate = jest.fn(async () => ({ uri: 'besar', width: 640, height: 480 }));
    await expect(compressPhoto({ uri: 'asli.jpg', width: 5000 }, { manipulate, measure: async () => PHOTO_MAX_BYTES + 1 })).rejects.toThrow('terlalu besar');
    expect(manipulate).toHaveBeenCalledTimes(5);
  });
});
