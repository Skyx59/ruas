import { ruas } from '../services';
import { useResource } from './useResource';

let cached = null;

/**
 * Aturan saksi di lokasi dari server (GET /road-reports/rules): radius, akurasi terburuk, umur
 * fix GPS. Dimuat sekali per sesi aplikasi. Bila gagal dimuat, aplikasi tidak menebak angkanya:
 * pemeriksaan di ponsel dilewati dan server tetap memutuskan.
 */
export function useWitnessRules() {
  return useResource(async () => {
    if (!cached) cached = ruas.witnessRules().catch(error => { cached = null; throw error; });
    return cached;
  }, []);
}
