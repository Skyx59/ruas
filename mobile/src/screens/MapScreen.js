import { useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, ScrollView, View } from 'react-native';
import { useKeyboardState } from 'react-native-keyboard-controller';
import { AppText, Button, Card, Chips, Feedback, Field, Header, Icon, IconButton, Screen, TextLink, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import { IncidentSheet, typeVisuals } from '../components/incidents';
import LiveMap from '../components/LiveMap';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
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
const legend = incidentTypes.map(type => [type.filter, typeVisuals[type.value].marker]);
const AUTOCOMPLETE_MIN = 3;
const AUTOCOMPLETE_DELAY_MS = 400;
const selectionTitles = { origin: 'Pilih Asal', destination: 'Pilih Tujuan', report: 'Lokasi Kejadian', run: 'Titik Mulai Lari' };

/**
 * Mode pilih lokasi: cari tempat (saran saat mengetik dari /places/autocomplete, atau cari penuh
 * dengan Enter lewat /places/search), ketuk peta, atau GPS. Hasil pencarian tampil sebagai titik
 * pratinjau di peta. Untuk lokasi laporan, titik dibatasi radius saksi dari posisi pengguna.
 */
function LocationPicker({ navigation, route }) {
  const { trip, updateTrip, reportLocation, setReportLocation, runLocation, setRunLocation, signedIn, deviceLocation } = useAppContext();
  const selection = route.params.selection;
  const searchable = selection !== 'report' && selection !== 'run';
  const initial = selection === 'report' ? reportLocation : selection === 'run' ? runLocation : trip[selection];
  const [point, setPoint] = useState(isCoordinate(initial?.coordinate) ? initial : null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState(null);
  const [suggesting, setSuggesting] = useState(false);
  const [pickMessage, setPickMessage] = useState('');
  const version = useRef(0);
  const searchVersion = useRef(0);
  const search = useAction();
  const gps = useAction();
  const rules = useWitnessRules();
  const keyboardOpen = useKeyboardState(state => state.isVisible);
  // Lingkaran batas lokasi laporan: radius saksi dari posisi pengguna (bila keduanya diketahui).
  const witnessArea = selection === 'report' && deviceLocation?.coordinate && rules.data?.radiusMeters
    ? { center: deviceLocation.coordinate, radius: rules.data.radiusMeters } : null;

  // Saran saat mengetik: tunggu jeda singkat, batalkan permintaan lama, tampilkan hanya hasil ketikan terakhir.
  useEffect(() => {
    if (!searchable || !signedIn) return undefined;
    const text = query.trim();
    const current = ++searchVersion.current;
    if (text.length < AUTOCOMPLETE_MIN) { setResults(null); setSuggesting(false); return undefined; }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      setSuggesting(true);
      ruas.autocompletePlaces(text, deviceLocation?.coordinate, controller.signal)
        .then(places => { if (current === searchVersion.current) { setResults(places); search.setMessage(places.length ? '' : 'Belum ada tempat yang cocok. Lanjutkan mengetik atau tekan cari.'); } })
        .catch(error => { if (current === searchVersion.current && error?.name !== 'AbortError') search.setMessage(error.message); })
        .finally(() => { if (current === searchVersion.current) setSuggesting(false); });
    }, AUTOCOMPLETE_DELAY_MS);
    return () => { clearTimeout(timer); controller.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, searchable, signedIn]);

  function pick(next) {
    if (!isCoordinate(next?.coordinate)) return;
    if (witnessArea) {
      const away = distanceMeters(witnessArea.center, next.coordinate);
      if (away > witnessArea.radius + Math.min(deviceLocation.accuracy ?? 0, rules.data.maxAccuracyMeters)) {
        setPickMessage(`Titik ini ${formatDistance(away)} dari posisi Anda. Laporan hanya bisa untuk kejadian dalam ${formatDistance(witnessArea.radius)} dari Anda.`);
        return;
      }
    }
    setPickMessage('');
    const current = ++version.current;
    setPoint(next.source === 'map' ? { ...next, label: 'Titik yang dipilih' } : next);
    if (next.source === 'map') describeLocation(next.coordinate).then(label => { if (current === version.current) setPoint({ ...next, label }); });
  }

  function find() {
    if (query.trim().length < 2) return search.setMessage('Ketik minimal 2 huruf, contoh: Stasiun Bandung.');
    searchVersion.current += 1; // hasil saran yang masih berjalan tidak boleh menimpa hasil cari penuh
    setSuggesting(false);
    search.run(() => ruas.searchPlaces(query, deviceLocation?.coordinate), places => {
      setResults(places);
      if (!places.length) search.setMessage('Tempat tidak ditemukan. Coba nama lain atau ketuk peta.');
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

  return <Screen scroll={false} contentStyle={{ gap: 10, paddingBottom: 12 }}>
    <Header navigation={navigation} title={selectionTitles[selection] || 'Pilih Lokasi'} subtitle={searchable ? 'Cari tempat, ketuk peta, atau gunakan GPS' : 'Ketuk peta atau gunakan GPS'} />
    {searchable && <>
      <Field placeholder="Contoh: Stasiun Bandung" icon="search" value={query} onChangeText={setQuery} onSubmitEditing={find} returnKeyType="search" autoCorrect={false}
        autoFocus={route.params.search === true} />
      {!signedIn && <AppText variant="tiny" color={theme.colors.muted}>Pencarian tempat memerlukan akun RUAS. Anda tetap bisa mengetuk peta atau memakai GPS.</AppText>}
      {(search.busy || suggesting) && <AppText variant="caption" color={theme.colors.muted}>Mencari tempat…</AppText>}
      <Feedback message={search.message} neutral={!search.busy && results?.length === 0} />
      {/* Daftar hasil bisa digulir; tingginya sekitar 3,5 baris agar terlihat ada hasil lain di bawah. */}
      {results?.length > 0 && <Card style={{ padding: 0, gap: 0, overflow: 'hidden' }}>
        <ScrollView style={{ maxHeight: 176 }} contentContainerStyle={{ padding: 6 }} nestedScrollEnabled keyboardShouldPersistTaps="handled">
          {results.slice(0, 5).map((place, index) => <Pressable key={`${place.label}-${index}`} accessibilityRole="button" onPress={() => { pick(place); setResults(null); }} style={[layout.row, { padding: 10 }]}>
            <Icon name="map-pin" size={16} color={theme.colors.muted} /><AppText variant="caption" numberOfLines={2} style={layout.flex}>{place.label}</AppText>
          </Pressable>)}
        </ScrollView>
      </Card>}
    </>}
    {selection === 'report' && <AppText variant="tiny" color={theme.colors.muted}>
      {witnessArea ? `Lingkaran menandai ${formatDistance(witnessArea.radius)} dari posisi Anda: laporan hanya untuk kejadian yang Anda lihat langsung.` : 'Laporan hanya untuk kejadian di dekat Anda. Posisi GPS diperiksa saat laporan dikirim.'}
    </AppText>}
    <Feedback message={pickMessage} />
    <View style={{ flex: 1, minHeight: 200, marginHorizontal: -16 }}>
      <LiveMap height="100%" points={selection === 'origin' || selection === 'destination' ? [trip.origin, trip.destination].filter(item => item !== initial) : []} selectedPoint={point} onPick={pick}
        previews={results?.slice(0, 5) || []} onPickPreview={place => { pick(place); setResults(null); }} circle={witnessArea} />
    </View>
    {/* Saat mengetik, kartu konfirmasi disembunyikan agar peta dan titik pratinjau terlihat di atas keyboard. */}
    {!keyboardOpen && <Card style={{ gap: 10, padding: 12 }}>
      <View style={layout.between}><AppText variant="label" style={layout.flex} numberOfLines={2}>{point?.label || 'Belum ada lokasi dipilih'}</AppText>
        <TextLink onPress={() => gps.run(getDeviceLocation, pick)}>{gps.busy ? 'Mencari…' : 'Gunakan GPS'}</TextLink></View>
      <Feedback message={gps.message} />
      <Button title="Gunakan lokasi ini" disabled={!isCoordinate(point?.coordinate)} onPress={confirm} />
    </Card>}
  </Screen>;
}

function RoadConditionMap({ navigation }) {
  const { deviceLocation, locate } = useAppContext();
  const coordinate = deviceLocation?.coordinate;
  const [type, setType] = useState('all');
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState(null);
  const incidents = useResource(() => ruas.listIncidents({ coordinate, radius: MAP_RADIUS_METERS }), [coordinate?.latitude, coordinate?.longitude]);
  const filtered = useMemo(() => (incidents.data || []).filter(item => (type === 'all' || item.type === type)
    && `${item.typeLabel} ${item.locationLabel || ''}`.toLowerCase().includes(query.trim().toLowerCase())), [incidents.data, type, query]);
  const selected = filtered.find(item => item.id === selectedId) || null;
  useEffect(() => { if (selectedId && !selected) setSelectedId(null); }, [selected, selectedId]);
  const count = incidents.data?.length;
  return <Screen scroll={false} contentStyle={{ gap: 10, paddingBottom: 0 }}>
    <Header title="Peta Kondisi Jalan" subtitle={count === undefined ? 'Memuat kejadian…' : `${count} kejadian aktif${coordinate ? ` dalam ${MAP_RADIUS_METERS / 1000} km` : ''}`}
      trailing={<IconButton icon="refresh-cw" accessibilityLabel="Muat ulang kejadian" onPress={incidents.reload} />} />
    <Field placeholder="Cari jalan atau kawasan" icon="search" value={query} onChangeText={setQuery} autoCorrect={false} />
    <Chips options={filters} value={type} onChange={setType} scroll />
    <View style={{ flex: 1, marginHorizontal: -16 }}>
      {incidents.status === 'loading' && incidents.data === undefined ? <View style={{ padding: 16 }}><LoadingState message="Memuat kejadian di peta" height={220} /></View>
        : incidents.status === 'error' && incidents.data === undefined ? <ErrorState error={incidents.error} title="Kejadian belum bisa dimuat" onRetry={incidents.reload} />
          : <LiveMap height="100%" incidents={filtered} selectedPoint={deviceLocation} onSelectIncident={item => setSelectedId(item.id)} attribution
            overlay={<>
              <View style={{ position: 'absolute', top: 12, left: 16, zIndex: 2, flexDirection: 'row', gap: 10, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 10, backgroundColor: theme.colors.surface }}>
                {legend.map(([label, color]) => <View key={label} style={[layout.row, { gap: 4 }]}><View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: color }} /><AppText variant="tinyStrong">{label}</AppText></View>)}
              </View>
              <View style={{ position: 'absolute', top: 12, right: 16, zIndex: 2 }}><IconButton icon="crosshair" accessibilityLabel="Ke lokasi saya" onPress={() => locate().catch(() => {})} /></View>
            </>} />}
      {selected && <View style={{ position: 'absolute', left: 16, right: 16, bottom: 12 }}><IncidentSheet incident={selected} onDetail={() => navigation.navigate('DetailKejadian', { incidentId: selected.id })} /></View>}
      {!selected && incidents.data && !filtered.length && <View style={{ position: 'absolute', left: 16, right: 16, bottom: 12 }}><Card><AppText variant="caption" color={theme.colors.muted}>Tidak ada kejadian aktif yang cocok dengan filter ini.</AppText></Card></View>}
    </View>
  </Screen>;
}

export default function MapScreen(props) {
  return props.route.name === 'PilihLokasi' ? <LocationPicker {...props} /> : <RoadConditionMap {...props} />;
}
