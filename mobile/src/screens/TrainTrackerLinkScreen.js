import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Button, Card, Feedback, Field, Header, Icon, Screen, layout } from '../components/ui';
import { PartnerBanner, ResourceView, LoadingState } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { trainTracker } from '../services';
import { validateCredentials } from '../utils/validation';
import { theme } from '../theme';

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
    return <Screen footer={<><Feedback message={action.message} /><Button title="Putuskan" variant="danger" busy={action.busy} onPress={() => action.run(unlinkTrainTracker)} /></>}>
      <Header navigation={navigation} title="TrainTracker" />
      <ResourceView resource={account} partner="TrainTracker" loading={<LoadingState message="Memeriksa akun TrainTracker…" height={70} />}>
        {value => <Card style={{ gap: 2 }}>
          <AppText variant="tiny" color={theme.colors.muted}>Terhubung sebagai</AppText>
          <AppText variant="label">{value.name || value.email || 'Akun TrainTracker'}</AppText>
          {value.name && value.email ? <AppText variant="caption" color={theme.colors.muted}>{value.email}</AppText> : null}
        </Card>}
      </ResourceView>
      <AppText variant="caption" color={theme.colors.muted}>Tautan berlaku selama Anda masuk di RUAS. Saat keluar atau menutup aplikasi, tautan diputus otomatis.</AppText>
    </Screen>;
  }

  return <Screen footer={<><Feedback message={action.message} /><Button title="Masuk" busy={action.busy} disabled={!trainTracker.configured} onPress={submit} /></>}>
    <Header navigation={navigation} title="Masuk ke TrainTracker" subtitle="Untuk fitur Lari Aman di RUAS" />
    {!trainTracker.configured && <PartnerBanner title="TrainTracker belum dikonfigurasi" detail="Isi EXPO_PUBLIC_TRAINTRACKER_API_BASE_URL di mobile/.env." />}
    <Card style={{ gap: 10 }}>
      <AppText variant="label">Yang dibaca RUAS</AppText>
      {['Jadwal lari di luar ruangan dari program aktif', 'Jarak dan pace rata-rata lari Anda'].map(text => <View key={text} style={[layout.row, { alignItems: 'flex-start' }]}>
        <Icon name="check" size={16} color={theme.colors.primary} style={{ marginTop: 1 }} /><AppText variant="caption" style={layout.flex}>{text}</AppText>
      </View>)}
      <AppText variant="tiny" color={theme.colors.muted}>Data lain di TrainTracker, seperti tidur dan profil tubuh, tidak dibaca.</AppText>
    </Card>
    <Field label="Email" placeholder="nama@email.com" value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false} keyboardType="email-address" autoComplete="email" error={errors.email} />
    <Field label="Password" value={password} onChangeText={setPassword} password autoCapitalize="none" autoComplete="password" error={errors.password} onSubmitEditing={submit} />
    <AppText variant="tiny" color={theme.colors.muted}>Password langsung dikirim ke TrainTracker dan tidak disimpan RUAS.</AppText>
  </Screen>;
}
