import { useCallback, useRef } from 'react';
import { useFocusEffect } from '@react-navigation/native';

/**
 * Menjalankan `reload` setiap kali layar kembali dibuka (bukan saat pertama tampil). Layar tab tetap
 * hidup di latar belakang, jadi tanpa ini data seperti laporan baru baru muncul setelah keluar-masuk akun.
 */
export function useReloadOnFocus(reload) {
  const first = useRef(true);
  const latest = useRef(reload);
  latest.current = reload;
  useFocusEffect(useCallback(() => {
    if (first.current) { first.current = false; return; }
    latest.current();
  }, []));
}
