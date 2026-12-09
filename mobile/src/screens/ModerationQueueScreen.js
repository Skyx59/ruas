import { useState } from 'react';
import { Alert, View } from 'react-native';
import { AppText, Avatar, Badge, Button, Card, Chips, Feedback, Field, Header, IconButton, Notice, ProgressBar, Screen, layout } from '../components/ui';
import { EmptyState, LoadingState, ResourceView } from '../components/states';
import { TypeIcon } from '../components/incidents';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { formatNumber, formatTime, initials } from '../utils/format';
import { validateReason } from '../utils/validation';
import { theme } from '../theme';

/** Dua sisi bobot kejadian yang diperdebatkan: masih terjadi (hijau) dan sudah selesai (merah). */
export function WeightBars({ incident }) {
  const max = Math.max(incident.ongoingWeight, incident.clearedWeight, 1);
  return <View style={{ gap: 6 }}>
    <View style={layout.between}><AppText variant="tiny" color={theme.colors.success}>Masih terjadi {formatNumber(incident.ongoingWeight)} · {incident.ongoingAccounts} akun</AppText><AppText variant="tiny" color={theme.colors.danger}>Sudah selesai {formatNumber(incident.clearedWeight)} · {incident.clearedAccounts} akun</AppText></View>
    <View style={[layout.row, { gap: 4 }]}>
      <View style={layout.flex}><ProgressBar value={incident.ongoingWeight} max={max} color={theme.colors.success} /></View>
      <View style={layout.flex}><ProgressBar value={incident.clearedWeight} max={max} color={theme.colors.danger} /></View>
    </View>
  </View>;
}

const percent = value => `${formatNumber(value * 100, 0)}%`;

/** Akun dengan rasio laporan terbantah tinggi; admin bisa memblokirnya dengan alasan. */
function RiskyAccountCard({ account, onBlocked }) {
  const [blocking, setBlocking] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState(null);
  const action = useAction();
  const name = account.displayName || account.email || `Akun ${account.id.slice(0, 4)}`;
  function block() {
    const problem = validateReason(reason);
    setError(problem);
    if (problem) return;
    Alert.alert(`Blokir ${name}?`, 'Akun langsung tidak bisa masuk dan semua sesinya diakhiri. Admin bisa mengaktifkannya lagi.', [
      { text: 'Batal', style: 'cancel' },
      { text: 'Blokir', style: 'destructive', onPress: () => action.run(() => ruas.blockUser(account.id, reason), () => { setBlocking(false); onBlocked(); }) },
    ]);
  }
  return <Card style={{ gap: 10 }}>
    <View style={layout.row}>
      <Avatar label={initials(name)} size={40} tone="warning" />
      <View style={layout.flex}>
        <AppText variant="label" numberOfLines={1}>{name}</AppText>
        {account.email && account.displayName ? <AppText variant="tiny" color={theme.colors.muted} numberOfLines={1}>{account.email}</AppText> : null}
      </View>
      <Badge tone={account.isActive ? 'muted' : 'danger'}>{account.isActive ? account.levelLabel : 'Diblokir'}</Badge>
    </View>
    <View style={layout.between}>
      <AppText variant="tiny" color={theme.colors.danger}>{account.refuted} dari {account.reports} laporan terbantah ({percent(account.refutedRatio)})</AppText>
      <AppText variant="tiny" color={theme.colors.muted}>{account.supported} terdukung</AppText>
    </View>
    <ProgressBar value={account.refutedRatio} max={1} color={theme.colors.danger} />
    {account.isActive && !blocking && <Button title="Blokir akun" small variant="danger" onPress={() => setBlocking(true)} />}
    {blocking && <>
      <Field label="Alasan pemblokiran" placeholder="Contoh: laporan palsu berulang" value={reason} onChangeText={setReason} maxLength={500} error={error} />
      <Feedback message={action.message} />
      <View style={layout.row}><Button title="Batal" variant="outline" small onPress={() => setBlocking(false)} /><Button title="Blokir" variant="danger" small busy={action.busy} onPress={block} /></View>
    </>}
  </Card>;
}

export default function ModerationQueueScreen({ navigation }) {
  const { isAdmin } = useAppContext();
  const [tab, setTab] = useState('disputed');
  const queue = useResource(() => ruas.moderationQueue(), [isAdmin], { enabled: isAdmin });
  if (!isAdmin) return <Screen><Header navigation={navigation} title="Antrean Moderasi" /><Notice tone="danger" icon="lock" title="Khusus admin" /></Screen>;
  const data = queue.data;
  const pending = data ? data.disputed.length + data.riskyAccounts.filter(account => account.isActive).length : null;
  return <Screen>
    <Header navigation={navigation} title="Antrean Moderasi" subtitle={pending == null ? 'Khusus admin' : `Khusus admin · ${pending} perlu tindakan`}
      trailing={<IconButton icon="key" accessibilityLabel="Kelola API key" onPress={() => navigation.navigate('KelolaApiKey')} />} />
    <Chips options={[
      { value: 'disputed', label: `Diperdebatkan${data ? ` · ${data.disputed.length}` : ''}` },
      { value: 'risky', label: `Akun berisiko${data ? ` · ${data.riskyAccounts.length}` : ''}` },
    ]} value={tab} onChange={setTab} />
    <ResourceView resource={queue} loading={<LoadingState message="Memuat antrean…" />} errorTitle="Antrean belum bisa dimuat">
      {value => tab === 'disputed' ? <>
        <AppText variant="tiny" color={theme.colors.muted}>Kejadian diperdebatkan menunggu keputusan admin yang tidak ikut melapor atau mengonfirmasi. Admin tidak bisa memberi status terverifikasi.</AppText>
        {!value.disputed.length ? <EmptyState icon="check-circle" title="Tidak ada kejadian diperdebatkan" detail="Semua kejadian aktif sudah diputuskan oleh bobot warga." />
          : value.disputed.map(item => <Card key={item.id} style={{ gap: 12 }}>
            <View style={layout.row}>
              <TypeIcon type={item.type} />
              <View style={layout.flex}><AppText variant="label" numberOfLines={1}>{item.typeLabel}{item.locationLabel ? ` di ${item.locationLabel}` : ''}</AppText><AppText variant="tiny" color={theme.colors.muted}>{item.reportCount} laporan · keparahan {item.severityLabel.toLowerCase()}</AppText></View>
            </View>
            <WeightBars incident={item} />
            <View style={layout.between}><AppText variant="tiny" color={theme.colors.muted}>Dibuka {formatTime(item.createdAt)} · aktivitas terakhir {formatTime(item.lastActivityAt)}</AppText><Button title="Tinjau" small onPress={() => navigation.navigate('ModerasiKejadian', { incidentId: item.id })} /></View>
          </Card>)}
      </> : <>
        <AppText variant="tiny" color={theme.colors.muted}>Akun dengan minimal {value.minReports} laporan yang {percent(value.refutedRatioThreshold)} atau lebih laporannya terbantah. Periksa laporannya di detail kejadian sebelum memblokir.</AppText>
        {!value.riskyAccounts.length ? <EmptyState icon="users" title="Tidak ada akun berisiko" detail="Belum ada akun yang rasio laporan terbantahnya mencapai batas." />
          : value.riskyAccounts.map(account => <RiskyAccountCard key={account.id} account={account} onBlocked={queue.reload} />)}
      </>}
    </ResourceView>
  </Screen>;
}
