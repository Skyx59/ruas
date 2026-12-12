import { createContext, useCallback, useEffect, useRef, useState } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { onSessionExpired, ruas, trainTracker } from '../services';
import { getDeviceLocation } from '../services/deviceLocation';

export const AppContext = createContext(null);

const emptyPoint = () => ({ label: '', coordinate: null });
const ACTIVE_ROUTE_KEY = 'ruas.activeRoute.v1';
const ACTIVE_ROUTE_MAX_AGE_MS = 12 * 3600_000; // nilai awal usulan: rute aktif lama tidak dipulihkan

/**
 * State bersama antarlayar: sesi RUAS, profil, status tautan TrainTracker, perjalanan yang sedang
 * disusun, rute aktif, dan lokasi perangkat. Data per layar dimuat oleh layar itu sendiri (useResource).
 */
export function AppProvider({ children }) {
  const [authState, setAuthState] = useState('restoring');
  // Tamu: memakai fitur publik (peta, cuaca, rute) tanpa akun, dipilih dari layar Login.
  const [guest, setGuest] = useState(false);
  const [account, setAccount] = useState(null);
  const [profile, setProfile] = useState(null);
  const [profileError, setProfileError] = useState(null);
  const [sessionNotice, setSessionNotice] = useState('');
  const [trainTrackerLinked, setTrainTrackerLinked] = useState(false);
  const [trip, setTrip] = useState({ origin: emptyPoint(), destination: emptyPoint() });
  const [travelMode, setTravelMode] = useState('driving');
  const [preference, setPreference] = useState('balanced');
  const [departAt, setDepartAt] = useState(null);
  const [activeRoute, setActiveRouteState] = useState(null);
  const [deviceLocation, setDeviceLocation] = useState(null);
  const [locationMessage, setLocationMessage] = useState('');
  const [reportLocation, setReportLocation] = useState(null);
  const [runLocation, setRunLocation] = useState(null);
  const sessionVersion = useRef(0);
  const accountId = useRef(null);
  // Akun pemilik rute aktif. Karena login wajib setiap aplikasi dibuka, rute aktif dipertahankan bila
  // yang masuk lagi adalah akun yang sama, dan dihapus bila akun lain yang masuk.
  const routeOwner = useRef(null);
  useEffect(() => { accountId.current = account?.id ?? null; }, [account]);

  const refreshProfile = useCallback(async () => {
    const version = sessionVersion.current;
    try {
      const value = await ruas.profile();
      if (version !== sessionVersion.current) return null;
      setProfile(value);
      setAccount(value.account);
      setProfileError(null);
      return value;
    } catch (error) {
      if (version === sessionVersion.current) setProfileError(error);
      throw error;
    }
  }, []);

  /** Rute aktif disimpan di perangkat agar tetap ada setelah aplikasi dibuka ulang. */
  const setActiveRoute = useCallback(route => {
    setActiveRouteState(route);
    routeOwner.current = route ? accountId.current : null;
    (route ? AsyncStorage.setItem(ACTIVE_ROUTE_KEY, JSON.stringify({ route, savedAt: Date.now(), ownerId: accountId.current })) : AsyncStorage.removeItem(ACTIVE_ROUTE_KEY)).catch(() => {});
  }, []);

  useEffect(() => {
    AsyncStorage.getItem(ACTIVE_ROUTE_KEY).then(raw => {
      const stored = raw ? JSON.parse(raw) : null;
      const otherAccount = stored?.ownerId && accountId.current && stored.ownerId !== accountId.current;
      if (stored?.route && Date.now() - stored.savedAt < ACTIVE_ROUTE_MAX_AGE_MS && !otherAccount) {
        routeOwner.current = stored.ownerId ?? null;
        setActiveRouteState(previous => previous || stored.route);
      }
      else if (stored) AsyncStorage.removeItem(ACTIVE_ROUTE_KEY).catch(() => {});
    }).catch(() => {});
  }, []);

  /** Memutus tautan TrainTracker milik sesi RUAS yang berakhir (keluar, sesi kedaluwarsa). */
  const dropTrainTracker = useCallback(() => {
    trainTracker.unlink().catch(() => {});
    setTrainTrackerLinked(false);
  }, []);

  const resetAccountState = useCallback(({ keepRoute = false } = {}) => {
    sessionVersion.current += 1;
    setAccount(null);
    setProfile(null);
    setProfileError(null);
    if (!keepRoute) setActiveRoute(null);
  }, [setActiveRoute]);

  /** Setelah masuk: rute aktif milik akun lain dihapus; rute yang dibuat sebelum masuk (tamu) diambil alih. */
  const claimActiveRoute = useCallback(signedIn => {
    accountId.current = signedIn.id;
    if (routeOwner.current && routeOwner.current !== signedIn.id) setActiveRoute(null);
    else setActiveRouteState(current => {
      if (current) {
        routeOwner.current = signedIn.id;
        AsyncStorage.setItem(ACTIVE_ROUTE_KEY, JSON.stringify({ route: current, savedAt: Date.now(), ownerId: signedIn.id })).catch(() => {});
      }
      return current;
    });
  }, [setActiveRoute]);

  useEffect(() => {
    let current = true;
    (async () => {
      try {
        const restored = await ruas.restore();
        if (!current) return;
        if (restored) claimActiveRoute(restored);
        setAccount(restored);
        setAuthState(restored ? 'signedIn' : 'signedOut');
        if (restored) refreshProfile().catch(() => {});
      } catch {
        // Sesi tersimpan tetap ada bila RUAS sementara tidak bisa dihubungi; layar meminta masuk ulang bila perlu.
        if (current) setAuthState('signedOut');
      }
      try { if (current) setTrainTrackerLinked(await trainTracker.isLinked()); } catch { /* SecureStore tidak tersedia */ }
    })();
    const unsubscribe = onSessionExpired(service => {
      if (service === 'ruas') {
        dropTrainTracker();
        resetAccountState();
        setAuthState('signedOut');
        setSessionNotice('Sesi RUAS berakhir. Silakan masuk kembali.');
      } else {
        setTrainTrackerLinked(false);
      }
    });
    return () => { current = false; unsubscribe(); };
  }, [refreshProfile, resetAccountState, dropTrainTracker, claimActiveRoute]);

  const locate = useCallback(async () => {
    try {
      const point = await getDeviceLocation();
      setDeviceLocation(point);
      setLocationMessage('');
      setTrip(previous => (previous.origin.coordinate ? previous : { ...previous, origin: point }));
      return point;
    } catch (error) {
      setLocationMessage(error.message);
      throw error;
    }
  }, []);

  useEffect(() => { locate().catch(() => {}); }, [locate]);

  async function login(values) {
    const signedIn = await ruas.login(values);
    resetAccountState({ keepRoute: true });
    claimActiveRoute(signedIn);
    setAccount(signedIn);
    setAuthState('signedIn');
    setGuest(false);
    setSessionNotice('');
    refreshProfile().catch(() => {});
    return signedIn;
  }

  async function register(values) {
    const signedIn = await ruas.register(values);
    resetAccountState({ keepRoute: true });
    claimActiveRoute(signedIn);
    setAccount(signedIn);
    setAuthState('signedIn');
    setGuest(false);
    setSessionNotice('');
    refreshProfile().catch(() => {});
    return signedIn;
  }

  async function logout() {
    try {
      await ruas.logout();
    } finally {
      dropTrainTracker();
      resetAccountState();
      setGuest(false);
      setAuthState('signedOut');
    }
  }

  async function updateDisplayName(name) {
    const updated = await ruas.updateDisplayName(name);
    setAccount(updated);
    setProfile(previous => (previous ? { ...previous, account: updated } : previous));
    return updated;
  }

  /**
   * Server mencabut semua refresh token setelah password diganti. Aplikasi langsung masuk lagi dengan
   * password baru, sehingga rute aktif, perjalanan, dan isian lain tidak hilang. Perangkat lain keluar.
   */
  async function changePassword(values) {
    const email = account?.email;
    await ruas.changePassword(values);
    try {
      const signedIn = await ruas.login({ email, password: values.newPassword });
      setAccount(signedIn);
      refreshProfile().catch(() => {});
    } catch {
      dropTrainTracker();
      resetAccountState();
      setAuthState('signedOut');
      setSessionNotice('Password berhasil diganti. Masuk lagi dengan password baru.');
    }
  }

  /** Tautan TrainTracker milik sesi RUAS yang sedang berjalan; diputus saat sesi itu berakhir. */
  async function unlinkTrainTracker() {
    await trainTracker.unlink();
    setTrainTrackerLinked(false);
  }

  async function linkTrainTracker(values) {
    await trainTracker.link(values);
    setTrainTrackerLinked(true);
  }

  function updateTrip(key, point) {
    if (!['origin', 'destination'].includes(key)) return;
    setTrip(previous => ({ ...previous, [key]: point }));
  }

  function swapTrip() {
    setTrip(previous => ({ origin: previous.destination, destination: previous.origin }));
  }

  function applySavedRoute(saved) {
    setTrip({ origin: saved.origin, destination: saved.destination });
    setTravelMode(saved.mode);
    setPreference(saved.preference);
    setDepartAt(null);
  }

  return (
    <AppContext.Provider value={{
      authState, account, profile, profileError, refreshProfile, sessionNotice, setSessionNotice,
      signedIn: authState === 'signedIn' && Boolean(account), isAdmin: account?.role === 'ADMIN',
      plan: profile?.plan?.code || 'gratis',
      login, register, logout, updateDisplayName, changePassword,
      guest, continueAsGuest: () => setGuest(true),
      trainTrackerLinked, linkTrainTracker, unlinkTrainTracker,
      trip, updateTrip, swapTrip, applySavedRoute,
      travelMode, setTravelMode, preference, setPreference, departAt, setDepartAt,
      activeRoute, setActiveRoute,
      deviceLocation, locationMessage, locate,
      reportLocation, setReportLocation, runLocation, setRunLocation,
    }}>
      {children}
    </AppContext.Provider>
  );
}
