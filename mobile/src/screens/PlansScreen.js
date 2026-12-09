import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Button, Card, Feedback, Header, Icon, Screen, layout, Notice } from '../components/ui';
import { ErrorState, LoadingState, PartnerBanner } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { isUnavailable } from '../services/createApiClient';
import { formatDate, formatRupiah } from '../utils/format';
import { theme } from '../theme';

function Feature({ text }) {
  return <View style={[layout.row, { gap: 8, alignItems: 'flex-start' }]}><Icon name="check" size={15} color={theme.colors.success} style={{ marginTop: 2 }} /><AppText variant="caption" style={layout.flex}>{text}</AppText></View>;
}

/** Kartu paket. Gratis dan Plus memakai susunan yang sama: nama dan status di kiri, harga di kanan. */
function PlanCard({ name, price, period, current, highlight, note, children }) {
  return <Card style={[{ gap: 10 }, highlight && { borderColor: theme.colors.primary, borderWidth: 1.5 }]}>
    <View style={[layout.between, { alignItems: 'flex-start' }]}>
      <View style={{ gap: 2 }}>
        <AppText variant="heading">{name}</AppText>
        {current && <AppText variant="tiny" color={theme.colors.success}>{current}</AppText>}
      </View>
      <View style={{ alignItems: 'flex-end' }}>
        <AppText variant="heading" color={theme.colors.dark}>{price}</AppText>
        {period && <AppText variant="tiny" color={theme.colors.muted}>{period}</AppText>}
      </View>
    </View>
    <View style={layout.divider} />
    {children}
    {note && <AppText variant="tiny" color={theme.colors.muted}>{note}</AppText>}
  </Card>;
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
    <Button title={current === 'plus' ? 'Perpanjang Plus' : 'Langganan Plus'} busy={action.busy} onPress={pay} />
  </> : null}>
    <Header navigation={navigation} title="RUAS Plus" subtitle="Untuk yang melewati rute sama setiap hari" />
    {isAdmin && <Notice icon="shield" title="Akun admin tidak berlangganan" detail="Plus adalah fitur pengguna. Akun admin RUAS hanya memoderasi." />}
    {plans.status === 'loading' && !plans.data ? <LoadingState message="Memuat paket…" height={260} />
      : plans.status === 'error' && !plans.data ? <ErrorState error={plans.error} title="Paket belum bisa dimuat" onRetry={plans.reload} />
        : <>
          {free && <PlanCard name={free.name} price="Rp0" current={current === 'gratis' ? 'Paket Anda' : null}>
            <Feature text="Cari rute dan lihat peta risiko" />
            <Feature text="Lapor dan konfirmasi kejadian" />
            {free.features.map(text => <Feature key={text} text={text} />)}
            <Feature text={`${free.savedRouteLimit} rute tersimpan`} />
          </PlanCard>}
          {plus && <PlanCard name="Plus" price={formatRupiah(plus.price)} period={`per ${plus.periodDays} hari`} highlight
            current={current === 'plus' ? (activeUntil ? `Aktif sampai ${formatDate(activeUntil, { weekday: false })}` : 'Paket Anda') : null}
            note={current === 'plus' ? `Memperpanjang menghitung ulang ${plus.periodDays} hari sejak pembayaran, bukan menambah sisa masa aktif.` : `Dibayar sekali untuk ${plus.periodDays} hari, tidak diperpanjang otomatis.`}>
            <Feature text={`${plus.savedRouteLimit} rute tersimpan`} />
            {plus.features.filter(text => !free?.features.includes(text)).map(text => <Feature key={text} text={text} />)}
          </PlanCard>}
          <View style={[layout.row, { gap: 8 }]}><Icon name="shield" size={15} color={theme.colors.success} /><AppText variant="tiny" color={theme.colors.muted} style={layout.flex}>Info kejadian di jalan tetap gratis untuk semua orang.</AppText></View>
        </>}
  </Screen>;
}
