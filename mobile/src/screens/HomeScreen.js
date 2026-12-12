import { Pressable, ScrollView, View, useWindowDimensions } from 'react-native';
import { AppText, Badge, Button, Card, GradientCard, Header, Icon, IconButton, SectionHeading, Screen, layout } from '../components/ui';
import { ErrorState, EmptyState, LoadingState, ResourceView } from '../components/states';
import { IncidentCard } from '../components/incidents';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { useReloadOnFocus } from '../hooks/useReloadOnFocus';
import { ruas } from '../services';
import { modeLabels, preferenceLabels } from '../services/ruasAdapter';
import { describeWeather, formatDistance, formatDuration, formatTime } from '../utils/format';
import { theme } from '../theme';

const NEARBY_RADIUS_METERS = 3000;
const FORECAST_HOURS = 5;

function hourSlots(now = new Date()) {
  const start = new Date(now);
  start.setMinutes(0, 0, 0);
  return Array.from({ length: FORECAST_HOURS }, (_, index) => new Date(start.getTime() + index * 3600_000));
}

/** Cuaca saat ini dan empat jam berikutnya dari RUAS (Open-Meteo dengan cache). */
async function loadWeather(coordinate) {
  const slots = hourSlots();
  const results = await Promise.allSettled(slots.map((slot, index) => ruas.weather(coordinate, index ? slot.toISOString() : undefined)));
  if (results[0].status === 'rejected') throw results[0].reason;
  return { current: results[0].value, hours: results.slice(1).map((result, index) => ({ at: slots[index + 1], value: result.status === 'fulfilled' ? result.value : null })) };
}

/** Nama lokasi untuk kartu cuaca: dua bagian pertama alamat, mis. "Jl. Ir. H. Juanda, Dago". */
function weatherLocation(label) {
  const parts = (label || '').split(',').map(part => part.trim()).filter(Boolean).slice(0, 2);
  return parts.join(', ').replace(/^Jalan\s/i, 'Jl. ') || 'Lokasi Anda';
}

/** Ringkasan beberapa jam ke depan: kapan hujan mulai, atau sampai jam berapa cuaca tetap kering. */
function rainOutlook(current, hours) {
  if (describeWeather(current.weatherCode).rain) return 'Sedang hujan di sekitar Anda';
  const rainy = hours.find(hour => hour.value && describeWeather(hour.value.weatherCode).rain);
  if (rainy) return `${describeWeather(rainy.value.weatherCode).label} sekitar ${formatTime(rainy.at)}`;
  const last = [...hours].reverse().find(hour => hour.value);
  return last ? `Tidak hujan sampai ${formatTime(last.at)}` : null;
}

/** Cuaca saat ini dan empat jam berikutnya. Susunannya mengacu pada widget cuaca ponsel. */
function WeatherCard({ location, weather }) {
  const { current, hours } = weather;
  const description = describeWeather(current.weatherCode);
  const outlook = rainOutlook(current, hours);
  // Satu baris keterangan di bawah suhu: ringkasan hujan beberapa jam ke depan dan peluang hujan saat ini.
  const summary = [outlook, Number.isFinite(current.precipitationProbability) && `peluang hujan ${Math.round(current.precipitationProbability)}%`]
    .filter(Boolean).join(', ');
  return <GradientCard colors={['#2D5BD0', '#4C7BE6']} style={{ gap: 12 }}>
    <View style={[layout.row, { gap: 5 }]}>
      <Icon name="navigation" size={12} color={theme.colors.surface} />
      <AppText variant="label" color={theme.colors.surface} numberOfLines={1} style={layout.flex}>{weatherLocation(location)}</AppText>
    </View>
    <View style={layout.between}>
      <AppText style={{ fontFamily: theme.fonts.medium, fontSize: 50, lineHeight: 58, color: theme.colors.surface }}>{Number.isFinite(current.temperature) ? `${Math.round(current.temperature)}°` : '—'}</AppText>
      <View style={{ alignItems: 'flex-end', gap: 4 }}>
        <Icon name={description.icon} size={30} color={theme.colors.surface} />
        <AppText variant="label" color={theme.colors.surface}>{description.label}</AppText>
      </View>
    </View>
    {summary ? <AppText variant="tiny" color="#E4EBFF" style={{ marginTop: -6 }}>{summary}</AppText> : null}
    <View style={{ height: 1, backgroundColor: 'rgba(255,255,255,0.25)' }} />
    <View style={layout.row}>{hours.map(hour => {
      const hourly = hour.value ? describeWeather(hour.value.weatherCode) : null;
      return <View key={hour.at.toISOString()} style={{ flex: 1, alignItems: 'center', gap: 4, paddingVertical: 6, borderRadius: 10, backgroundColor: hourly?.rain ? 'rgba(255,255,255,0.18)' : 'transparent' }}>
        <AppText variant="tiny" color="#E4EBFF">{formatTime(hour.at)}</AppText>
        <Icon name={hourly?.icon || 'minus'} size={16} color={hourly?.rain ? '#FFE49B' : theme.colors.surface} />
        <AppText variant="tinyStrong" color={theme.colors.surface}>{Number.isFinite(hour.value?.temperature) ? `${Math.round(hour.value.temperature)}°` : '—'}</AppText>
      </View>;
    })}</View>
  </GradientCard>;
}

function ActiveRouteCard({ route, onOpen }) {
  const warning = route.riskTone !== 'success';
  return <Pressable accessibilityRole="button" onPress={onOpen}><Card style={{ gap: 12 }}>
    <View style={layout.between}>
      <AppText variant="tiny" color={theme.colors.muted}>{[modeLabels[route.travelMode], route.preference && preferenceLabels[route.preference]?.toLowerCase()].filter(Boolean).join(', ')}</AppText>
      <Badge tone={route.riskTone}>Risiko {route.riskLevel.toLowerCase()}</Badge>
    </View>
    <View style={[layout.row, { alignItems: 'stretch' }]}>
      <View style={{ alignItems: 'center', paddingVertical: 5 }}>
        <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: theme.colors.primary }} />
        <View style={{ width: 2, flex: 1, backgroundColor: theme.colors.border, marginVertical: 3 }} />
        <View style={{ width: 10, height: 10, borderRadius: 5, borderWidth: 2, borderColor: theme.colors.primary }} />
      </View>
      <View style={[layout.flex, { gap: 12 }]}>
        <AppText variant="heading" numberOfLines={1}>{route.trip.origin.label}</AppText>
        <AppText variant="heading" numberOfLines={1}>{route.trip.destination.label}</AppText>
      </View>
    </View>
    <View style={layout.divider} />
    <View style={{ gap: 6 }}>
      {route.reasons[0] && <View style={[layout.row, { alignItems: 'flex-start', gap: 6 }]}>
        <Icon name={warning ? 'alert-triangle' : 'check-circle'} size={14} color={warning ? theme.colors.warningText : theme.colors.success} style={{ marginTop: 2 }} />
        <AppText variant="caption" color={warning ? theme.colors.warningText : theme.colors.success} style={layout.flex}>{route.reasons[0]}</AppText>
      </View>}
      <View style={[layout.row, { gap: 6 }]}>
        <Icon name="clock" size={14} color={theme.colors.muted} />
        <AppText variant="caption">{formatDuration(route.etaSeconds)}, {formatDistance(route.distanceMeters)}</AppText>
      </View>
    </View>
  </Card></Pressable>;
}

export default function HomeScreen({ navigation }) {
  const { account, activeRoute, deviceLocation, locationMessage, locate, isAdmin } = useAppContext();
  const { width } = useWindowDimensions();
  const coordinate = deviceLocation?.coordinate;
  const weather = useResource(() => loadWeather(coordinate), [coordinate?.latitude, coordinate?.longitude], { enabled: Boolean(coordinate) });
  const nearby = useResource(() => ruas.listIncidents({ coordinate, radius: NEARBY_RADIUS_METERS }), [coordinate?.latitude, coordinate?.longitude], { enabled: Boolean(coordinate) });
  // Kejadian sekitar dimuat ulang setiap Home dibuka, misalnya setelah mengirim laporan dari tab Lapor.
  useReloadOnFocus(nearby.reload);
  const name = account?.displayName || account?.email?.split('@')[0];
  return <Screen>
    <Header brand title={name ? `Halo, ${name}` : 'Halo'} trailing={isAdmin ? null : <IconButton icon="bell" accessibilityLabel="Peringatan" onPress={() => navigation.navigate('Peringatan')} />} />
    <Pressable accessibilityRole="button" accessibilityLabel="Cari tujuan" onPress={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })} style={{ minHeight: 54, borderRadius: 15, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
      <Icon name="search" size={20} color={theme.colors.muted} />
      <AppText variant="body" color={theme.colors.muted} style={layout.flex}>Mau ke mana hari ini?</AppText>
      <View style={{ padding: 7, borderRadius: 10, backgroundColor: theme.colors.soft }}><Icon name="map-pin" size={16} /></View>
    </Pressable>

    {!coordinate ? <Card style={{ gap: 8 }}>
      <AppText variant="label">Lokasi belum tersedia</AppText>
      <AppText variant="caption" color={theme.colors.muted}>{locationMessage || 'Mencari lokasi Anda…'}</AppText>
      <Button title="Coba lagi" small variant="outline" icon="navigation" onPress={() => locate().catch(() => {})} />
    </Card> : <ResourceView resource={weather} loading={<LoadingState message="Memuat kondisi cuaca terbaru" height={190} />} errorTitle="Cuaca belum bisa dimuat">
      {data => <WeatherCard location={deviceLocation.label} weather={data} />}
    </ResourceView>}

    <View style={layout.section}>
      <SectionHeading action={activeRoute ? 'Lihat rute' : undefined} onAction={() => navigation.navigate('RekomendasiRute')}>Rute aktif</SectionHeading>
      {activeRoute ? <ActiveRouteCard route={activeRoute} onOpen={() => navigation.navigate('RekomendasiRute')} />
        : <Pressable accessibilityRole="button" onPress={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })}>
          <Card style={[layout.between, { paddingVertical: 12 }]}>
            <AppText variant="caption" color={theme.colors.muted}>Belum ada rute aktif</AppText>
            <View style={[layout.row, { gap: 2 }]}><AppText variant="caption" color={theme.colors.primary} style={{ fontFamily: theme.fonts.medium }}>Cari rute</AppText><Icon name="chevron-right" size={16} color={theme.colors.primary} /></View>
          </Card>
        </Pressable>}
    </View>

    <View style={layout.section}>
      <SectionHeading action="Peta" onAction={() => navigation.navigate('Peta')}>Sekitar Anda</SectionHeading>
      {!coordinate ? <AppText variant="caption" color={theme.colors.muted}>Aktifkan lokasi untuk melihat kejadian di sekitar Anda.</AppText>
        : <ResourceView resource={nearby} loading={<LoadingState message="Memuat kondisi jalan terbaru" height={110} />} errorTitle="Kejadian sekitar belum bisa dimuat"
          empty={<EmptyState icon="check-circle" title="Jalan di sekitar Anda lancar" detail={`Tidak ada laporan dalam ${formatDistance(NEARBY_RADIUS_METERS)} dari lokasi Anda.`} />}>
          {/* Satu laporan: selebar layar. Beberapa laporan: digulir ke samping, kartu berikutnya terlihat sebagian. */}
          {items => <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12, paddingRight: 16 }} style={{ marginRight: -16 }}
            snapToInterval={items.length > 1 ? Math.round(width * 0.78) + 12 : undefined} decelerationRate="fast">
            {items.map(item => <IncidentCard key={item.id} incident={item} width={items.length > 1 ? Math.round(width * 0.78) : width - 32}
              onPress={() => navigation.navigate('DetailKejadian', { incidentId: item.id })} />)}
          </ScrollView>}
        </ResourceView>}
    </View>
    {weather.status === 'error' && weather.data !== undefined && <ErrorState compact error={weather.error} onRetry={weather.reload} />}
  </Screen>;
}
