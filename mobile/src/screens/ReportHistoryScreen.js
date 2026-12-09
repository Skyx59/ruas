import { Pressable, View } from 'react-native';
import { AppText, Badge, Card, Header, Icon, Screen, layout } from '../components/ui';
import { EmptyState, LoadingState, ResourceView } from '../components/states';
import { typeVisuals } from '../components/incidents';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { relativeTime } from '../utils/format';
import { theme } from '../theme';

/** Laporan yang pernah dikirim akun ini, terbaru di atas. */
export default function ReportHistoryScreen({ navigation }) {
  const reports = useResource(() => ruas.myReports(), []);
  return <Screen>
    <Header navigation={navigation} title="Riwayat Laporan" subtitle="Laporan yang pernah Anda kirim" />
    <ResourceView resource={reports} loading={<LoadingState message="Memuat riwayat laporan…" height={140} />} errorTitle="Riwayat belum bisa dimuat"
      empty={<EmptyState icon="file-text" title="Belum ada laporan" detail="Laporan yang Anda kirim dari tab Lapor akan muncul di sini." action="Buat laporan" onAction={() => navigation.navigate('MainTabs', { screen: 'Lapor' })} />}>
      {items => items.map(report => {
        const visual = typeVisuals[report.type] || typeVisuals.obstacle;
        return <Pressable key={report.id} accessibilityRole="button" disabled={!report.incidentId} onPress={() => navigation.navigate('DetailKejadian', { incidentId: report.incidentId })}>
          <Card style={{ gap: 6, padding: 12 }}>
            <View style={layout.between}>
              <View style={[layout.row, { gap: 6, flexShrink: 1 }]}>
                <Icon name={visual.icon} size={16} color={visual.color} />
                <AppText variant="label" numberOfLines={1}>{report.typeLabel} {report.severityLabel.toLowerCase()}</AppText>
              </View>
              {report.incidentStatusLabel ? <Badge tone={report.incidentStatusTone}>{report.incidentStatusLabel}</Badge> : null}
            </View>
            {report.locationLabel ? <AppText variant="caption" numberOfLines={1}>{report.locationLabel}</AppText> : null}
            <AppText variant="tiny" color={theme.colors.muted}>{relativeTime(report.createdAt)}</AppText>
          </Card>
        </Pressable>;
      })}
    </ResourceView>
  </Screen>;
}
