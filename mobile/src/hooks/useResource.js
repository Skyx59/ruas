import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Memuat data untuk satu layar. Status: idle, loading, ready, atau error.
 * Data lama tetap ditampilkan saat memuat ulang; hasil permintaan lama diabaikan.
 */
export function useResource(loader, deps = [], { enabled = true } = {}) {
  const [state, setState] = useState({ status: enabled ? 'loading' : 'idle', data: undefined, error: null });
  const version = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(loader, deps);

  const reload = useCallback(async () => {
    if (!enabled) return;
    const current = ++version.current;
    setState(previous => ({ ...previous, status: 'loading', error: null }));
    try {
      const data = await load();
      if (current === version.current) setState({ status: 'ready', data, error: null });
    } catch (error) {
      if (current === version.current) setState(previous => ({ ...previous, status: 'error', error }));
    }
  }, [load, enabled]);

  useEffect(() => {
    if (enabled) reload();
    else setState({ status: 'idle', data: undefined, error: null });
    return () => { version.current += 1; };
  }, [reload, enabled]);

  const setData = useCallback(update => setState(previous => ({ ...previous, data: typeof update === 'function' ? update(previous.data) : update })), []);
  return { ...state, reload, setData, loading: state.status === 'loading' };
}
