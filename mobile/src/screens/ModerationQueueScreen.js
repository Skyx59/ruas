import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Avatar, Badge, Button, Card, Chips, Header, IconButton, Notice, ProgressBar, Screen, layout } from '../components/ui';
import { EmptyState, LoadingState, ResourceView } from '../components/states';
import { TypeIcon } from '../components/incidents';
import { ModerationDialog } from '../components/moderation';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { formatNumber, formatTime, initials } from '../utils/format';
import { theme } from '../theme';

/** Dua sisi bobot kejadian yang diperdebatkan: masih terjadi (hijau) dan sudah selesai (merah). */
export function WeightBars({ incident }) {
  const max = Math.max(incident.ongoingWeight, incident.clearedWeight, 1);
  return <View style={{ gap: 6 }}>
    <View style={layout.between}><AppText variant="tiny" color={theme.colors.success}>Masih terjadi: {incident.ongoingAccounts} orang (bobot {formatNumber(incident.ongoingWeight)})</AppText><AppText variant="tiny" color={theme.colors.dangerText}>Sudah selesai: {incident.clearedAccounts} orang (bobot {formatNumber(incident.clearedWeight)})</AppText></View>
    <View style={[layout.row, { gap: 4 }]}>
      <View style={layout.flex}><ProgressBar value={incident.ongoingWeight} max={max} color={theme.colors.success} /></View>
      <View style={layout.flex}><ProgressBar value={incident.clearedWeight} max={max} color={theme.colors.danger} /></View>
    </View>
  </View>;
}

const percent = value => `${formatNumber(value * 100, 0)}%`;

/** Akun dengan rasio laporan terbantah tinggi; admin bisa memblokirnya lewat popup dengan catatan opsional. */
function RiskyAccountCard({ account, onBlocked }) {
  const [blocking, setBlocking] = useState(false);
  const name = account.displayName || account.email || `Akun ${account.id.slice(0, 4)}`;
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
    {account.isActive && <Button title="Blokir akun" small variant="danger" icon="user-x" onPress={() => setBlocking(true)} />}
    <ModerationDialog kind={blocking ? 'block' : null} name={name} onClose={() => setBlocking(false)}
      onConfirm={note => ruas.blockUser(account.id, note).then(onBlocked)} />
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
    <Header navigation={navigation} title="Antrean Moderasi" subtitle={pending == null ? 'Khusus admin' : `${pending} perlu ditinjau`}
      trailing={<IconButton icon="key" accessibilityLabel="Kelola API key" onPress={() => navigation.navigate('KelolaApiKey')} />} />
    <Chips options={[
      { value: 'disputed', label: `Diperdebatkan${data ? ` (${data.disputed.length})` : ''}` },
      { value: 'risky', label: `Akun berisiko${data ? ` (${data.riskyAccounts.length})` : ''}` },
    ]} value={tab} onChange={setTab} />
    <ResourceView resource={queue} loading={<LoadingState message="Memuat antrean…" />} errorTitle="Antrean belum bisa dimuat">
      {value => tab === 'disputed' ? <>
        <AppText variant="tiny" color={theme.colors.muted}>Kejadian diperdebatkan menunggu keputusan admin yang tidak ikut melapor atau mengonfirmasi. Admin tidak bisa memberi status terverifikasi.</AppText>
        {!value.disputed.length ? <EmptyState icon="check-circle" title="Tidak ada kejadian diperdebatkan" detail="Semua kejadian aktif sudah diputuskan oleh bobot warga." />
          : value.disputed.map(item => <Card key={item.id} style={{ gap: 12 }}>
            <View style={layout.row}>
              <TypeIcon type={item.type} />
              <View style={layout.flex}><AppText variant="label" numberOfLines={1}>{item.typeLabel}{item.locationLabel ? ` di ${item.locationLabel}` : ''}</AppText><AppText variant="tiny" color={theme.colors.muted}>{item.reportCount} laporan, keparahan {item.severityLabel.toLowerCase()}</AppText></View>
            </View>
            <WeightBars incident={item} />
            <View style={layout.between}><AppText variant="tiny" color={theme.colors.muted}>Dibuka {formatTime(item.createdAt)}, terakhir aktif {formatTime(item.lastActivityAt)}</AppText><Button title="Tinjau" small onPress={() => navigation.navigate('ModerasiKejadian', { incidentId: item.id })} /></View>
          </Card>)}
      </> : <>
        <AppText variant="tiny" color={theme.colors.muted}>Akun dengan minimal {value.minReports} laporan yang {percent(value.refutedRatioThreshold)} atau lebih laporannya terbantah. Periksa laporannya di detail kejadian sebelum memblokir.</AppText>
        {!value.riskyAccounts.length ? <EmptyState icon="users" title="Tidak ada akun berisiko" detail="Belum ada akun yang rasio laporan terbantahnya mencapai batas." />
          : value.riskyAccounts.map(account => <RiskyAccountCard key={account.id} account={account} onBlocked={queue.reload} />)}
      </>}
    </ResourceView>
  </Screen>;
}
