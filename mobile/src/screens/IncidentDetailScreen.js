import { View } from 'react-native';
import { AppText, Badge, Button, Card, Feedback, GradientCard, Header, Icon, InfoRow, Screen, SectionHeading, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import LiveMap from '../components/LiveMap';
import { IncidentReports } from '../components/reports';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { formatMoment, formatNumber, relativeTime } from '../utils/format';
import { theme } from '../theme';

const answers = { ongoing: 'Masih terjadi', cleared: 'Sudah selesai' };

function ConfirmBox({ incident, signedIn, weight, onConfirm, action, navigation }) {
  const question = `Masih ada ${incident.typeLabel.toLowerCase()} di sini?`;
  let note = weight != null ? `Konfirmasi Anda menambah bobot ${formatNumber(weight)}.` : 'Konfirmasi Anda menambah bobot sesuai tingkat pelapor Anda.';
  if (!incident.active) note = 'Kejadian ini sudah tidak aktif, jadi tidak bisa dikonfirmasi.';
  else if (incident.canConfirm === false) note = 'Anda ikut melaporkan kejadian ini, jadi tidak bisa mengonfirmasinya.';
  else if (incident.myConfirmation) note = `Jawaban Anda: ${answers[incident.myConfirmation]}. Anda bisa mengubahnya.`;
  const disabled = !incident.active || incident.canConfirm === false;
  return <GradientCard colors={['#FFF9EB', '#FFF0D9']} style={{ gap: 12 }}>
    <View style={[layout.row, { alignItems: 'flex-start' }]}>
      <View style={{ width: 34, height: 34, borderRadius: 10, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' }}><Icon name="info" size={18} color={theme.colors.warning} /></View>
      <View style={layout.flex}><AppText variant="label">{question}</AppText><AppText variant="tiny" color={theme.colors.muted}>{note}</AppText></View>
    </View>
    <Feedback message={action.message} />
    {signedIn ? <View style={layout.row}>
      <Button title="Masih terjadi" style={layout.flex} disabled={disabled} busy={action.busy} variant={incident.myConfirmation === 'cleared' ? 'outline' : 'primary'} onPress={() => onConfirm('ongoing')} />
      <Button title="Sudah selesai" style={layout.flex} disabled={disabled || action.busy} variant={incident.myConfirmation === 'cleared' ? 'primary' : 'outline'} onPress={() => onConfirm('cleared')} />
    </View> : <Button title="Masuk untuk konfirmasi" variant="outline" onPress={() => navigation.navigate('Login')} />}
  </GradientCard>;
}

export default function IncidentDetailScreen({ route, navigation }) {
  const { signedIn, isAdmin, profile } = useAppContext();
  const id = route.params?.incidentId;
  const incident = useResource(() => ruas.getIncident(id), [id, signedIn]);
  const action = useAction();
  const item = incident.data;

  function confirm(state) {
    action.run(() => ruas.confirmIncident(id, state), updated => incident.setData(previous => ({ ...updated, reports: previous?.reports || [] })));
  }

  return <Screen>
    <Header navigation={navigation} title="Detail Kejadian" />
    {incident.status === 'loading' && !item ? <LoadingState message="Memuat kejadian…" height={240} />
      : incident.status === 'error' && !item ? <ErrorState error={incident.error} title="Kejadian belum bisa dimuat" onRetry={incident.reload} />
        : item && <>
          <GradientCard style={{ gap: 8, paddingRight: 64 }}>
            <View style={[layout.row, { gap: 8 }]}><Badge tone="light">{item.typeLabel}</Badge><Badge tone={item.statusTone === 'muted' ? 'light' : item.statusTone}>{item.statusLabel}</Badge></View>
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
          <ConfirmBox incident={item} signedIn={signedIn} weight={profile?.weight} onConfirm={confirm} action={action} navigation={navigation} />
          {isAdmin && item.status === 'disputed' && <Button title="Tinjau sebagai moderator" variant="outline" icon="shield" onPress={() => navigation.navigate('ModerasiKejadian', { incidentId: item.id })} />}
        </>}
  </Screen>;
}
