import { StyleSheet, View } from 'react-native';
import { AppText, Badge, Button, Card, Feedback, GradientCard, Header, Icon, InfoRow, Screen, SectionHeading, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import LiveMap from '../components/LiveMap';
import { IncidentReports } from '../components/reports';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { useWitnessRules } from '../hooks/useWitnessRules';
import { ruas } from '../services';
import { getWitnessPosition } from '../services/deviceLocation';
import { formatDistance, formatMoment, formatNumber, relativeTime } from '../utils/format';
import { distanceMeters } from '../utils/geo';
import { theme } from '../theme';

const answers = { ongoing: 'Masih terjadi', cleared: 'Sudah selesai' };

/**
 * Konfirmasi hanya dari dekat kejadian (aturan saksi). Bila lokasi perangkat terakhir jelas di luar
 * radius, tombol diganti keterangan jarak; saat menekan tombol, posisi GPS diambil ulang dan dikirim.
 */
function ConfirmBox({ incident, signedIn, weight, onConfirm, action, navigation, distance, radius, onRefreshLocation, locating, locateMessage }) {
  const question = `Masih ada ${incident.typeLabel.toLowerCase()} di sini?`;
  let note = weight != null ? `Konfirmasi Anda menambah bobot ${formatNumber(weight)}.` : 'Konfirmasi Anda menambah bobot sesuai tingkat pelapor Anda.';
  const far = distance != null && radius != null && distance > radius;
  if (!incident.active) note = 'Kejadian ini sudah tidak aktif, jadi tidak bisa dikonfirmasi.';
  else if (incident.canConfirm === false) note = 'Anda ikut melaporkan kejadian ini, jadi tidak bisa mengonfirmasinya.';
  else if (signedIn && far) note = `Anda sekitar ${formatDistance(distance)} dari kejadian. Konfirmasi hanya bisa dikirim dari dalam ${formatDistance(radius)}.`;
  else if (incident.myConfirmation) note = `Jawaban Anda: ${answers[incident.myConfirmation]}. Anda bisa mengubahnya.`;
  else if (radius != null) note = `${note} Posisi GPS Anda diperiksa (dalam ${formatDistance(radius)}) dan tidak disimpan.`;
  const disabled = !incident.active || incident.canConfirm === false;
  return <GradientCard colors={['#FFF9EB', '#FFF0D9']} style={{ gap: 12 }}>
    <View style={[layout.row, { alignItems: 'flex-start' }]}>
      <View style={{ width: 34, height: 34, borderRadius: 10, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' }}><Icon name="info" size={18} color={theme.colors.warning} /></View>
      <View style={layout.flex}><AppText variant="label">{question}</AppText><AppText variant="tiny" color={theme.colors.muted}>{note}</AppText></View>
    </View>
    <Feedback message={action.message || locateMessage} />
    {signedIn && far && incident.active && incident.canConfirm !== false
      ? <Button title={locating ? 'Memperbarui lokasi…' : 'Perbarui lokasi saya'} variant="outline" icon="crosshair" busy={locating} onPress={onRefreshLocation} />
      : signedIn ? <View style={layout.row}>
      <Button title="Masih terjadi" style={layout.flex} disabled={disabled} busy={action.busy} variant={incident.myConfirmation === 'cleared' ? 'outline' : 'primary'} onPress={() => onConfirm('ongoing')} />
      <Button title="Sudah selesai" style={layout.flex} disabled={disabled || action.busy} variant={incident.myConfirmation === 'cleared' ? 'primary' : 'outline'} onPress={() => onConfirm('cleared')} />
    </View> : <Button title="Masuk untuk konfirmasi" variant="outline" onPress={() => navigation.navigate('Login')} />}
  </GradientCard>;
}

export default function IncidentDetailScreen({ route, navigation }) {
  const { signedIn, isAdmin, profile, deviceLocation, locate } = useAppContext();
  const notice = route.params?.notice;
  const id = route.params?.incidentId;
  const incident = useResource(() => ruas.getIncident(id), [id, signedIn]);
  const rules = useWitnessRules();
  const action = useAction();
  const locating = useAction();
  const item = incident.data;
  const radius = rules.data?.radiusMeters ?? null;
  // Toleransi akurasi GPS sama seperti server: radius ditambah akurasi (maks. batas akurasi).
  const tolerance = Math.min(deviceLocation?.accuracy ?? 0, rules.data?.maxAccuracyMeters ?? 0);
  const distance = item && deviceLocation?.coordinate ? Math.max(0, distanceMeters(deviceLocation.coordinate, item.coordinate) - tolerance) : null;

  function confirm(state) {
    action.run(async () => {
      const position = await getWitnessPosition(rules.data);
      const away = distanceMeters(position.coordinate, item.coordinate);
      if (radius != null && away > radius + position.accuracy) {
        throw new Error(`Anda berjarak ${formatDistance(away)} dari kejadian. Konfirmasi hanya bisa dikirim dari dalam ${formatDistance(radius)}.`);
      }
      return ruas.confirmIncident(id, state, position);
    }, updated => incident.setData(previous => ({ ...updated, reports: previous?.reports || [] })));
  }

  return <Screen>
    <Header navigation={navigation} title="Detail Kejadian" />
    {notice ? <Feedback message={notice} /> : null}
    {incident.status === 'loading' && !item ? <LoadingState message="Memuat kejadian…" height={240} />
      : incident.status === 'error' && !item ? <ErrorState error={incident.error} title="Kejadian belum bisa dimuat" onRetry={incident.reload} />
        : item && <>
          <GradientCard style={{ gap: 8, paddingRight: 64 }}>
            <View style={[layout.row, { gap: 8 }]}><Badge tone="light">{item.typeLabel}</Badge><Badge tone={item.statusTone} style={item.statusTone === 'primarySolid' && styles.solidOnGradient}>{item.statusLabel}</Badge></View>
            <AppText variant="heading" color={theme.colors.surface} style={{ fontSize: 19, lineHeight: 25, fontFamily: theme.fonts.bold }}>{item.locationLabel || 'Lokasi kejadian'}</AppText>
            <AppText variant="tiny" color="#DDE4FF">{item.reportCount} laporan · terakhir {relativeTime(item.lastActivityAt)}</AppText>
            <View style={{ position: 'absolute', right: 16, top: 16, width: 40, height: 40, borderRadius: 20, backgroundColor: 'rgba(255,255,255,0.14)', alignItems: 'center', justifyContent: 'center' }}><Icon name="alert-triangle" size={20} color={theme.colors.yellow} /></View>
          </GradientCard>
          <View style={{ borderRadius: 16, overflow: 'hidden', borderWidth: 1, borderColor: theme.colors.border }}><LiveMap height={120} incidents={[item]} /></View>
          <Card style={{ gap: 2, paddingVertical: 6 }}>
            <InfoRow label="Keparahan" value={item.severityLabel} />
            <InfoRow label="Berlaku hingga" value={item.active && item.expiresAt ? formatMoment(item.expiresAt) : item.statusLabel} />
            <InfoRow label="Sumber" value="Laporan warga" />
            <InfoRow label="Bobot masih terjadi" value={`${formatNumber(item.ongoingWeight)} · ${item.ongoingAccounts} akun`} />
            <InfoRow label="Bobot sudah selesai" value={`${formatNumber(item.clearedWeight)} · ${item.clearedAccounts} akun`} last />
          </Card>
          <SectionHeading right={<AppText variant="tiny" color={theme.colors.muted}>{item.reports.length} laporan</AppText>}>Laporan warga</SectionHeading>
          <IncidentReports reports={item.reports} />
          <AppText variant="tiny" color={theme.colors.muted}>Status dihitung server dari bobot laporan dan konfirmasi warga. Masa berlaku diperpanjang setiap ada laporan atau konfirmasi "masih terjadi".</AppText>
          {/* ADMIN hanya memoderasi: tidak ikut mengonfirmasi kejadian yang mungkin ia putuskan. */}
          {!isAdmin && <ConfirmBox incident={item} signedIn={signedIn} weight={profile?.weight} onConfirm={confirm} action={action} navigation={navigation}
            distance={distance} radius={radius} locating={locating.busy} locateMessage={locating.message} onRefreshLocation={() => locating.run(locate)} />}
          {isAdmin && item.status === 'disputed' && <Button title="Tinjau sebagai moderator" variant="outline" icon="shield" onPress={() => navigation.navigate('ModerasiKejadian', { incidentId: item.id })} />}
        </>}
  </Screen>;
}

// Status di kartu gradien memakai warna yang sama seperti di layar lain. Terverifikasi (biru pekat)
// diberi garis putih tipis agar tidak tenggelam di atas biru tua.
const styles = StyleSheet.create({
  solidOnGradient: { borderWidth: 1.2, borderColor: 'rgba(255,255,255,0.85)' },
});
