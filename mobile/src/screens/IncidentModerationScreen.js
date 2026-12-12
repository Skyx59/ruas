import { useState } from 'react';
import { Alert, View } from 'react-native';
import { AppText, Button, Card, Feedback, Field, Header, InfoRow, Notice, Screen, SectionHeading, layout } from '../components/ui';
import { IncidentReports } from '../components/reports';
import { ModerationDialog } from '../components/moderation';
import { ErrorState, LoadingState } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { formatMoment, relativeTime } from '../utils/format';
import { validateReason } from '../utils/validation';
import { theme } from '../theme';
import { WeightBars } from './ModerationQueueScreen';

/** Aksi ADMIN per laporan: hapus sebagai spam (abu, hanya laporan ini) atau blokir akun pelapor (merah).
 *  Keduanya membuka popup konfirmasi dengan catatan opsional; server mencatat aksinya di moderation_logs. */
function ReportActions({ report, name, account, onOpen }) {
  const own = report.reporter?.id === account?.id;
  return <View style={[layout.row, { gap: 8, marginTop: 6 }]}>
    <Button title="Hapus sebagai spam" small variant="neutral" icon="trash-2" onPress={() => onOpen({ kind: 'spam', report, name })} />
    {report.reporter && !own && <Button title="Blokir akun" small variant="danger" icon="user-x" onPress={() => onOpen({ kind: 'block', report, name })} />}
  </View>;
}

const decisions = { resolved: 'Tetapkan Selesai', confirmed: 'Tetapkan Terkonfirmasi' };

export default function IncidentModerationScreen({ route, navigation }) {
  const { isAdmin, account } = useAppContext();
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(null);
  const id = route.params?.incidentId;
  const incident = useResource(() => ruas.getIncident(id), [id], { enabled: isAdmin });
  // Batas rasio terbantah (refuted_max) dibaca dari server untuk menyorot pelapor; tidak disimpan di mobile.
  const credibility = useResource(() => ruas.credibility(), [isAdmin], { enabled: isAdmin });
  const [reason, setReason] = useState('');
  const [reasonError, setReasonError] = useState(null);
  const action = useAction();
  const item = incident.data;

  function decide(decision) {
    const error = validateReason(reason);
    setReasonError(error);
    if (error) return;
    Alert.alert(decisions[decision], 'Keputusan ini dicatat di log moderasi beserta alasan Anda dan tidak bisa dibatalkan.', [
      { text: 'Batal', style: 'cancel' },
      { text: 'Tetapkan', onPress: () => action.run(() => ruas.resolveIncident(id, decision, reason), updated => { incident.setData(previous => ({ ...updated, reports: previous?.reports || [] })); setReason(''); }) },
    ]);
  }

  if (!isAdmin) return <Screen><Header navigation={navigation} title="Tinjau Kejadian" /><Notice tone="danger" icon="lock" title="Khusus admin" /></Screen>;
  const open = item?.status === 'disputed';
  return <Screen footer={open ? <>
    <Feedback message={action.message} />
    <Button title={decisions.resolved} busy={action.busy} style={{ alignSelf: 'stretch' }} onPress={() => decide('resolved')} />
    <Button title={decisions.confirmed} variant="outline" disabled={action.busy} style={{ alignSelf: 'stretch' }} onPress={() => decide('confirmed')} />
  </> : null}>
    <Header navigation={navigation} title="Tinjau Kejadian" subtitle={item ? `${item.typeLabel}${item.locationLabel ? ` di ${item.locationLabel}` : ''}` : undefined} />
    {incident.status === 'loading' && !item ? <LoadingState message="Memuat kejadian…" />
      : incident.status === 'error' && !item ? <ErrorState error={incident.error} title="Kejadian belum bisa dimuat" onRetry={incident.reload} />
        : item && <>
          <Card><WeightBars incident={item} /></Card>
          <Card style={{ gap: 2, paddingVertical: 6 }}>
            <InfoRow label="Status" value={item.statusLabel} />
            <InfoRow label="Laporan" value={`${item.reportCount} laporan`} />
            <InfoRow label="Keparahan" value={item.severityLabel} />
            <InfoRow label="Aktivitas terakhir" value={relativeTime(item.lastActivityAt)} />
            <InfoRow label="Berlaku hingga" value={item.expiresAt ? formatMoment(item.expiresAt) : '—'} last />
          </Card>
          <SectionHeading right={<AppText variant="tiny" color={theme.colors.muted}>{item.reports.length} laporan</AppText>}>Laporan di dalam kejadian</SectionHeading>
          <IncidentReports reports={item.reports} refutedWarning={credibility.data?.progress?.refutedMax}
            renderActions={(report, name) => <ReportActions report={report} name={name} account={account} onOpen={setPending} />} />
          <Feedback message={notice} success />
          <ModerationDialog kind={pending?.kind} name={pending?.name} onClose={() => setPending(null)} onConfirm={note => {
            const { kind, report, name } = pending;
            const run = kind === 'spam' ? ruas.removeSpamReport(report.id, note) : ruas.blockUser(report.reporter.id, note);
            return run.then(() => {
              // Kejadian tanpa laporan tersisa tidak lagi ada di server, jadi kembali ke antrean.
              if (kind === 'spam' && item.reports.length <= 1) { navigation.goBack(); return; }
              setNotice(kind === 'spam' ? 'Laporan dihapus sebagai spam.' : `${name} diblokir.`);
              incident.reload();
            });
          }} />
          {open ? <>
            <Field label="Alasan keputusan" placeholder="Contoh: CCTV Dishub 08.40, air sudah surut" value={reason} onChangeText={setReason} multiline maxLength={500} inputStyle={{ minHeight: 70, textAlignVertical: 'top' }} error={reasonError} />
            <AppText variant="tiny" color={theme.colors.muted}>Hanya admin yang tidak ikut melapor atau mengonfirmasi kejadian ini yang dapat memutuskannya. Tingkat dan rasio terbantah pelapor dihitung server.</AppText>
          </> : <Notice tone="success" icon="check-circle" title={`Kejadian sudah ${item.statusLabel.toLowerCase()}`} detail="Tidak ada keputusan yang perlu diambil." />}
        </>}
  </Screen>;
}
