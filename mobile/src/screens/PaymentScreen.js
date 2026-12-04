import { useEffect, useState } from 'react';
import { View } from 'react-native';
import QRCode from 'react-native-qrcode-svg';
import { AppText, Button, Card, Feedback, Header, Icon, InfoRow, Notice, Screen, TextLink, layout } from '../components/ui';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { ruas } from '../services';
import { formatDate, formatRupiah } from '../utils/format';
import { theme } from '../theme';

const POLL_MS = 5000;
const MOCK_PROVIDER = 'qris_tiruan';

function countdown(expiresAt, now) {
  const seconds = Math.max(0, Math.floor((Date.parse(expiresAt) - now) / 1000));
  return { seconds, label: `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}` };
}

export default function PaymentScreen({ route, navigation }) {
  const { refreshProfile } = useAppContext();
  const [checkout, setCheckout] = useState(route.params.checkout);
  const [status, setStatus] = useState(checkout.status);
  const [activeUntil, setActiveUntil] = useState(null);
  const [now, setNow] = useState(Date.now());
  const check = useAction();
  const renew = useAction();
  const remaining = countdown(checkout.expiresAt, now);
  const expired = status === 'expired' || (status === 'pending' && remaining.seconds === 0);

  async function poll() {
    const subscription = await ruas.subscription();
    const latest = subscription.latestTransaction;
    if (latest?.id !== checkout.transactionId) return null;
    setStatus(latest.status);
    if (latest.status === 'paid') {
      setActiveUntil(subscription.activeUntil);
      refreshProfile().catch(() => {});
    }
    return latest.status;
  }

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (status !== 'pending' || expired) return undefined;
    const timer = setInterval(() => { poll().catch(() => {}); }, POLL_MS);
    return () => clearInterval(timer);
  }, [status, expired, checkout.transactionId]);

  function manualCheck() {
    check.run(poll, latest => { if (latest === 'pending') check.setMessage('Pembayaran belum diterima. Status diperiksa otomatis setiap beberapa detik.'); });
  }

  function newCode() {
    renew.run(() => ruas.checkout(), next => { setCheckout(next); setStatus(next.status); });
  }

  if (status === 'paid') {
    return <Screen footer={<Button title="Selesai" onPress={() => navigation.popTo('MainTabs', { screen: 'Profil' })} />}>
      <Header navigation={navigation} title="Pembayaran" subtitle="RUAS Plus" />
      <Card style={{ alignItems: 'center', gap: 10, paddingVertical: 28 }}>
        <View style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: theme.colors.successSoft, alignItems: 'center', justifyContent: 'center' }}><Icon name="check" size={30} color={theme.colors.success} /></View>
        <AppText variant="heading">RUAS Plus aktif</AppText>
        {activeUntil && <AppText variant="caption" color={theme.colors.muted}>Berlaku hingga {formatDate(activeUntil)}</AppText>}
      </Card>
    </Screen>;
  }

  return <Screen footer={<>
    <Feedback message={check.message || renew.message} neutral={Boolean(check.message)} />
    {expired ? <Button title="Buat kode QR baru" busy={renew.busy} onPress={newCode} />
      : <Button title="Saya sudah membayar" busy={check.busy} onPress={manualCheck} />}
    <TextLink color={theme.colors.danger} style={{ alignSelf: 'center', padding: 6 }} onPress={() => navigation.goBack()}>Batalkan</TextLink>
  </>}>
    <Header navigation={navigation} title="Pembayaran" subtitle="RUAS Plus" />
    {checkout.provider === MOCK_PROVIDER && <Notice tone="warning" icon="alert-triangle" title="Mode uji coba. Tidak ada pembayaran sungguhan." />}
    <Card style={{ alignItems: 'center', gap: 12, paddingVertical: 18 }}>
      <View style={[layout.between, { alignSelf: 'stretch' }]}><AppText variant="heading" style={{ letterSpacing: 2 }}>QRIS</AppText><AppText variant="tiny" color={theme.colors.muted}>RUAS</AppText></View>
      <View style={{ opacity: expired ? 0.2 : 1 }}><QRCode value={checkout.qrPayload} size={190} color={theme.colors.dark} backgroundColor={theme.colors.surface} /></View>
      <AppText variant="caption" color={theme.colors.muted}>Total pembayaran</AppText>
      <AppText style={{ fontFamily: theme.fonts.bold, fontSize: 28, lineHeight: 34 }} color={theme.colors.dark}>{formatRupiah(checkout.amount)}</AppText>
      <View style={[layout.row, { gap: 5 }]}><Icon name="clock" size={14} color={expired ? theme.colors.danger : theme.colors.warning} /><AppText variant="tinyStrong" color={expired ? theme.colors.danger : theme.colors.warning}>{expired ? 'Kode QR kedaluwarsa' : `Berlaku ${remaining.label}`}</AppText></View>
    </Card>
    <Card style={{ gap: 2, paddingVertical: 6 }}>
      <InfoRow label="Paket" value="RUAS Plus · 30 hari" />
      <InfoRow label="Total" value={formatRupiah(checkout.amount)} strong last />
    </Card>
    {status === 'failed' && <Notice tone="danger" icon="x-circle" title="Pembayaran gagal" detail="Buat kode QR baru untuk mencoba lagi." />}
    <AppText variant="tiny" color={theme.colors.muted}>Plus aktif setelah penyedia pembayaran mengonfirmasi transaksi. Pembayaran yang diterima setelah kode kedaluwarsa tidak mengaktifkan Plus.</AppText>
  </Screen>;
}
