import { View } from 'react-native';
import { AppText, Button, Card, Header, IconButton, Notice, ProgressBar, Screen, layout } from '../components/ui';
import { EmptyState, LoadingState, ResourceView } from '../components/states';
import { TypeIcon } from '../components/incidents';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { formatNumber, formatTime } from '../utils/format';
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

export default function ModerationQueueScreen({ navigation }) {
  const { isAdmin } = useAppContext();
  const queue = useResource(() => ruas.disputedIncidents(), [isAdmin], { enabled: isAdmin });
  if (!isAdmin) return <Screen><Header navigation={navigation} title="Antrean Moderasi" /><Notice tone="danger" icon="lock" title="Khusus admin" /></Screen>;
  return <Screen>
    <Header navigation={navigation} title="Antrean Moderasi" subtitle={queue.data ? `Khusus admin · ${queue.data.length} perlu tindakan` : 'Khusus admin'}
      trailing={<IconButton icon="key" accessibilityLabel="Kelola API key" onPress={() => navigation.navigate('KelolaApiKey')} />} />
    <AppText variant="tiny" color={theme.colors.muted}>Kejadian diperdebatkan menunggu keputusan admin yang tidak ikut melapor atau mengonfirmasi. Admin tidak bisa memberi status terverifikasi.</AppText>
    <ResourceView resource={queue} loading={<LoadingState message="Memuat antrean…" />} errorTitle="Antrean belum bisa dimuat"
      empty={<EmptyState icon="check-circle" title="Tidak ada kejadian diperdebatkan" detail="Semua kejadian aktif sudah diputuskan oleh bobot warga." />}>
      {items => items.map(item => <Card key={item.id} style={{ gap: 12 }}>
        <View style={layout.row}>
          <TypeIcon type={item.type} />
          <View style={layout.flex}><AppText variant="label" numberOfLines={1}>{item.typeLabel}{item.locationLabel ? ` di ${item.locationLabel}` : ''}</AppText><AppText variant="tiny" color={theme.colors.muted}>{item.reportCount} laporan · keparahan {item.severityLabel.toLowerCase()}</AppText></View>
        </View>
        <WeightBars incident={item} />
        <View style={layout.between}><AppText variant="tiny" color={theme.colors.muted}>Dibuka {formatTime(item.createdAt)} · aktivitas terakhir {formatTime(item.lastActivityAt)}</AppText><Button title="Tinjau" small onPress={() => navigation.navigate('ModerasiKejadian', { incidentId: item.id })} /></View>
      </Card>)}
    </ResourceView>
    <Notice icon="info" detail="Daftar akun berisiko (rasio laporan terbantah tinggi) menyusul bersama endpoint antrean moderasi di server." />
  </Screen>;
}
