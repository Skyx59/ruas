import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Badge, Button, Card, Feedback, GradientCard, Header, Icon, Screen, layout, Notice } from '../components/ui';
import { ErrorState, LoadingState, PartnerBanner } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { isUnavailable } from '../services/createApiClient';
import { formatDate, formatRupiah } from '../utils/format';
import { theme } from '../theme';

function Feature({ text, light = false }) {
  return <View style={[layout.row, { gap: 8 }]}><Icon name="check" size={15} color={light ? theme.colors.yellow : theme.colors.success} /><AppText variant="caption" color={light ? theme.colors.surface : theme.colors.text}>{text}</AppText></View>;
}

export default function PlansScreen({ navigation }) {
  const { signedIn, plan, isAdmin } = useAppContext();
  const plans = useResource(() => ruas.plans(), []);
  const subscription = useResource(() => ruas.subscription(), [signedIn, isAdmin], { enabled: signedIn && !isAdmin });
  const action = useAction();
  const [checkoutError, setCheckoutError] = useState(null);
  const free = plans.data?.find(item => item.code === 'gratis');
  const plus = plans.data?.find(item => item.code === 'plus');
  const activeUntil = subscription.data?.activeUntil;
  const current = subscription.data?.plan || plan;

  function pay() {
    if (!signedIn) return navigation.navigate('Login');
    setCheckoutError(null);
    action.run(async () => {
      try { return await ruas.checkout(); } catch (error) { setCheckoutError(error); throw error; }
    }, checkout => navigation.navigate('PembayaranQris', { checkout }));
  }

  // ADMIN hanya memoderasi dan tidak berlangganan: paket tetap bisa dilihat, tanpa tombol bayar.
  return <Screen footer={plus && !isAdmin ? <>
    {checkoutError && isUnavailable(checkoutError) ? <PartnerBanner title="Pembayaran belum tersedia" detail={checkoutError.message} /> : <Feedback message={action.message} />}
    {current === 'plus' && <AppText variant="tiny" color={theme.colors.muted} style={{ textAlign: 'center' }}>Membayar lagi memperbarui masa aktif menjadi {plus.periodDays} hari sejak pembayaran, tidak ditambahkan ke sisa masa aktif.</AppText>}
    <Button title={current === 'plus' ? 'Perbarui masa aktif' : 'Lanjut ke pembayaran'} busy={action.busy} onPress={pay} />
    <AppText variant="tiny" color={theme.colors.muted} style={{ textAlign: 'center' }}>Tanpa perpanjangan otomatis. Bisa berhenti kapan saja.</AppText>
  </> : null}>
    <Header navigation={navigation} title="RUAS Plus" subtitle="Untuk yang melewati rute sama setiap hari" />
    {isAdmin && <Notice icon="shield" title="Akun admin tidak berlangganan" detail="Plus adalah fitur pengguna. Akun admin RUAS hanya memoderasi." />}
    {plans.status === 'loading' && !plans.data ? <LoadingState message="Memuat paket…" height={260} />
      : plans.status === 'error' && !plans.data ? <ErrorState error={plans.error} title="Paket belum bisa dimuat" onRetry={plans.reload} />
        : <>
          {free && <Card style={{ gap: 10 }}>
            <View style={layout.between}><AppText variant="heading">{free.name}</AppText>{current === 'gratis' && <Badge tone="muted">Paket Anda</Badge>}</View>
            <Feature text="Cari rute dan lihat peta risiko" />
            <Feature text="Lapor dan konfirmasi kejadian" />
            {free.features.map(text => <Feature key={text} text={text} />)}
            <Feature text={`${free.savedRouteLimit} rute tersimpan`} />
          </Card>}
          {plus && <GradientCard style={{ gap: 10 }}>
            <View style={layout.between}>
              <Badge tone="plus">PLUS</Badge>
              <View style={[layout.row, { alignItems: 'baseline', gap: 4 }]}>
                <AppText style={{ fontFamily: theme.fonts.bold, fontSize: 24, lineHeight: 31 }} color={theme.colors.surface}>{formatRupiah(plus.price)}</AppText>
                <AppText variant="caption" color="#DDE4FF">/{plus.periodDays} hari</AppText>
              </View>
            </View>
            {current === 'plus' && activeUntil && <Badge tone="light">Aktif hingga {formatDate(activeUntil, { weekday: false })}</Badge>}
            <Feature light text={`${plus.savedRouteLimit} rute tersimpan`} />
            {plus.features.filter(text => !free?.features.includes(text)).map(text => <Feature light key={text} text={text} />)}
          </GradientCard>}
          <View style={[layout.row, { gap: 8 }]}><Icon name="shield" size={15} color={theme.colors.success} /><AppText variant="tiny" color={theme.colors.muted} style={layout.flex}>Informasi bahaya di jalan tetap gratis untuk semua pengguna.</AppText></View>
        </>}
  </Screen>;
}
