import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { AppText, Badge, Button, Card, Chips, Feedback, Header, Icon, Screen, Segmented, TextLink, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import LiveMap from '../components/LiveMap';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { preferenceLabels } from '../services/ruasAdapter';
import { formatDistance, formatDuration, formatTime, relativeTime } from '../utils/format';
import { validateTrip } from '../utils/validation';
import { theme } from '../theme';

const modes = [{ value: 'driving', label: 'Kendaraan', icon: 'truck' }, { value: 'foot', label: 'Jalan kaki', icon: 'user' }];
const preferences = ['fastest', 'balanced', 'safest'].map(value => ({ value, label: preferenceLabels[value] }));
const departOffsets = [0, 30, 60, 120, 180];

function TripCard({ trip, onEdit, onSwap }) {
  return <Card style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
    <View style={{ alignItems: 'center', alignSelf: 'stretch', paddingVertical: 6 }}>
      <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: theme.colors.primary }} />
      <View style={{ width: 2, flex: 1, backgroundColor: theme.colors.border, marginVertical: 3 }} />
      <View style={{ width: 10, height: 10, borderRadius: 5, borderWidth: 2, borderColor: theme.colors.danger }} />
    </View>
    <View style={[layout.flex, { gap: 10 }]}>
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah asal" onPress={() => onEdit('origin')}><AppText variant="tiny" color={theme.colors.muted}>Asal</AppText><AppText variant="label" numberOfLines={1}>{trip.origin.label || 'Pilih asal'}</AppText></Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah tujuan" onPress={() => onEdit('destination')}><AppText variant="tiny" color={theme.colors.muted}>Tujuan</AppText><AppText variant="label" numberOfLines={1}>{trip.destination.label || 'Pilih tujuan'}</AppText></Pressable>
    </View>
    <Pressable accessibilityRole="button" accessibilityLabel="Tukar asal dan tujuan" onPress={onSwap} style={{ width: 40, height: 40, borderRadius: 12, borderWidth: 1, borderColor: theme.colors.border, alignItems: 'center', justifyContent: 'center' }}><Icon name="repeat" size={18} color={theme.colors.dark} /></Pressable>
  </Card>;
}

function RouteCard({ route, recommended, selected, onPress }) {
  const warning = route.riskTone !== 'success';
  return <Pressable accessibilityRole="button" accessibilityState={{ selected }} accessibilityLabel={`${route.name}, ${formatDuration(route.etaSeconds)}, risiko ${route.riskLevel}`} onPress={onPress}>
    <Card style={[{ gap: 8 }, selected && { borderColor: theme.colors.primary, borderWidth: 1.5, backgroundColor: '#F7F8FF' }]}>
      <View style={layout.between}>
        <View style={[layout.row, layout.flex, { gap: 8 }]}><AppText variant="heading">{route.name}</AppText>{recommended && <Badge>Direkomendasikan</Badge>}</View>
        <View style={{ alignItems: 'flex-end' }}><AppText variant="number" color={theme.colors.dark}>{formatDuration(route.etaSeconds)}</AppText><AppText variant="tiny" color={theme.colors.muted}>{formatDistance(route.distanceMeters)} · tiba {formatTime(route.arrivalAt)}</AppText></View>
      </View>
      <View style={[layout.row, { alignItems: 'flex-start', gap: 8 }]}>
        <Badge tone={route.riskTone}>Risiko {route.riskLevel.toLowerCase()}</Badge>
        {route.reasons[0] ? <View style={[layout.row, layout.flex, { alignItems: 'flex-start', gap: 6 }]}><Icon name={warning ? 'alert-triangle' : 'shield'} size={14} color={warning ? theme.colors.warning : theme.colors.success} style={{ marginTop: 2 }} /><AppText variant="tiny" style={layout.flex}>{route.reasons[0]}</AppText></View> : null}
      </View>
      {selected && route.reasons.slice(1).map(reason => <AppText key={reason} variant="tiny" color={theme.colors.muted}>• {reason}</AppText>)}
      {route.passesClosure && <AppText variant="tiny" color={theme.colors.danger}>Rute ini masih melewati area jalan tertutup.</AppText>}
    </Card>
  </Pressable>;
}

export default function RouteRecommendationScreen({ navigation }) {
  const { trip, swapTrip, travelMode, setTravelMode, preference, setPreference, departAt, setDepartAt, setActiveRoute, signedIn, plan, isAdmin } = useAppContext();
  const [selectedId, setSelectedId] = useState(null);
  const [showTimes, setShowTimes] = useState(false);
  const save = useAction();
  const [saved, setSaved] = useState('');
  const errors = validateTrip(trip);
  const ready = !Object.keys(errors).length;
  const key = [trip.origin.coordinate?.latitude, trip.origin.coordinate?.longitude, trip.destination.coordinate?.latitude, trip.destination.coordinate?.longitude, travelMode, preference, departAt];
  const evaluation = useResource(() => ruas.evaluateRoutes({ origin: trip.origin, destination: trip.destination, mode: travelMode, preference, departAt }), key, { enabled: ready });
  const routes = evaluation.data?.routes || [];
  const selected = routes.find(route => route.id === selectedId) || routes[0];

  function edit(selection) { navigation.navigate('PilihLokasi', { selection }); }
  function chooseDepart(minutes) {
    setShowTimes(false);
    setSaved('');
    setDepartAt(minutes ? new Date(Date.now() + minutes * 60_000).toISOString() : null);
  }
  function saveRoute() {
    setSaved('');
    if (!signedIn) return navigation.navigate('Login');
    save.run(() => ruas.saveRoute({ name: `${trip.origin.label} ke ${trip.destination.label}`, origin: trip.origin, destination: trip.destination, mode: travelMode, preference }),
      () => setSaved('Rute disimpan ke Rute Saya.'));
  }
  function start() {
    setActiveRoute({ ...selected, trip, travelMode });
    navigation.popTo('MainTabs', { screen: 'Home' });
  }

  return <Screen footer={selected ? <>
    <Feedback message={save.message} />
    <Feedback message={saved} success />
    <View style={layout.row}>
      {!isAdmin && <Pressable accessibilityRole="button" accessibilityLabel="Simpan rute" disabled={save.busy} onPress={saveRoute} style={{ width: 52, height: 48, borderRadius: 13, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' }}><Icon name="bookmark" size={20} /></Pressable>}
      <Button title={`Mulai ${selected.name}`} onPress={start} style={layout.flex} />
    </View>
  </> : null}>
    <Header navigation={navigation} title="Rekomendasi Rute" subtitle="Dibandingkan dengan kondisi jalan terkini" />
    <TripCard trip={trip} onEdit={edit} onSwap={swapTrip} />
    <View style={layout.row}>
      <Segmented options={modes} value={travelMode} onChange={setTravelMode} />
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah jam berangkat" onPress={() => setShowTimes(value => !value)} style={{ minHeight: 46, paddingHorizontal: 12, borderRadius: 13, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <Icon name="clock" size={16} color={theme.colors.dark} /><AppText variant="tinyStrong">{departAt ? formatTime(departAt) : 'Sekarang'}</AppText>
      </Pressable>
    </View>
    {showTimes && <Chips scroll options={departOffsets.map(minutes => ({ value: minutes, label: minutes ? `+${minutes >= 60 ? `${minutes / 60} jam` : `${minutes} mnt`}` : 'Sekarang' }))} value={-1} onChange={chooseDepart} />}
    <Chips options={preferences} value={preference} onChange={setPreference} />

    {!ready ? <Card><AppText variant="caption" color={theme.colors.muted}>{Object.values(errors)[0]}</AppText><Button title="Pilih tujuan" small onPress={() => edit('destination')} /></Card>
      : evaluation.status === 'loading' && !evaluation.data ? <LoadingState message="Membandingkan rute dengan kondisi jalan…" height={260} />
        : evaluation.status === 'error' && !evaluation.data ? <ErrorState error={evaluation.error} title="Rute belum bisa dimuat" onRetry={evaluation.reload} />
          : evaluation.data && <>
            <View style={{ borderRadius: 16, overflow: 'hidden', borderWidth: 1, borderColor: theme.colors.border }}>
              <LiveMap height={190} points={[trip.origin, trip.destination]} routes={routes.map(route => ({ id: route.id, geometry: route.geometry, selected: route.id === selected?.id }))} attribution
                overlay={<View style={{ position: 'absolute', top: 10, left: 10, zIndex: 2, flexDirection: 'row', gap: 6, alignItems: 'center', paddingHorizontal: 10, paddingVertical: 5, borderRadius: 10, backgroundColor: theme.colors.surface }}>
                  <Icon name="git-branch" size={13} /><AppText variant="tinyStrong">{routes.length} alternatif · {selected?.name} disorot</AppText></View>} />
            </View>
            {evaluation.loading && <AppText variant="tiny" color={theme.colors.muted}>Memperbarui rute…</AppText>}
            {evaluation.data.avoidedClosures > 0 && <AppText variant="tiny" color={theme.colors.success}>{evaluation.data.avoidedClosures} area jalan tertutup dihindari.</AppText>}
            {routes.map((route, index) => <RouteCard key={route.id} route={route} recommended={index === 0} selected={route.id === selected?.id} onPress={() => setSelectedId(route.id)} />)}
            {evaluation.data.departureSuggestions?.length > 0 && <Card style={{ gap: 8 }}>
              <AppText variant="label">Saran jam berangkat</AppText>
              {evaluation.data.departureSuggestions.map(item => <View key={item.departAt} style={layout.between}>
                <TextLink onPress={() => setDepartAt(item.departAt)}>Berangkat {formatTime(item.departAt)} · tiba {formatTime(item.arrivalAt)}</TextLink>
                <Badge tone={item.riskTone}>Risiko {item.riskLevel.toLowerCase()}</Badge>
              </View>)}
            </Card>}
            {evaluation.data.departureNote && !isAdmin && <Pressable disabled={plan === 'plus'} onPress={() => navigation.navigate('PaketPlus')}><AppText variant="tiny" color={plan === 'plus' ? theme.colors.muted : theme.colors.primary}>{evaluation.data.departureNote}</AppText></Pressable>}
            <AppText variant="tiny" color={theme.colors.muted}>
              Diperbarui {relativeTime(evaluation.data.dataUpdatedAt.incidents)}{evaluation.data.dataUpdatedAt.weather ? ` · cuaca ${formatTime(evaluation.data.dataUpdatedAt.weather)}` : ''}. Risiko adalah perkiraan dari laporan warga dan cuaca, bukan jaminan keselamatan.
            </AppText>
          </>}
  </Screen>;
}
