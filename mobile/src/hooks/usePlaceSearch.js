import { useEffect, useRef, useState } from 'react';
import { ruas } from '../services';

const AUTOCOMPLETE_MIN = 3;
const AUTOCOMPLETE_DELAY_MS = 400;

/**
 * Pencarian tempat (jalan, kawasan, landmark): saran saat mengetik dari /places/autocomplete, dan cari
 * penuh dengan Enter lewat /places/search. Hanya hasil ketikan terakhir yang ditampilkan.
 */
export function usePlaceSearch({ enabled = true, near } = {}) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const version = useRef(0);

  useEffect(() => {
    if (!enabled) return undefined;
    const text = query.trim();
    const current = ++version.current;
    if (text.length < AUTOCOMPLETE_MIN) { setResults(null); setBusy(false); setMessage(''); return undefined; }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setBusy(true);
      ruas.autocompletePlaces(text, near, controller.signal)
        .then(places => { if (current === version.current) { setResults(places); setMessage(places.length ? '' : 'Tempat belum ditemukan. Lanjutkan mengetik.'); } })
        .catch(error => { if (current === version.current && error?.name !== 'AbortError') setMessage(error.message); })
        .finally(() => { if (current === version.current) setBusy(false); });
    }, AUTOCOMPLETE_DELAY_MS);
    return () => { clearTimeout(timer); controller.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, enabled]);

  function submit() {
    if (!enabled) return;
    if (query.trim().length < 2) { setMessage('Ketik minimal 2 huruf.'); return; }
    const current = ++version.current;
    setBusy(true);
    ruas.searchPlaces(query, near)
      .then(places => { if (current === version.current) { setResults(places); setMessage(places.length ? '' : 'Tempat tidak ditemukan. Coba nama lain.'); } })
      .catch(error => { if (current === version.current) setMessage(error.message); })
      .finally(() => { if (current === version.current) setBusy(false); });
  }

  function clear() {
    version.current += 1;
    setQuery('');
    setResults(null);
    setMessage('');
    setBusy(false);
  }

  return { query, setQuery, results, setResults, busy, message, submit, clear };
}
