import { useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, View } from 'react-native';
import { AppText, Button, Card, Chips, Feedback, Field, Header, Icon, IconButton, Screen, TextLink, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import { IncidentSheet } from '../components/incidents';
import LiveMap from '../components/LiveMap';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { incidentTypes } from '../services/ruasAdapter';
import { describeLocation, getDeviceLocation } from '../services/deviceLocation';
import { isCoordinate } from '../utils/validation';
import { theme } from '../theme';

const MAP_RADIUS_METERS = 10000;
const filters = [{ value: 'all', label: 'Semua' }, ...incidentTypes.map(type => ({ value: type.value, label: type.filter }))];
const legend = [['Banjir', '#F2C14E'], ['Macet', theme.colors.danger], ['Hambatan', '#C77D16']];
const selectionTitles = { origin: 'Pilih Asal', destination: 'Pilih Tujuan', report: 'Lokasi Kejadian', run: 'Titik Mulai Lari' };

/** Mode pilih lokasi: cari tempat (RUAS /places/search), ketuk peta, atau GPS. */
function LocationPicker({ navigation, route }) {
  const { trip, updateTrip, reportLocation, setReportLocation, runLocation, setRunLocation, signedIn, deviceLocation } = useAppContext();
  const selection = route.params.selection;
  const initial = selection === 'report' ? reportLocation : selection === 'run' ? runLocation : trip[selection];
  const [point, setPoint] = useState(isCoordinate(initial?.coordinate) ? initial : null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState(null);
  const version = useRef(0);
  const search = useAction();
  const gps = useAction();

  function pick(next) {
    if (!isCoordinate(next?.coordinate)) return;
    const current = ++version.current;
    setPoint(next.source === 'map' ? { ...next, label: 'Titik yang dipilih' } : next);
    if (next.source === 'map') describeLocation(next.coordinate).then(label => { if (current === version.current) setPoint({ ...next, label }); });
  }

  function find() {
    if (query.trim().length < 2) return search.setMessage('Ketik minimal 2 huruf, contoh: Stasiun Bandung.');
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
    <Header navigation={navigation} title={selectionTitles[selection] || 'Pilih Lokasi'} subtitle="Cari tempat, ketuk peta, atau gunakan GPS" />
    {selection !== 'report' && selection !== 'run' && <>
      <Field placeholder="Contoh: Stasiun Bandung" icon="search" value={query} onChangeText={setQuery} onSubmitEditing={find} returnKeyType="search" autoCorrect={false} />
      {!signedIn && <AppText variant="tiny" color={theme.colors.muted}>Pencarian tempat memerlukan akun RUAS. Anda tetap bisa mengetuk peta atau memakai GPS.</AppText>}
      {search.busy && <AppText variant="caption" color={theme.colors.muted}>Mencari tempat…</AppText>}
      <Feedback message={search.message} />
      {results?.length > 0 && <Card style={{ padding: 6, gap: 0, maxHeight: 190 }}>{results.slice(0, 5).map((place, index) => <Pressable key={`${place.label}-${index}`} accessibilityRole="button" onPress={() => { pick(place); setResults(null); }} style={[layout.row, { padding: 10 }]}>
        <Icon name="map-pin" size={16} color={theme.colors.muted} /><AppText variant="caption" numberOfLines={2} style={layout.flex}>{place.label}</AppText>
      </Pressable>)}</Card>}
    </>}
    <View style={{ flex: 1, minHeight: 200, marginHorizontal: -16 }}>
      <LiveMap height="100%" points={selection === 'origin' || selection === 'destination' ? [trip.origin, trip.destination].filter(item => item !== initial) : []} selectedPoint={point} onPick={pick} />
    </View>
    <Card style={{ gap: 10, padding: 12 }}>
      <View style={layout.between}><AppText variant="label" style={layout.flex} numberOfLines={2}>{point?.label || 'Belum ada lokasi dipilih'}</AppText>
        <TextLink onPress={() => gps.run(getDeviceLocation, pick)}>{gps.busy ? 'Mencari…' : 'Gunakan GPS'}</TextLink></View>
      <Feedback message={gps.message} />
      <Button title="Gunakan lokasi ini" disabled={!isCoordinate(point?.coordinate)} onPress={confirm} />
    </Card>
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
