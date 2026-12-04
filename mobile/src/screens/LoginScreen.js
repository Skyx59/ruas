import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Button, Feedback, Field, Header, Icon, Notice, Screen, TextLink, layout } from '../components/ui';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { validateCredentials } from '../utils/validation';
import { theme } from '../theme';

export function BrandMark() {
  return <View style={{ width: 52, height: 52, borderRadius: 14, backgroundColor: theme.colors.primary, alignItems: 'center', justifyContent: 'center' }}><Icon name="git-merge" size={24} color={theme.colors.surface} /></View>;
}

export default function LoginScreen({ navigation, route }) {
  const { login, sessionNotice } = useAppContext();
  const [email, setEmail] = useState(route.params?.email || '');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState({});
  const action = useAction();

  function submit() {
    const values = { email: email.trim(), password };
    const next = validateCredentials(values);
    setErrors(next);
    if (Object.keys(next).length) return;
    action.run(() => login(values), () => {
      setPassword('');
      if (navigation.canGoBack()) navigation.goBack();
      else navigation.navigate('MainTabs', { screen: 'Profil' });
    });
  }

  return <Screen footer={<View style={[layout.row, { justifyContent: 'center', paddingVertical: 8 }]}><AppText variant="caption" color={theme.colors.muted}>Belum punya akun?</AppText><TextLink onPress={() => navigation.replace('Registrasi')}>Daftar</TextLink></View>}>
    <Header navigation={navigation} title="" />
    <BrandMark />
    <View style={{ gap: 6 }}>
      <AppText variant="title">Masuk ke RUAS</AppText>
      <AppText variant="body" color={theme.colors.muted}>Lapor kondisi jalan, simpan rute rutin, dan pantau jadwal lari Anda.</AppText>
    </View>
    {sessionNotice ? <Notice tone="warning" icon="clock" title={sessionNotice} /> : null}
    <Field label="Email" placeholder="nama@email.com" value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false} keyboardType="email-address" autoComplete="email" textContentType="emailAddress" error={errors.email} returnKeyType="next" />
    <Field label="Password" placeholder="Masukkan password" value={password} onChangeText={setPassword} password autoCapitalize="none" autoComplete="current-password" textContentType="password" error={errors.password} onSubmitEditing={submit} />
    <Feedback message={action.message} />
    <Button title="Masuk" onPress={submit} busy={action.busy} />
    <Notice icon="shield" title="Tetap masuk selama 30 hari" detail="Sesi diperpanjang otomatis dan tersimpan aman di perangkat ini." />
  </Screen>;
}
