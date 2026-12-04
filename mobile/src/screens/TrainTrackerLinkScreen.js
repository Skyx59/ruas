import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Button, Card, Feedback, Field, Header, Icon, Notice, Screen, layout } from '../components/ui';
import { PartnerBanner, ResourceView, LoadingState } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { trainTracker } from '../services';
import { validateCredentials } from '../utils/validation';
import { theme } from '../theme';

const reads = [
  [true, 'Program Lari dengan lokasi luar ruangan'],
  [true, 'Jarak dan durasi sesi lari terakhir'],
  [false, 'Tidak dibaca: data tidur, profil tubuh, latihan lain'],
];

function LinkGraphic() {
  return <Card style={{ alignItems: 'center', gap: 12, paddingVertical: 18 }}>
    <View style={[layout.row, { gap: 14 }]}>
      <View style={{ alignItems: 'center', gap: 6 }}><View style={{ width: 58, height: 58, borderRadius: 16, backgroundColor: theme.colors.primary, alignItems: 'center', justifyContent: 'center' }}><Icon name="git-merge" size={26} color={theme.colors.surface} /></View><AppText variant="tinyStrong">RUAS</AppText></View>
      <View style={{ width: 34, height: 34, borderRadius: 17, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center', marginBottom: 20 }}><Icon name="link" size={16} /></View>
      <View style={{ alignItems: 'center', gap: 6 }}><View style={{ width: 58, height: 58, borderRadius: 16, backgroundColor: theme.colors.dark, alignItems: 'center', justifyContent: 'center' }}><Icon name="activity" size={26} color={theme.colors.surface} /></View><AppText variant="tinyStrong">TrainTracker</AppText></View>
    </View>
    <AppText variant="caption" color={theme.colors.muted} style={{ textAlign: 'center' }}>RUAS membaca jadwal lari dan riwayat jarak Anda untuk menilai risiko jalan di sekitar titik lari.</AppText>
  </Card>;
}

export default function TrainTrackerLinkScreen({ navigation }) {
  const { trainTrackerLinked, linkTrainTracker, unlinkTrainTracker } = useAppContext();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState({});
  const action = useAction();
  const account = useResource(() => trainTracker.account(), [trainTrackerLinked], { enabled: trainTrackerLinked });

  function submit() {
    const next = validateCredentials({ email, password });
    setErrors(next);
    if (Object.keys(next).length) return;
    action.run(() => linkTrainTracker({ email, password }), () => { setPassword(''); navigation.goBack(); });
  }

  if (trainTrackerLinked) {
    return <Screen footer={<><Feedback message={action.message} /><Button title="Putuskan tautan" variant="danger" busy={action.busy} onPress={() => action.run(unlinkTrainTracker)} /></>}>
      <Header navigation={navigation} title="Tautkan TrainTracker" subtitle="Nilai risiko jadwal lari Anda" />
      <LinkGraphic />
      <ResourceView resource={account} partner="TrainTracker" loading={<LoadingState message="Memeriksa akun TrainTracker…" height={70} />}>
        {value => <Notice tone="success" icon="check-circle" title="TrainTracker terhubung" detail={[value.name, value.email].filter(Boolean).join(' · ') || 'Akun aktif'} />}
      </ResourceView>
      <AppText variant="tiny" color={theme.colors.muted}>Memutuskan tautan menghapus token TrainTracker dan jadwal tersimpan dari perangkat ini.</AppText>
    </Screen>;
  }

  return <Screen footer={<><Feedback message={action.message} /><Button title="Tautkan akun" busy={action.busy} disabled={!trainTracker.configured} onPress={submit} /></>}>
    <Header navigation={navigation} title="Tautkan TrainTracker" subtitle="Nilai risiko jadwal lari Anda" />
    {!trainTracker.configured && <PartnerBanner title="TrainTracker belum dikonfigurasi" detail="Isi EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL di mobile/.env." />}
    <LinkGraphic />
    <Card style={{ gap: 10 }}>
      <AppText variant="tinyStrong" color={theme.colors.muted} style={{ letterSpacing: 0.5 }}>YANG DIBACA RUAS</AppText>
      {reads.map(([allowed, text]) => <View key={text} style={layout.row}>
        <View style={{ width: 22, height: 22, borderRadius: 11, backgroundColor: allowed ? theme.colors.successSoft : theme.colors.dangerSoft, alignItems: 'center', justifyContent: 'center' }}><Icon name={allowed ? 'check' : 'x'} size={13} color={allowed ? theme.colors.success : theme.colors.danger} /></View>
        <AppText variant="caption" style={layout.flex}>{text}</AppText>
      </View>)}
    </Card>
    <Field label="Email TrainTracker" placeholder="nama@email.com" value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false} keyboardType="email-address" error={errors.email} />
    <Field label="Password TrainTracker" placeholder="Masukkan password" value={password} onChangeText={setPassword} password autoCapitalize="none" error={errors.password} onSubmitEditing={submit} />
    <Notice icon="lock" detail="Password hanya dikirim ke TrainTracker. RUAS menyimpan token akses di perangkat ini saja dan tidak pernah mengirimnya ke server RUAS." />
  </Screen>;
}
