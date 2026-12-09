import { useEffect, useRef, useState } from 'react';
import { Platform, Pressable, StyleSheet, View } from 'react-native';
import DateTimePicker from '@react-native-community/datetimepicker';
import { AppText, Badge, Button, Card, Chips, Feedback, Header, Icon, Screen, Segmented, TextLink, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import LiveMap from '../components/LiveMap';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { preferenceLabels } from '../services/ruasAdapter';
import { formatDistance, formatDuration, formatTime } from '../utils/format';
import { validateTrip } from '../utils/validation';
import { theme } from '../theme';

const modes = [{ value: 'driving', label: 'Kendaraan', icon: 'mci:car' }, { value: 'foot', label: 'Jalan kaki', icon: 'mci:walk' }];
const SAVED_NAME_MAX = 60; // batas nama rute tersimpan di server
const preferences = ['fastest', 'balanced', 'safest'].map(value => ({ value, label: preferenceLabels[value] }));
const steps = [15, 30, 60];
const MAX_AHEAD_MS = 48 * 3600_000; // prakiraan cuaca hanya beberapa hari ke depan

const shortLabel = label => (label || '').split(',')[0].trim();
const near = (a, b) => Boolean(a && b) && Math.abs(a.latitude - b.latitude) < 1e-4 && Math.abs(a.longitude - b.longitude) < 1e-4;

/** Nama rute tersimpan dari bagian pertama alamat asal dan tujuan, maksimal 60 karakter. */
function savedName(trip) {
  const name = `${shortLabel(trip.origin.label) || 'Asal'} ke ${shortLabel(trip.destination.label) || 'Tujuan'}`;
  return name.length > SAVED_NAME_MAX ? `${name.slice(0, SAVED_NAME_MAX - 1).trimEnd()}…` : name;
}

function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function departLabel(departAt) {
  if (!departAt) return 'Sekarang';
  const at = new Date(departAt);
  return sameDay(at, new Date()) ? formatTime(at) : `Besok ${formatTime(at)}`;
}

/**
 * Jam berangkat: pilih jam persis lewat pemilih jam, atau tambah beberapa menit dari jam yang sedang
 * dipilih. Panel tetap terbuka sampai ditutup, jadi tambahan bisa diberikan berkali-kali.
 */
function DepartPanel({ departAt, onChange, onClose }) {
  const [picking, setPicking] = useState(false);
  // Tanpa jam pilihan, panel menampilkan jam saat ini dan ikut berjalan.
  const [clock, setClock] = useState(() => new Date());
  useEffect(() => {
    if (departAt) return undefined;
    const timer = setInterval(() => setClock(new Date()), 15_000);
    return () => clearInterval(timer);
  }, [departAt]);
  const base = departAt ? new Date(departAt) : new Date();
  function set(next) {
    const now = Date.now();
    const clamped = Math.min(Math.max(next.getTime(), now), now + MAX_AHEAD_MS);
    onChange(clamped - now < 60_000 ? null : new Date(clamped).toISOString());
  }
  function picked(event, value) {
    setPicking(Platform.OS === 'ios');
    if (event.type !== 'set' || !value) return;
    const next = new Date();
    next.setHours(value.getHours(), value.getMinutes(), 0, 0);
    if (next.getTime() < Date.now() - 60_000) next.setDate(next.getDate() + 1); // jam yang sudah lewat berarti besok
    set(next);
  }
  return <Card style={{ gap: 12 }}>
    <View style={layout.between}>
      <View>
        <AppText variant="tiny" color={theme.colors.muted}>Berangkat</AppText>
        <Pressable accessibilityRole="button" accessibilityLabel="Pilih jam berangkat" onPress={() => setPicking(true)} style={[layout.row, { gap: 6 }]}>
          <AppText variant="number" color={theme.colors.dark}>{departAt ? departLabel(departAt) : formatTime(clock)}</AppText>
          <Icon name="edit-2" size={15} color={theme.colors.primary} />
        </Pressable>
      </View>
      <TextLink onPress={onClose}>Selesai</TextLink>
    </View>
    <View style={[layout.row, { gap: 8 }]}>
      {steps.map(minutes => <Pressable key={minutes} accessibilityRole="button" onPress={() => set(new Date(base.getTime() + minutes * 60_000))} style={styles.step}>
        <AppText variant="tinyStrong" color={theme.colors.primary}>+{minutes >= 60 ? `${minutes / 60} jam` : `${minutes} mnt`}</AppText>
      </Pressable>)}
      <Pressable accessibilityRole="button" disabled={!departAt} onPress={() => onChange(null)} style={[styles.step, !departAt && { opacity: 0.45 }]}>
        <AppText variant="tinyStrong" color={theme.colors.text}>Sekarang</AppText>
      </Pressable>
    </View>
    {picking && <DateTimePicker value={base} mode="time" is24Hour display={Platform.OS === 'ios' ? 'spinner' : 'default'} onChange={picked} />}
  </Card>;
}

function TripCard({ trip, onEdit, onSwap }) {
  return <Card style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
    <View style={{ alignItems: 'center', alignSelf: 'stretch', paddingVertical: 6 }}>
      <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: theme.colors.dark }} />
      <View style={{ width: 2, flex: 1, backgroundColor: theme.colors.border, marginVertical: 3 }} />
      <Icon name="map-pin" size={13} color={theme.colors.danger} />
    </View>
    <View style={[layout.flex, { gap: 10 }]}>
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah asal" onPress={() => onEdit('origin')}><AppText variant="tiny" color={theme.colors.muted}>Dari</AppText><AppText variant="label" numberOfLines={1}>{trip.origin.label || 'Pilih asal'}</AppText></Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah tujuan" onPress={() => onEdit('destination')}><AppText variant="tiny" color={theme.colors.muted}>Ke</AppText><AppText variant="label" numberOfLines={1}>{trip.destination.label || 'Pilih tujuan'}</AppText></Pressable>
    </View>
    <Pressable accessibilityRole="button" accessibilityLabel="Tukar asal dan tujuan" onPress={onSwap} style={{ width: 40, height: 40, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.border, alignItems: 'center', justifyContent: 'center' }}><Icon name="repeat" size={18} color={theme.colors.dark} /></Pressable>
  </Card>;
}

function RouteCard({ route, recommended, selected, onPress }) {
  const warning = route.riskTone !== 'success';
  const tags = [recommended && 'Disarankan', route.fastest && 'Tercepat', route.safest && 'Paling aman', route.avoidsHazards && 'Memutar menghindari kejadian'].filter(Boolean);
  return <Pressable accessibilityRole="button" accessibilityState={{ selected }} accessibilityLabel={`${route.name}, ${formatDuration(route.etaSeconds)}, risiko ${route.riskLevel}`} onPress={onPress}>
    <Card style={[{ gap: 10 }, selected && styles.selectedCard]}>
      <View style={[layout.between, { alignItems: 'flex-start' }]}>
        <View style={[layout.flex, { gap: 2 }]}>
          <AppText variant="heading">{route.name}</AppText>
          {tags.length > 0 && <AppText variant="tiny" color={theme.colors.primary}>{tags.join(', ')}</AppText>}
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <AppText variant="number" color={theme.colors.dark}>{formatDuration(route.etaSeconds)}</AppText>
          <AppText variant="tiny" color={theme.colors.muted}>Tiba {formatTime(route.arrivalAt)}</AppText>
        </View>
      </View>
      <View style={layout.between}>
        <Badge tone={route.riskTone}>Risiko {route.riskLevel.toLowerCase()}</Badge>
        <AppText variant="caption" color={theme.colors.muted}>{formatDistance(route.distanceMeters)}</AppText>
      </View>
      {route.reasons[0] && <View style={[layout.row, { alignItems: 'flex-start', gap: 6 }]}>
        <Icon name={warning ? 'alert-triangle' : 'check-circle'} size={14} color={warning ? theme.colors.warningText : theme.colors.success} style={{ marginTop: 2 }} />
        <AppText variant="caption" style={layout.flex}>{route.reasons[0]}</AppText>
      </View>}
      {selected && route.reasons.slice(1).map(reason => <View key={reason} style={[layout.row, { alignItems: 'flex-start', gap: 6 }]}>
        <Icon name="info" size={14} color={theme.colors.muted} style={{ marginTop: 2 }} />
        <AppText variant="caption" color={theme.colors.muted} style={layout.flex}>{reason}</AppText>
      </View>)}
      {route.passesClosure && <AppText variant="caption" color={theme.colors.dangerText}>Rute ini melewati jalan yang tertutup.</AppText>}
    </Card>
  </Pressable>;
}

export default function RouteRecommendationScreen({ navigation }) {
  const { trip, swapTrip, travelMode, setTravelMode, preference, setPreference, departAt, setDepartAt, setActiveRoute, signedIn, plan, isAdmin } = useAppContext();
  const [selectedId, setSelectedId] = useState(null);
  const [showTimes, setShowTimes] = useState(false);
  const save = useAction();
  const personal = signedIn && !isAdmin;
  const savedRoutes = useResource(() => ruas.savedRoutes(), [personal], { enabled: personal });
  const savedMatch = savedRoutes.data?.items.find(item => near(item.origin.coordinate, trip.origin.coordinate)
    && near(item.destination.coordinate, trip.destination.coordinate) && item.mode === travelMode);
  const errors = validateTrip(trip);
  const ready = !Object.keys(errors).length;
  const key = [trip.origin.coordinate?.latitude, trip.origin.coordinate?.longitude, trip.destination.coordinate?.latitude, trip.destination.coordinate?.longitude, travelMode, preference, departAt];
  const evaluation = useResource(() => ruas.evaluateRoutes({ origin: trip.origin, destination: trip.destination, mode: travelMode, preference, departAt }), key, { enabled: ready });
  const routes = evaluation.data?.routes || [];
  const selected = routes.find(route => route.id === selectedId) || routes[0];

  function edit(selection) { navigation.navigate('PilihLokasi', { selection }); }
  // Jam berangkat tidak disimpan: kembali ke "Sekarang" saat asal atau tujuan berganti dan saat halaman ditutup.
  const tripKey = key.slice(0, 4).join(',');
  const firstTrip = useRef(true);
  useEffect(() => {
    if (firstTrip.current) { firstTrip.current = false; return; }
    setDepartAt(null);
  }, [tripKey]);
  // Pilihan halaman ini tidak dibawa ke pencarian berikutnya: saat halaman ditutup, kembali ke
  // Kendaraan, Seimbang, dan berangkat sekarang. Rute tersimpan mengisi pilihannya sendiri saat dibuka.
  useEffect(() => () => { setDepartAt(null); setTravelMode('driving'); setPreference('balanced'); }, [setDepartAt, setTravelMode, setPreference]);

  function changeDepart(value) { setDepartAt(value); }
  // Ikon simpan berlaku seperti bookmark: ketuk untuk menyimpan, ketuk lagi untuk menghapus dari Rute Saya.
  function toggleSaved() {
    if (!signedIn) return navigation.navigate('Login');
    save.run(() => (savedMatch
      ? ruas.deleteSavedRoute(savedMatch.id)
      : ruas.saveRoute({ name: savedName(trip), origin: trip.origin, destination: trip.destination, mode: travelMode, preference })), () => savedRoutes.reload());
  }
  function start() {
    setActiveRoute({ ...selected, trip, travelMode, preference });
    navigation.popTo('MainTabs', { screen: 'Home' });
  }

  return <Screen footer={selected ? <>
    <Feedback message={save.message} />
    <View style={layout.row}>
      {!isAdmin && <Pressable accessibilityRole="button" accessibilityLabel={savedMatch ? 'Hapus dari Rute Saya' : 'Simpan ke Rute Saya'} accessibilityState={{ selected: Boolean(savedMatch) }}
        disabled={save.busy} onPress={toggleSaved} style={styles.saveButton}>
        <Icon name={savedMatch ? 'mci:bookmark' : 'mci:bookmark-outline'} size={24} color={theme.colors.primary} />
      </Pressable>}
      <Button title="Mulai rute" onPress={start} style={layout.flex} />
    </View>
  </> : null}>
    <Header navigation={navigation} title="Rekomendasi Rute" subtitle="Dibandingkan dengan kondisi jalan terkini" />
    <TripCard trip={trip} onEdit={edit} onSwap={swapTrip} />
    <View style={layout.row}>
      <Segmented options={modes} value={travelMode} onChange={setTravelMode} />
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah jam berangkat" accessibilityState={{ expanded: showTimes }} onPress={() => setShowTimes(value => !value)}
        style={[styles.departPill, departAt && { borderColor: theme.colors.primary }]}>
        <Icon name="clock" size={16} color={departAt ? theme.colors.primary : theme.colors.dark} />
        <AppText variant="tinyStrong" color={departAt ? theme.colors.primary : theme.colors.text}>{departLabel(departAt)}</AppText>
      </Pressable>
    </View>
    {showTimes && <DepartPanel departAt={departAt} onChange={changeDepart} onClose={() => setShowTimes(false)} />}
    <Chips options={preferences} value={preference} onChange={setPreference} />

    {!ready ? <Card><AppText variant="caption" color={theme.colors.muted}>{Object.values(errors)[0]}</AppText><Button title="Pilih tujuan" small onPress={() => edit('destination')} /></Card>
      : evaluation.status === 'loading' && !evaluation.data ? <LoadingState message="Membandingkan rute dengan kondisi jalan…" height={260} />
        : evaluation.status === 'error' && !evaluation.data ? <ErrorState error={evaluation.error} title="Rute belum bisa dimuat" onRetry={evaluation.reload} />
          : evaluation.data && <>
            <View style={styles.mapFrame}>
              <LiveMap height={200} points={[trip.origin, trip.destination]} attribution
                routes={routes.map(route => ({ id: route.id, geometry: route.geometry, selected: route.id === selected?.id, onPress: () => setSelectedId(route.id) }))} />
            </View>
            {evaluation.loading && <AppText variant="tiny" color={theme.colors.muted}>Memperbarui rute…</AppText>}
            {evaluation.data.avoidedClosures > 0 && <AppText variant="caption" color={theme.colors.success}>{evaluation.data.avoidedClosures} titik jalan tertutup dihindari.</AppText>}
            {routes.map((route, index) => <RouteCard key={route.id} route={route} recommended={index === 0 && routes.length > 1} selected={route.id === selected?.id} onPress={() => setSelectedId(route.id)} />)}
            {evaluation.data.departureSuggestions?.length > 0 && <Card style={{ gap: 10 }}>
              <AppText variant="label">Berangkat di jam lain</AppText>
              {evaluation.data.departureSuggestions.map(item => <Pressable key={item.departAt} accessibilityRole="button" onPress={() => changeDepart(item.departAt)} style={layout.between}>
                <AppText variant="caption">Berangkat {formatTime(item.departAt)}, tiba {formatTime(item.arrivalAt)}</AppText>
                <Badge tone={item.riskTone}>Risiko {item.riskLevel.toLowerCase()}</Badge>
              </Pressable>)}
            </Card>}
            {evaluation.data.departureNote && !isAdmin && (plan === 'plus'
              ? <AppText variant="caption" color={theme.colors.muted}>{evaluation.data.departureNote}</AppText>
              : <Pressable accessibilityRole="button" onPress={() => navigation.navigate('PaketPlus')} hitSlop={6} style={[layout.row, { gap: 2 }]}>
                <AppText variant="tiny" color={theme.colors.primary} style={{ fontFamily: theme.fonts.medium }}>Lihat jam berangkat yang lebih aman dengan Plus</AppText>
                <Icon name="chevron-right" size={16} color={theme.colors.primary} />
              </Pressable>)}
          </>}
  </Screen>;
}

const styles = StyleSheet.create({
  selectedCard: { borderColor: theme.colors.primary, borderWidth: 1.5 },
  saveButton: { width: 52, height: 48, borderRadius: 13, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' },
  departPill: { minHeight: 46, paddingHorizontal: 12, borderRadius: 13, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, flexDirection: 'row', alignItems: 'center', gap: 6 },
  step: { flex: 1, minHeight: 36, borderRadius: 10, borderWidth: 1, borderColor: theme.colors.border, alignItems: 'center', justifyContent: 'center' },
  mapFrame: { borderRadius: 14, overflow: 'hidden', borderWidth: 1, borderColor: theme.colors.border },
});
