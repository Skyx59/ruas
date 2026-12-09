import { useCallback, useRef } from 'react';
import { Alert, Pressable, StyleSheet, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { AppText, Badge, Button, Card, Header, Icon, Screen, SectionHeading, layout, Notice } from '../components/ui';
import { EmptyState, ErrorState, LoadingState, PartnerBanner, ResourceView } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { ruas, trainTracker } from '../services';
import { isUnavailable } from '../services/createApiClient';
import { modeLabels, preferenceLabels } from '../services/ruasAdapter';
import { dayBadge, formatDate, formatDistance, formatRupiah, formatTime } from '../utils/format';
import { theme } from '../theme';

function SavedRouteCard({ route, alert, onCheck, onDelete }) {
  return <Card>
    <View style={layout.row}>
      <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name="git-merge" size={20} /></View>
      <View style={layout.flex}><AppText variant="label" numberOfLines={1}>{route.name}</AppText><AppText variant="tiny" color={theme.colors.muted}>{modeLabels[route.mode]}, {preferenceLabels[route.preference].toLowerCase()}</AppText></View>
      {alert && <Badge tone={alert.riskTone}>Risiko {alert.riskLevel.toLowerCase()}</Badge>}
    </View>
    {alert?.reasons[0] && <AppText variant="tiny" color={theme.colors.muted}>{alert.reasons[0]}</AppText>}
    <View style={layout.divider} />
    <View style={layout.between}>
      <Button title="Hapus" small variant="danger" icon="trash-2" onPress={onDelete} />
      <Button title="Cek rute" small variant="ghost" icon="navigation" onPress={onCheck} />
    </View>
  </Card>;
}

function PlusBanner({ price, onPress }) {
  return <Pressable accessibilityRole="button" onPress={onPress}>
    <Card style={[layout.row, { gap: 12 }]}>
      <View style={[styles.rowIcon, { backgroundColor: theme.colors.warningSoft }]}><Icon name="star" size={18} color={theme.colors.warningText} /></View>
      <View style={[layout.flex, { gap: 2 }]}>
        <AppText variant="label">Simpan hingga 10 rute dengan Plus</AppText>
        <AppText variant="tiny" color={theme.colors.muted}>Plus juga memberi peringatan bila ada kejadian di rute Anda.{price ? ` ${formatRupiah(price)} per bulan.` : ''}</AppText>
      </View>
      <Icon name="chevron-right" size={18} color={theme.colors.muted} />
    </Card>
  </Pressable>;
}

function ProgramRow({ program, onPress }) {
  const badge = dayBadge(program.scheduledAt);
  return <Pressable accessibilityRole="button" onPress={onPress}><Card style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
    <View style={{ width: 46, height: 50, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}>
      {badge ? <><AppText variant="tinyStrong" color={theme.colors.primary}>{badge.day}</AppText><AppText variant="heading" color={theme.colors.dark}>{badge.date}</AppText></> : <Icon name="calendar" size={18} />}
    </View>
    <View style={layout.flex}>
      <AppText variant="label" numberOfLines={1}>{program.name}</AppText>
      <AppText variant="tiny" color={theme.colors.muted} numberOfLines={1}>{[program.sportLabel, program.scheduledAt && formatTime(program.scheduledAt), program.targetDistanceMeters && formatDistance(program.targetDistanceMeters), program.durationMinutes && `${program.durationMinutes} mnt`, program.locationLabel].filter(Boolean).join(', ') || 'Jadwal belum terbaca'}</AppText>
    </View>
    <Badge tone="muted">{program.assessable ? 'Belum dinilai' : 'Bukan lari'}</Badge>
  </Card></Pressable>;
}

function SafeRunning({ navigation }) {
  const { trainTrackerLinked } = useAppContext();
  const schedule = useResource(() => trainTracker.schedule(), [trainTrackerLinked], { enabled: trainTrackerLinked });
  if (!trainTracker.configured) return <PartnerBanner title="TrainTracker belum dikonfigurasi" detail="Isi EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL untuk memakai Lari Aman." />;
  if (!trainTrackerLinked) return <Card style={{ gap: 12 }}>
    <View style={[layout.row, { gap: 12 }]}>
      <View style={[styles.rowIcon, { width: 44, height: 44, borderRadius: 12, backgroundColor: theme.colors.dark }]}><Icon name="activity" size={22} color={theme.colors.surface} /></View>
      <View style={[layout.flex, { gap: 2 }]}>
        <AppText variant="heading">TrainTracker</AppText>
        <AppText variant="tiny" color={theme.colors.muted}>Aplikasi latihan lari</AppText>
      </View>
    </View>
    <AppText variant="caption">Hubungkan akun TrainTracker untuk melihat risiko jalan di sekitar jadwal lari Anda, lengkap dengan saran jam yang lebih aman.</AppText>
    <Button title="Hubungkan TrainTracker" icon="link" onPress={() => navigation.navigate('TautkanTrainTracker')} />
  </Card>;
  const data = schedule.data;
  return <View style={layout.group}>
    {data?.fromCache && <PartnerBanner title="TrainTracker tidak dapat dihubungi" detail={`Menampilkan jadwal terakhir dari ${formatDate(data.fetchedAt, { weekday: false })} pukul ${formatTime(data.fetchedAt)}.`} onRetry={schedule.reload} />}
    <ResourceView resource={schedule} partner="TrainTracker" loading={<LoadingState message="Memuat jadwal dari TrainTracker…" height={100} />} errorTitle="Jadwal belum bisa dimuat"
      empty={<EmptyState icon="calendar" title="Belum ada program latihan" detail="Jadwal latihan luar ruangan dari program aktif TrainTracker akan tampil di sini." />} isEmpty={value => !value.programs.length}>
      {value => <>
        {value.programs.map(program => <ProgramRow key={program.id} program={program} onPress={() => navigation.navigate('DetailJadwalLari', { program, stats: value.stats })} />)}
        {!value.fromCache && <AppText variant="tiny" color={theme.colors.muted}>Diambil dari TrainTracker pukul {formatTime(value.fetchedAt)}</AppText>}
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
  // Rute yang baru disimpan dari halaman Rekomendasi langsung terlihat saat tab ini dibuka lagi.
  const first = useRef(true);
  useFocusEffect(useCallback(() => {
    if (first.current) { first.current = false; return; }
    if (personal) saved.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [personal]));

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
    <Header title="Rute Saya" subtitle="Rute rutin dan jadwal lari Anda" />
    {!signedIn ? <EmptyState icon="lock" title="Masuk untuk menyimpan rute" detail="Rute tersimpan dan penilaian jadwal lari memerlukan akun RUAS." action="Masuk" onAction={() => navigation.navigate('Login')} />
      : isAdmin ? <Notice icon="shield" title="Akun admin khusus moderasi" detail="Rute tersimpan, peringatan rute, dan Lari Aman adalah fitur pengguna. Gunakan akun pengguna untuk memakainya." /> : <>
      <SectionHeading right={saved.data?.limit != null ? <AppText variant="tiny" color={theme.colors.muted}>{saved.data.items.length} dari {saved.data.limit}</AppText> : null}>Rute tersimpan</SectionHeading>
      <ResourceView resource={saved} loading={<LoadingState message="Memuat rute tersimpan…" height={110} />} errorTitle="Rute tersimpan belum bisa dimuat" isEmpty={value => !value.items.length}
        empty={<Pressable accessibilityRole="button" onPress={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })}>
          <Card style={[layout.row, { paddingVertical: 12 }]}>
            <View style={styles.emptyIcon}><Icon name="bookmark" size={18} /></View>
            <View style={[layout.flex, { gap: 2 }]}>
              <AppText variant="label">Belum ada rute tersimpan</AppText>
              <AppText variant="tiny" color={theme.colors.muted}>Cari rute, lalu ketuk ikon simpan.</AppText>
            </View>
            <Icon name="chevron-right" size={18} color={theme.colors.muted} />
          </Card>
        </Pressable>}>
        {value => <>
          {value.items.map(route => <SavedRouteCard key={route.id} route={route} alert={alertFor(route.id)} onCheck={() => check(route)} onDelete={() => remove(route)} />)}
          {(value.limit == null || value.items.length < value.limit) && <Pressable accessibilityRole="button" onPress={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })} style={styles.addRow}>
            <Icon name="plus" size={18} color={theme.colors.primary} /><AppText variant="label" color={theme.colors.primary}>Tambah rute</AppText>
          </Pressable>}
        </>}
      </ResourceView>
      {plan === 'plus' && alerts.status === 'error' && (isUnavailable(alerts.error)
        ? <PartnerBanner title="Peringatan rute belum tersedia" detail={alerts.error.message} onRetry={alerts.reload} />
        : <ErrorState compact error={alerts.error} title="Peringatan belum bisa dimuat" onRetry={alerts.reload} />)}
      {plan !== 'plus' && <PlusBanner price={plusPrice} onPress={() => navigation.navigate('PaketPlus')} />}

      <SectionHeading action={trainTrackerLinked ? 'TrainTracker' : undefined} onAction={() => navigation.navigate('TautkanTrainTracker')}>Lari Aman</SectionHeading>
      <SafeRunning navigation={navigation} />
    </>}
  </Screen>;
}

const styles = StyleSheet.create({
  rowIcon: { width: 38, height: 38, borderRadius: 11, alignItems: 'center', justifyContent: 'center' },
  emptyIcon: { width: 38, height: 38, borderRadius: 11, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' },
  addRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, minHeight: 48, borderRadius: 14, borderWidth: 1, borderStyle: 'dashed', borderColor: theme.colors.border },
});
