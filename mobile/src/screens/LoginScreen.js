import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Button, Feedback, Field, Header, Notice, Screen, TextLink, layout } from '../components/ui';
import Logo from '../components/Logo';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { validateCredentials } from '../utils/validation';
import { theme } from '../theme';

export function BrandMark() {
  return <Logo size={52} />;
}

export default function LoginScreen({ navigation, route }) {
  const { login, sessionNotice, guest, continueAsGuest } = useAppContext();
  // Sebagai layar awal (tanpa sesi) Login tidak punya tombol kembali; dari mode tamu ia dibuka di atas tab.
  const fromGuest = guest && navigation.canGoBack();
  const [email, setEmail] = useState(route.params?.email || '');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState({});
  const action = useAction();

  function submit() {
    const values = { email: email.trim(), password };
    const next = validateCredentials(values);
    setErrors(next);
    if (Object.keys(next).length) return;
    // Tanpa sesi, gerbang di RootNavigator otomatis berganti ke tab utama setelah login berhasil.
    action.run(() => login(values), () => {
      setPassword('');
      if (fromGuest) navigation.popTo('MainTabs', { screen: 'Profil' });
    });
  }

  return <Screen footer={<View style={{ gap: 10, paddingVertical: 4 }}>
    <View style={[layout.row, { justifyContent: 'center' }]}><AppText variant="caption" color={theme.colors.muted}>Belum punya akun?</AppText><TextLink onPress={() => navigation.navigate('Registrasi')}>Daftar</TextLink></View>
    {!guest && <TextLink color={theme.colors.muted} style={{ alignSelf: 'center' }} onPress={continueAsGuest}>Lanjut tanpa akun</TextLink>}
  </View>}>
    {fromGuest ? <Header navigation={navigation} title="" /> : <View style={{ height: 12 }} />}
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
