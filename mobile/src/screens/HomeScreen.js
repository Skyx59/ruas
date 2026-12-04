import { Pressable, ScrollView, View } from 'react-native';
import { AppText, Badge, Button, Card, GradientCard, Header, Icon, IconButton, SectionHeading, Screen, layout } from '../components/ui';
import { ErrorState, EmptyState, LoadingState, ResourceView } from '../components/states';
import { IncidentCard } from '../components/incidents';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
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

function WeatherCard({ location, weather }) {
  const { current, hours } = weather;
  const description = describeWeather(current.weatherCode);
  const nextRain = hours.find(hour => hour.value && describeWeather(hour.value.weatherCode).rain);
  return <GradientCard style={{ gap: 14, borderLeftWidth: 4, borderLeftColor: theme.colors.yellow }}>
    <View style={layout.between}>
      <AppText variant="tinyStrong" color="#FFE49B" style={{ letterSpacing: 0.5 }} numberOfLines={1}>{(location || 'LOKASI ANDA').toUpperCase()}</AppText>
      <AppText variant="tiny" color="#DDE4FF">{current.stale ? 'Data terakhir' : 'Diperbarui'} {formatTime(current.fetchedAt)}</AppText>
    </View>
    <View style={layout.row}>
      <AppText style={{ fontFamily: theme.fonts.bold, fontSize: 44, lineHeight: 52, color: theme.colors.surface }}>{Number.isFinite(current.temperature) ? `${Math.round(current.temperature)}°` : '—'}</AppText>
      <View style={layout.flex}>
        <AppText variant="heading" color={theme.colors.surface}>{description.label}</AppText>
        <AppText variant="tiny" color="#DDE4FF">{nextRain ? `${describeWeather(nextRain.value.weatherCode).label} mulai ${formatTime(nextRain.at)}` : 'Tidak ada hujan dalam beberapa jam ke depan'}</AppText>
      </View>
      <Icon name={description.icon} size={40} color={theme.colors.surface} />
    </View>
    <View style={[layout.row, { gap: 8 }]}>{hours.map(hour => {
      const hourly = hour.value ? describeWeather(hour.value.weatherCode) : null;
      return <View key={hour.at.toISOString()} style={{ flex: 1, alignItems: 'center', gap: 3, paddingVertical: 8, borderRadius: 12, backgroundColor: hourly?.rain ? 'rgba(255,255,255,0.24)' : 'rgba(255,255,255,0.12)' }}>
        <AppText variant="tiny" color="#DDE4FF">{formatTime(hour.at)}</AppText>
        <Icon name={hourly?.icon || 'minus'} size={16} color={hourly?.rain ? '#FFE49B' : theme.colors.surface} />
        <AppText variant="tinyStrong" color={theme.colors.surface}>{Number.isFinite(hour.value?.temperature) ? `${Math.round(hour.value.temperature)}°` : '—'}</AppText>
      </View>;
    })}</View>
  </GradientCard>;
}

function ActiveRouteCard({ route, onOpen }) {
  return <Pressable accessibilityRole="button" onPress={onOpen}><Card>
    <View style={[layout.row, { alignItems: 'stretch' }]}>
      <View style={{ alignItems: 'center', paddingVertical: 4 }}>
        <View style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: theme.colors.primary }} />
        <View style={{ width: 2, flex: 1, backgroundColor: theme.colors.border, marginVertical: 3 }} />
        <View style={{ width: 10, height: 10, borderRadius: 5, borderWidth: 2, borderColor: theme.colors.primary }} />
      </View>
      <View style={[layout.flex, { gap: 12 }]}>
        <View style={layout.between}><AppText variant="heading" numberOfLines={1} style={layout.flex}>{route.trip.origin.label}</AppText><Badge tone={route.riskTone}>Risiko {route.riskLevel.toLowerCase()}</Badge></View>
        <AppText variant="heading" numberOfLines={1}>{route.trip.destination.label}</AppText>
      </View>
    </View>
    <View style={layout.divider} />
    <View style={layout.between}>
      <View style={layout.row}><Icon name="clock" size={15} color={theme.colors.muted} /><AppText variant="caption">{formatDuration(route.etaSeconds)} · {formatDistance(route.distanceMeters)}</AppText></View>
      {route.reasons[0] && <View style={[layout.row, layout.flex, { justifyContent: 'flex-end', gap: 5 }]}><Icon name="shield" size={14} color={theme.colors.success} /><AppText variant="tiny" color={theme.colors.success} numberOfLines={1} style={{ flexShrink: 1 }}>{route.reasons[0]}</AppText></View>}
    </View>
  </Card></Pressable>;
}

export default function HomeScreen({ navigation }) {
  const { account, activeRoute, deviceLocation, locationMessage, locate } = useAppContext();
  const coordinate = deviceLocation?.coordinate;
  const weather = useResource(() => loadWeather(coordinate), [coordinate?.latitude, coordinate?.longitude], { enabled: Boolean(coordinate) });
  const nearby = useResource(() => ruas.listIncidents({ coordinate, radius: NEARBY_RADIUS_METERS }), [coordinate?.latitude, coordinate?.longitude], { enabled: Boolean(coordinate) });
  const name = account?.displayName || account?.email?.split('@')[0];
  return <Screen>
    <Header brand title={name ? `Halo, ${name}` : 'Halo'} trailing={<IconButton icon="bell" accessibilityLabel="Peringatan rute" onPress={() => navigation.navigate('RuteSaya')} />} />
    <Pressable accessibilityRole="button" accessibilityLabel="Cari tujuan" onPress={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })} style={{ minHeight: 54, borderRadius: 15, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface, paddingHorizontal: 14, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
      <Icon name="search" size={20} color={theme.colors.muted} />
      <AppText variant="body" color={theme.colors.muted} style={layout.flex}>Mau ke mana hari ini?</AppText>
      <View style={{ padding: 7, borderRadius: 10, backgroundColor: theme.colors.soft }}><Icon name="map-pin" size={16} /></View>
    </Pressable>

    {!coordinate ? <Card style={{ gap: 8 }}>
      <AppText variant="label">Lokasi belum tersedia</AppText>
      <AppText variant="caption" color={theme.colors.muted}>{locationMessage || 'Mencari lokasi Anda untuk cuaca dan kejadian sekitar…'}</AppText>
      <Button title="Gunakan GPS" small variant="outline" icon="navigation" onPress={() => locate().catch(() => {})} />
    </Card> : <ResourceView resource={weather} loading={<LoadingState message="Memuat kondisi cuaca terbaru" height={190} />} errorTitle="Cuaca belum bisa dimuat">
      {data => <WeatherCard location={deviceLocation.label} weather={data} />}
    </ResourceView>}

    <View style={layout.section}>
      <SectionHeading action={activeRoute ? 'Lihat rute' : undefined} onAction={() => navigation.navigate('RekomendasiRute')}>Rute aktif</SectionHeading>
      {activeRoute ? <ActiveRouteCard route={activeRoute} onOpen={() => navigation.navigate('RekomendasiRute')} />
        : <Card><AppText variant="caption" color={theme.colors.muted}>Belum ada rute aktif. Cari tujuan, bandingkan alternatif, lalu mulai rute.</AppText></Card>}
    </View>

    <View style={layout.section}>
      <SectionHeading action="Buka peta" onAction={() => navigation.navigate('Peta')}>Sekitar Anda</SectionHeading>
      {!coordinate ? <AppText variant="caption" color={theme.colors.muted}>Aktifkan lokasi untuk melihat kejadian di sekitar Anda.</AppText>
        : <ResourceView resource={nearby} loading={<LoadingState message="Memuat kondisi jalan terbaru" height={110} />} errorTitle="Kejadian sekitar belum bisa dimuat"
          empty={<EmptyState icon="check-circle" title="Tidak ada kejadian aktif" detail={`Belum ada laporan warga dalam ${formatDistance(NEARBY_RADIUS_METERS)} dari lokasi Anda.`} />}>
          {items => <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 12, paddingRight: 16 }} style={{ marginRight: -16 }}>
            {items.map(item => <IncidentCard key={item.id} incident={item} onPress={() => navigation.navigate('DetailKejadian', { incidentId: item.id })} />)}
          </ScrollView>}
        </ResourceView>}
    </View>
    {weather.status === 'error' && weather.data !== undefined && <ErrorState compact error={weather.error} onRetry={weather.reload} />}
  </Screen>;
}
