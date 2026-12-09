import * as ImageManipulator from 'expo-image-manipulator';

// Foto laporan (P2): satu JPG, maksimal 500 KB. Foto dikompres di ponsel sebelum diunggah,
// dengan lebar dan kualitas yang diturunkan bertahap sampai ukurannya cukup.
export const PHOTO_MAX_BYTES = 500 * 1024;
const ATTEMPTS = [
  { width: 1600, compress: 0.7 },
  { width: 1280, compress: 0.6 },
  { width: 1024, compress: 0.5 },
  { width: 800, compress: 0.45 },
  { width: 640, compress: 0.4 },
];

async function sizeOf(uri, measure) {
  if (measure) return measure(uri);
  const blob = await (await fetch(uri)).blob();
  return blob.size;
}

/** JPG terkompres di bawah 500 KB: `{ uri, bytes, width, height }`. `manipulate` dan `measure` untuk tes. */
export async function compressPhoto(asset, { manipulate = ImageManipulator.manipulateAsync, measure } = {}) {
  for (const attempt of ATTEMPTS) {
    const resize = asset.width && asset.width > attempt.width ? [{ resize: { width: attempt.width } }] : [];
    const result = await manipulate(asset.uri, resize, { compress: attempt.compress, format: ImageManipulator.SaveFormat.JPEG });
    const bytes = await sizeOf(result.uri, measure);
    if (bytes <= PHOTO_MAX_BYTES) return { uri: result.uri, bytes, width: result.width, height: result.height };
  }
  throw new Error('Foto terlalu besar meski sudah dikompres. Pilih foto lain.');
}
