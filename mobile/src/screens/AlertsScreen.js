import { Pressable, View } from 'react-native';
import { AppText, Badge, Card, Header, Icon, Screen, layout } from '../components/ui';
import { EmptyState, LoadingState, ResourceView } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { relativeTime } from '../utils/format';
import { theme } from '../theme';

/** Peringatan risiko untuk rute tersimpan (Plus), dihitung server saat halaman dibuka. */
export default function AlertsScreen({ navigation }) {
  const { signedIn, plan, applySavedRoute } = useAppContext();
  const plus = signedIn && plan === 'plus';
  const saved = useResource(() => ruas.savedRoutes(), [plus], { enabled: plus });
  const alerts = useResource(() => ruas.alerts(), [plus, saved.data?.items.length], { enabled: plus && Boolean(saved.data?.items.length) });

  function open(alert) {
    const route = saved.data?.items.find(item => item.id === alert.savedRouteId);
    if (!route) return;
    applySavedRoute(route);
    navigation.navigate('RekomendasiRute');
  }

  let body;
  if (!signedIn) {
    body = <EmptyState icon="bell" title="Masuk untuk menerima peringatan" detail="Peringatan dikirim untuk rute yang Anda simpan." action="Masuk" onAction={() => navigation.navigate('Login')} />;
  } else if (plan !== 'plus') {
    body = <EmptyState icon="bell" title="Peringatan rute ada di RUAS Plus" detail="RUAS memeriksa rute tersimpan Anda dan memberi tahu bila ada banjir, kemacetan, atau hambatan di jalurnya."
      action="Lihat paket" onAction={() => navigation.navigate('PaketPlus')} />;
  } else {
    body = <ResourceView resource={saved} loading={<LoadingState message="Memeriksa rute tersimpan…" height={120} />} errorTitle="Rute tersimpan belum bisa dimuat"
      isEmpty={value => !value.items.length}
      empty={<EmptyState icon="bookmark" title="Belum ada rute tersimpan" detail="Simpan rute yang sering Anda lewati untuk menerima peringatan." action="Cari rute"
        onAction={() => navigation.navigate('PilihLokasi', { selection: 'destination', search: true })} />}>
      {() => <ResourceView resource={alerts} loading={<LoadingState message="Memeriksa kondisi jalan…" height={120} />} errorTitle="Peringatan belum bisa dimuat">
        {items => [...items].sort((a, b) => b.riskScore - a.riskScore).map(alert => <Pressable key={alert.savedRouteId} accessibilityRole="button" onPress={() => open(alert)}>
          <Card style={{ gap: 6 }}>
            <View style={layout.between}>
              <AppText variant="label" numberOfLines={1} style={layout.flex}>{alert.name}</AppText>
              <Badge tone={alert.riskTone}>Risiko {alert.riskLevel.toLowerCase()}</Badge>
            </View>
            <AppText variant="caption" color={theme.colors.muted}>{alert.reasons[0] || 'Tidak ada kejadian di jalur ini.'}</AppText>
            <View style={layout.between}>
              <AppText variant="tiny" color={theme.colors.muted}>Diperiksa {relativeTime(alert.evaluatedAt)}</AppText>
              <Icon name="chevron-right" size={16} color={theme.colors.muted} />
            </View>
          </Card>
        </Pressable>)}
      </ResourceView>}
    </ResourceView>;
  }

  return <Screen>
    <Header navigation={navigation} title="Peringatan" subtitle="Kondisi jalan di rute tersimpan Anda" />
    {body}
  </Screen>;
}
