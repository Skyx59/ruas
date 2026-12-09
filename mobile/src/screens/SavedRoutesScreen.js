import { Alert, Pressable, View } from 'react-native';
import { AppText, Badge, Button, Card, GradientCard, Header, Icon, IconButton, Screen, SectionHeading, TextLink, layout, Notice } from '../components/ui';
import { EmptyState, ErrorState, LoadingState, PartnerBanner, ResourceView } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { ruas, trainTracker } from '../services';
import { isUnavailable } from '../services/createApiClient';
import { modeLabels, planLabels, preferenceLabels } from '../services/ruasAdapter';
import { dayBadge, formatDate, formatDistance, formatRupiah, formatTime } from '../utils/format';
import { theme } from '../theme';

function SavedRouteCard({ route, alert, onCheck, onDelete }) {
  return <Card>
    <View style={layout.row}>
      <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name="git-merge" size={20} /></View>
      <View style={layout.flex}><AppText variant="label" numberOfLines={1}>{route.name}</AppText><AppText variant="tiny" color={theme.colors.muted}>{modeLabels[route.mode]} · {preferenceLabels[route.preference]}</AppText></View>
      {alert && <Badge tone={alert.riskTone}>{alert.riskLevel}</Badge>}
    </View>
    {alert?.reasons[0] && <AppText variant="tiny" color={theme.colors.muted}>{alert.reasons[0]}</AppText>}
    <View style={layout.divider} />
    <View style={layout.between}>
      <TextLink color={theme.colors.danger} onPress={onDelete}>Hapus</TextLink>
      <Button title="Cek rute" small variant="ghost" onPress={onCheck} />
    </View>
  </Card>;
}

function PlusBanner({ price, onPress }) {
  return <GradientCard style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
    <View style={[layout.flex, { gap: 6 }]}>
      <View style={layout.row}><Badge tone="plus">PLUS</Badge>{price ? <AppText variant="tiny" color="#DDE4FF">{formatRupiah(price)} per bulan</AppText> : null}</View>
      <AppText variant="label" color={theme.colors.surface}>Pantau 10 rute, dapat peringatan sebelum berangkat</AppText>
    </View>
    <Pressable accessibilityRole="button" onPress={onPress} style={{ paddingHorizontal: 12, paddingVertical: 9, borderRadius: 11, backgroundColor: theme.colors.yellow }}><AppText variant="tinyStrong" color={theme.colors.dark}>Lihat paket</AppText></Pressable>
  </GradientCard>;
}

function ProgramRow({ program, onPress }) {
  const badge = dayBadge(program.scheduledAt);
  return <Pressable accessibilityRole="button" onPress={onPress}><Card style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
    <View style={{ width: 46, height: 50, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}>
      {badge ? <><AppText variant="tinyStrong" color={theme.colors.primary}>{badge.day}</AppText><AppText variant="heading" color={theme.colors.dark}>{badge.date}</AppText></> : <Icon name="calendar" size={18} />}
    </View>
    <View style={layout.flex}>
      <AppText variant="label" numberOfLines={1}>{program.sportLabel ? `${program.sportLabel} · ` : ''}{program.name}{program.targetDistanceMeters ? ` · ${formatDistance(program.targetDistanceMeters)}` : ''}</AppText>
      <AppText variant="tiny" color={theme.colors.muted} numberOfLines={1}>{[program.scheduledAt && formatTime(program.scheduledAt), program.durationMinutes && `${program.durationMinutes} mnt`, program.locationLabel].filter(Boolean).join(' · ') || 'Jadwal belum terbaca'}</AppText>
    </View>
    <Badge tone="muted">{program.assessable ? 'Belum dinilai' : 'Bukan lari'}</Badge>
  </Card></Pressable>;
}

function SafeRunning({ navigation }) {
  const { trainTrackerLinked } = useAppContext();
  const schedule = useResource(() => trainTracker.schedule(), [trainTrackerLinked], { enabled: trainTrackerLinked });
  if (!trainTracker.configured) return <PartnerBanner title="TrainTracker belum dikonfigurasi" detail="Isi EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL untuk memakai Lari Aman." />;
  if (!trainTrackerLinked) return <Card style={{ gap: 10 }}>
    <AppText variant="caption" color={theme.colors.muted}>Tautkan akun TrainTracker agar RUAS bisa menilai risiko jalan di sekitar jadwal lari Anda.</AppText>
    <Button title="Tautkan TrainTracker" icon="link" small onPress={() => navigation.navigate('TautkanTrainTracker')} />
  </Card>;
  const data = schedule.data;
  return <View style={layout.group}>
    {data?.fromCache && <PartnerBanner title="TrainTracker tidak dapat dihubungi" detail={`Menampilkan jadwal terakhir · ${formatDate(data.fetchedAt, { weekday: false })} ${formatTime(data.fetchedAt)}`} onRetry={schedule.reload} />}
    <ResourceView resource={schedule} partner="TrainTracker" loading={<LoadingState message="Memuat jadwal dari TrainTracker…" height={100} />} errorTitle="Jadwal belum bisa dimuat"
      empty={<EmptyState icon="calendar" title="Belum ada program latihan" detail="Jadwal latihan luar ruangan dari program aktif TrainTracker akan tampil di sini." />} isEmpty={value => !value.programs.length}>
      {value => <>
        {value.programs.map(program => <ProgramRow key={program.id} program={program} onPress={() => navigation.navigate('DetailJadwalLari', { program, stats: value.stats })} />)}
        {!value.fromCache && <AppText variant="tiny" color={theme.colors.muted}>Jadwal dari TrainTracker · diperbarui {formatTime(value.fetchedAt)}</AppText>}
      </>}
    </ResourceView>
  </View>;
}

export default function SavedRoutesScreen({ navigation }) {
  const { signedIn, plan, applySavedRoute, trainTrackerLinked, isAdmin } = useAppContext();
  const personal = signedIn && !isAdmin; // ADMIN hanya memoderasi: tanpa rute tersimpan dan Lari Aman
  const saved = useResource(() => ruas.savedRoutes(), [personal], { enabled: personal });
  const alerts = useResource(() => ruas.alerts(), [personal, plan, saved.data?.items.length], { enabled: personal && plan === 'plus' && Boolean(saved.data?.items.length) });
  const plans = useResource(() => ruas.plans(), [], { enabled: plan !== 'plus' && !isAdmin });
  const plusPrice = plans.data?.find(item => item.code === 'plus')?.price;
  const alertFor = id => alerts.data?.find(item => item.savedRouteId === id);

  function check(route) {
    applySavedRoute(route);
    navigation.navigate('RekomendasiRute');
  }
  function remove(route) {
    Alert.alert('Hapus rute?', `"${route.name}" akan dihapus dari Rute Saya.`, [
      { text: 'Batal', style: 'cancel' },
      { text: 'Hapus', style: 'destructive', onPress: () => ruas.deleteSavedRoute(route.id).then(saved.reload).catch(error => Alert.alert('Rute belum terhapus', error.message)) },
    ]);
  }

  return <Screen>
    <Header title="Rute Saya" subtitle="Rute rutin dan jadwal lari Anda" trailing={<IconButton filled icon="plus" accessibilityLabel="Cari rute baru" onPress={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })} />} />
    {!signedIn ? <EmptyState icon="lock" title="Masuk untuk menyimpan rute" detail="Rute tersimpan dan penilaian jadwal lari memerlukan akun RUAS." action="Masuk" onAction={() => navigation.navigate('Login')} />
      : isAdmin ? <Notice icon="shield" title="Akun admin khusus moderasi" detail="Rute tersimpan, peringatan rute, dan Lari Aman adalah fitur pengguna. Gunakan akun pengguna untuk memakainya." /> : <>
      <SectionHeading right={saved.data ? <AppText variant="tiny" color={theme.colors.muted}>{saved.data.items.length} dari {saved.data.limit ?? '—'} · {planLabels[plan]}</AppText> : null}>Rute tersimpan</SectionHeading>
      <ResourceView resource={saved} loading={<LoadingState message="Memuat rute tersimpan…" height={110} />} errorTitle="Rute tersimpan belum bisa dimuat" isEmpty={value => !value.items.length}
        empty={<EmptyState icon="git-merge" title="Belum ada rute tersimpan" detail="Simpan rute dari halaman Rekomendasi agar risikonya bisa dipantau." action="Cari rute" onAction={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })} />}>
        {value => value.items.map(route => <SavedRouteCard key={route.id} route={route} alert={alertFor(route.id)} onCheck={() => check(route)} onDelete={() => remove(route)} />)}
      </ResourceView>
      {plan === 'plus' && alerts.status === 'error' && (isUnavailable(alerts.error)
        ? <PartnerBanner title="Peringatan rute belum tersedia" detail={alerts.error.message} onRetry={alerts.reload} />
        : <ErrorState compact error={alerts.error} title="Peringatan belum bisa dimuat" onRetry={alerts.reload} />)}
      {plan !== 'plus' && <PlusBanner price={plusPrice} onPress={() => navigation.navigate('PaketPlus')} />}

      <SectionHeading right={trainTrackerLinked ? <Pressable accessibilityRole="button" onPress={() => navigation.navigate('TautkanTrainTracker')} style={[layout.row, { gap: 4 }]}><Icon name="link" size={13} color={theme.colors.success} /><AppText variant="tinyStrong" color={theme.colors.success}>TrainTracker terhubung</AppText></Pressable> : null}>Lari Aman</SectionHeading>
      <SafeRunning navigation={navigation} />
    </>}
  </Screen>;
}
