import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useKeyboardState } from 'react-native-keyboard-controller';
import { AppText, Button, Card, Chips, Feedback, Field, Header, Icon, Screen, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import { IncidentSheet, typeVisuals } from '../components/incidents';
import LiveMap from '../components/LiveMap';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { usePlaceSearch } from '../hooks/usePlaceSearch';
import { useResource } from '../hooks/useResource';
import { useWitnessRules } from '../hooks/useWitnessRules';
import { ruas } from '../services';
import { incidentTypes } from '../services/ruasAdapter';
import { describeLocation, getDeviceLocation } from '../services/deviceLocation';
import { isCoordinate } from '../utils/validation';
import { distanceMeters } from '../utils/geo';
import { formatDistance } from '../utils/format';
import { theme } from '../theme';

const MAP_RADIUS_METERS = 10000;
const filters = [{ value: 'all', label: 'Semua' }, ...incidentTypes.map(type => ({ value: type.value, label: type.filter }))];
const selectionTitles = { origin: 'Pilih Asal', destination: 'Pilih Tujuan', report: 'Lokasi Kejadian', run: 'Titik Mulai Lari' };
const LOCATE_DELTA = 0.012;
const PLACE_DELTA = 0.03;

/** Tombol bulat "lokasi saya" di pojok kanan bawah peta, seperti aplikasi peta pada umumnya. */
function LocateButton({ onPress, busy, bottom = 16 }) {
  return <Pressable accessibilityRole="button" accessibilityLabel="Ke lokasi saya" onPress={onPress} disabled={busy} hitSlop={6} style={[styles.locate, { bottom }]}>
    <Icon name={busy ? 'loader' : 'navigation'} size={20} color={theme.colors.primary} />
  </Pressable>;
}

/** Daftar hasil pencarian tempat. Tingginya sekitar 3,5 baris agar terlihat ada hasil lain di bawah. */
function PlaceResults({ results, onPick }) {
  if (!results?.length) return null;
  return <Card style={{ padding: 0, gap: 0, overflow: 'hidden' }}>
    <ScrollView style={{ maxHeight: 176 }} contentContainerStyle={{ padding: 6 }} nestedScrollEnabled keyboardShouldPersistTaps="handled">
      {results.slice(0, 5).map((place, index) => <Pressable key={`${place.label}-${index}`} accessibilityRole="button" onPress={() => onPick(place)} style={[layout.row, { padding: 10 }]}>
        <Icon name="map-pin" size={16} color={theme.colors.muted} /><AppText variant="caption" numberOfLines={2} style={layout.flex}>{place.label}</AppText>
      </Pressable>)}
    </ScrollView>
  </Card>;
}

/**
 * Mode pilih lokasi: cari tempat, ketuk peta atau landmark, atau pakai lokasi saat ini. Mengetuk peta
 * tidak menggeser kamera. Untuk lokasi laporan, titik dibatasi radius saksi dari posisi pengguna.
 */
function LocationPicker({ navigation, route }) {
  const { trip, updateTrip, reportLocation, setReportLocation, runLocation, setRunLocation, signedIn, deviceLocation } = useAppContext();
  const selection = route.params.selection;
  const searchable = selection !== 'report' && selection !== 'run';
  // Dari kolom "Mau ke mana?" di Home, tujuan dimulai kosong; mengubah tujuan dari halaman rute memakai tujuan saat ini.
  const initial = route.params.search ? null : selection === 'report' ? reportLocation : selection === 'run' ? runLocation : trip[selection];
  const [point, setPoint] = useState(isCoordinate(initial?.coordinate) ? initial : null);
  const [pickMessage, setPickMessage] = useState('');
  const [focus, setFocus] = useState(null);
  const version = useRef(0);
  const places = usePlaceSearch({ enabled: searchable && signedIn, near: deviceLocation?.coordinate });
  const gps = useAction();
  const rules = useWitnessRules();
  const keyboardOpen = useKeyboardState(state => state.isVisible);
  const witnessArea = selection === 'report' && deviceLocation?.coordinate && rules.data?.radiusMeters
    ? { center: deviceLocation.coordinate, radius: rules.data.radiusMeters } : null;

  function pick(next) {
    if (!isCoordinate(next?.coordinate)) return;
    if (witnessArea) {
      const away = distanceMeters(witnessArea.center, next.coordinate);
      if (away > witnessArea.radius + Math.min(deviceLocation.accuracy ?? 0, rules.data.maxAccuracyMeters)) {
        setPickMessage(`Titik ini ${formatDistance(away)} dari Anda. Laporan hanya untuk kejadian dalam ${formatDistance(witnessArea.radius)}.`);
        return;
      }
    }
    setPickMessage('');
    const current = ++version.current;
    setPoint(next);
    if (next.source === 'map') describeLocation(next.coordinate).then(label => { if (current === version.current) setPoint({ ...next, label }); });
  }

  function pickPlace(place) {
    places.setResults(null);
    pick({ ...place, source: 'search' });
    setFocus({ coordinate: place.coordinate, delta: 0.015, key: Date.now() });
  }

  // Untuk asal, laporan, dan titik lari, tombol lokasi sekaligus memilih lokasi saat ini; untuk tujuan hanya memindahkan peta.
  function locateMe() {
    gps.run(getDeviceLocation, current => {
      setFocus({ coordinate: current.coordinate, delta: LOCATE_DELTA, key: Date.now() });
      if (selection !== 'destination') pick({ ...current, source: 'gps' });
    });
  }

  function confirm() {
    if (!isCoordinate(point?.coordinate)) return;
    if (selection === 'report') setReportLocation(point);
    else if (selection === 'run') setRunLocation(point);
    else updateTrip(selection, point);
    if (route.params.search && selection === 'destination') navigation.replace('RekomendasiRute');
    else navigation.goBack();
  }

  const markers = selection === 'destination' ? [trip.origin, null] : selection === 'origin' ? [null, trip.destination] : [];
  return <Screen scroll={false} contentStyle={{ gap: 10, paddingBottom: 12 }}>
    <Header navigation={navigation} title={selectionTitles[selection] || 'Pilih Lokasi'} subtitle={searchable ? 'Cari tempat atau ketuk peta' : 'Ketuk peta di sekitar Anda'} />
    {searchable && <>
      <Field placeholder="Cari jalan, kawasan, atau tempat" icon="search" value={places.query} onChangeText={places.setQuery} onSubmitEditing={places.submit} returnKeyType="search"
        autoCorrect={false} autoFocus={route.params.search === true} editable={signedIn} />
      {!signedIn && <AppText variant="tiny" color={theme.colors.muted}>Masuk untuk mencari tempat. Tanpa akun, ketuk peta untuk memilih titik.</AppText>}
      {places.busy && <AppText variant="caption" color={theme.colors.muted}>Mencari tempat…</AppText>}
      <Feedback message={places.message} neutral />
      <PlaceResults results={places.results} onPick={pickPlace} />
    </>}
    {selection === 'report' && <AppText variant="tiny" color={theme.colors.muted}>
      {witnessArea ? `Pilih titik di dalam lingkaran, paling jauh ${formatDistance(witnessArea.radius)} dari Anda.` : 'Pilih titik kejadian yang Anda lihat langsung.'}
    </AppText>}
    <Feedback message={pickMessage} />
    <View style={{ flex: 1, minHeight: 200, marginHorizontal: -16 }}>
      <LiveMap height="100%" points={markers} userLocation={deviceLocation?.coordinate} selectedPoint={point} onPick={pick} focus={focus}
        previews={places.results?.slice(0, 5) || []} onPickPreview={pickPlace} circle={witnessArea}
        overlay={<LocateButton busy={gps.busy} onPress={locateMe} />} />
    </View>
    {/* Saat mengetik, kartu konfirmasi disembunyikan agar peta dan titik pratinjau terlihat di atas keyboard. */}
    {!keyboardOpen && <Card style={{ gap: 10, padding: 12 }}>
      <View style={[layout.row, { gap: 8 }]}>
        <Icon name="map-pin" size={18} color={point ? theme.colors.primary : theme.colors.muted} />
        <AppText variant="label" style={layout.flex} numberOfLines={2} color={point ? theme.colors.text : theme.colors.muted}>{point?.label || 'Ketuk peta untuk memilih titik'}</AppText>
      </View>
      <Feedback message={gps.message} />
      <Button title="Pilih lokasi ini" disabled={!isCoordinate(point?.coordinate)} onPress={confirm} />
    </Card>}
  </Screen>;
}

function RoadConditionMap({ navigation }) {
  const { deviceLocation, locate, signedIn } = useAppContext();
  const device = deviceLocation?.coordinate;
  const [type, setType] = useState('all');
  const [place, setPlace] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [focus, setFocus] = useState(null);
  const [sheetHeight, setSheetHeight] = useState(0);
  const locating = useAction();
  const places = usePlaceSearch({ enabled: signedIn, near: device });
  const keyboardOpen = useKeyboardState(state => state.isVisible);
  const center = place?.coordinate || device;
  const incidents = useResource(() => ruas.listIncidents({ coordinate: center, radius: MAP_RADIUS_METERS }), [center?.latitude, center?.longitude]);
  const filtered = useMemo(() => (incidents.data || []).filter(item => type === 'all' || item.type === type), [incidents.data, type]);
  const counts = useMemo(() => Object.fromEntries(incidentTypes.map(item => [item.value, (incidents.data || []).filter(incident => incident.type === item.value).length])), [incidents.data]);
  const selected = filtered.find(item => item.id === selectedId) || null;
  useEffect(() => { if (selectedId && !selected) setSelectedId(null); }, [selected, selectedId]);

  // Data dimuat ulang setiap kali tab Peta dibuka, jadi tidak perlu tombol muat ulang.
  const first = useRef(true);
  useFocusEffect(useCallback(() => {
    if (first.current) { first.current = false; return; }
    incidents.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []));

  function pickPlace(next) {
    places.setResults(null);
    places.setQuery(next.label);
    setSelectedId(null);
    setPlace(next);
    setFocus({ coordinate: next.coordinate, delta: PLACE_DELTA, key: Date.now() });
  }
  function clearPlace() {
    places.clear();
    setPlace(null);
    if (device) setFocus({ coordinate: device, delta: PLACE_DELTA, key: Date.now() });
  }
  function locateMe() {
    locating.run(locate, current => {
      setPlace(null);
      places.clear();
      setFocus({ coordinate: current.coordinate, delta: LOCATE_DELTA, key: Date.now() });
    });
  }

  return <Screen scroll={false} contentStyle={{ gap: 10, paddingBottom: 0 }}>
    <Header title="Peta Kondisi Jalan" subtitle={place ? `Sekitar ${place.label.split(",")[0]}` : "Laporan warga di sekitar Anda"} />
    <Field placeholder={signedIn ? 'Cari jalan atau kawasan' : 'Masuk untuk mencari tempat'} icon="search" value={places.query} onChangeText={places.setQuery}
      onSubmitEditing={places.submit} returnKeyType="search" autoCorrect={false} editable={signedIn} />
    {(place || places.query) && !keyboardOpen && <Pressable accessibilityRole="button" onPress={clearPlace} style={[layout.row, { gap: 4, alignSelf: 'flex-start', marginTop: -4 }]}>
      <Icon name="x" size={14} color={theme.colors.muted} /><AppText variant="tiny" color={theme.colors.muted}>Kembali ke sekitar saya</AppText>
    </Pressable>}
    <Feedback message={places.message} neutral />
    <PlaceResults results={places.results} onPick={pickPlace} />
    <Chips options={filters} value={type} onChange={setType} scroll />
    <View style={{ flex: 1, marginHorizontal: -16 }}>
      {incidents.status === 'loading' && incidents.data === undefined ? <View style={{ padding: 16 }}><LoadingState message="Memuat kejadian di peta" height={220} /></View>
        : incidents.status === 'error' && incidents.data === undefined ? <ErrorState error={incidents.error} title="Kejadian belum bisa dimuat" onRetry={incidents.reload} />
          : <LiveMap height="100%" incidents={filtered} userLocation={device} selectedPoint={place ? { ...place, source: 'search' } : null} fitIncludesUser={!place && !filtered.length}
            onSelectIncident={item => setSelectedId(item.id)} focus={focus} attribution
            overlay={<>
              <View style={styles.legend}>
                {incidentTypes.map(item => <View key={item.value} style={[layout.row, { gap: 5 }]}>
                  <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: typeVisuals[item.value].marker }} />
                  <AppText variant="tiny">{item.filter} {counts[item.value] ?? 0}</AppText>
                </View>)}
              </View>
              <LocateButton busy={locating.busy} onPress={locateMe} bottom={selected ? sheetHeight + 24 : 36} />
            </>} />}
      {selected && <View onLayout={event => setSheetHeight(event.nativeEvent.layout.height)} style={{ position: 'absolute', left: 16, right: 16, bottom: 12 }}>
        <IncidentSheet incident={selected} onDetail={() => navigation.navigate('DetailKejadian', { incidentId: selected.id })} />
      </View>}
      {!selected && incidents.data && !filtered.length && <View style={{ position: 'absolute', left: 16, right: 76, bottom: 36 }}><Card style={{ padding: 12 }}><AppText variant="caption" color={theme.colors.muted}>Tidak ada kejadian aktif di sini.</AppText></Card></View>}
    </View>
  </Screen>;
}

export default function MapScreen(props) {
  return props.route.name === 'PilihLokasi' ? <LocationPicker {...props} /> : <RoadConditionMap {...props} />;
}

const styles = StyleSheet.create({
  locate: { position: 'absolute', right: 16, width: 46, height: 46, borderRadius: 23, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center',
    borderWidth: 1, borderColor: theme.colors.border, zIndex: 3 },
  legend: { position: 'absolute', top: 10, left: 16, zIndex: 2, flexDirection: 'row', gap: 12, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 10, backgroundColor: 'rgba(255,255,255,0.94)' },
});
