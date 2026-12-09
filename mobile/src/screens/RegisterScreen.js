import { useState } from 'react';
import { Linking, Pressable, View } from 'react-native';
import { AppText, Button, Feedback, Field, Header, Icon, Screen, TextLink, layout } from '../components/ui';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { passwordStrength, validateCredentials } from '../utils/validation';
import { theme } from '../theme';
import { BrandMark } from './LoginScreen';

const strengthColors = [theme.colors.danger, theme.colors.warning, theme.colors.success, theme.colors.success];

export default function RegisterScreen({ navigation }) {
  const { register, guest } = useAppContext();
  const [values, setValues] = useState({ displayName: '', email: '', password: '', confirmPassword: '', acceptedGuide: false });
  const [errors, setErrors] = useState({});
  const action = useAction();
  const guide = useResource(() => ruas.guide(), []);
  const strength = passwordStrength(values.password);
  function update(key, value) { setValues(previous => ({ ...previous, [key]: value })); }

  function submit() {
    const next = validateCredentials(values, true);
    setErrors(next);
    if (Object.keys(next).length) return;
    // Tanpa sesi, gerbang di RootNavigator otomatis berganti ke tab utama setelah akun dibuat.
    action.run(() => register({ displayName: values.displayName.trim(), email: values.email.trim(), password: values.password }), () => {
      if (guest) navigation.popTo('MainTabs', { screen: 'Profil' });
    });
  }

  return <Screen footer={<View style={[layout.row, { justifyContent: 'center', paddingVertical: 8 }]}><AppText variant="caption" color={theme.colors.muted}>Sudah punya akun?</AppText><TextLink onPress={() => (navigation.canGoBack() ? navigation.goBack() : navigation.navigate('Login'))}>Masuk</TextLink></View>}>
    <Header navigation={navigation} title="" />
    <BrandMark />
    <View style={{ gap: 6 }}>
      <AppText variant="title">Buat akun</AppText>
      <AppText variant="body" color={theme.colors.muted}>Gratis. Laporan pertama Anda langsung tercatat.</AppText>
    </View>
    <Field label="Nama lengkap" placeholder="Nama Anda" value={values.displayName} onChangeText={value => update('displayName', value)} autoComplete="name" textContentType="name" maxLength={50} error={errors.displayName} />
    <AppText variant="tiny" color={theme.colors.muted} style={{ marginTop: -6 }}>Hanya terlihat oleh Anda dan admin RUAS, tidak ditampilkan ke publik.</AppText>
    <Field label="Email" placeholder="nama@email.com" value={values.email} onChangeText={value => update('email', value)} autoCapitalize="none" autoCorrect={false} keyboardType="email-address" autoComplete="email" error={errors.email} />
    <Field label="Password" placeholder="Minimal 12 karakter" value={values.password} onChangeText={value => update('password', value)} password autoCapitalize="none" autoComplete="new-password" textContentType="newPassword" error={errors.password}
      hint={values.password ? <View style={{ gap: 5 }}>
        <View style={[layout.row, { gap: 4 }]}>{[1, 2, 3].map(level => <View key={level} style={{ flex: 1, height: 4, borderRadius: 2, backgroundColor: strength.level >= level ? strengthColors[strength.level] : theme.colors.border }} />)}</View>
        <AppText variant="tiny" color={strengthColors[strength.level]}>{strength.label}</AppText>
      </View> : null} />
    <Field label="Konfirmasi password" placeholder="Ulangi password" value={values.confirmPassword} onChangeText={value => update('confirmPassword', value)} password autoCapitalize="none" autoComplete="new-password" error={errors.confirmPassword} />
    <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: values.acceptedGuide }} onPress={() => update('acceptedGuide', !values.acceptedGuide)} style={[layout.row, { alignItems: 'flex-start' }]}>
      <View style={{ width: 20, height: 20, borderRadius: 5, borderWidth: 1.5, borderColor: theme.colors.primary, backgroundColor: values.acceptedGuide ? theme.colors.primary : theme.colors.surface, alignItems: 'center', justifyContent: 'center' }}>{values.acceptedGuide && <Icon name="check" size={14} color={theme.colors.surface} />}</View>
      <View style={layout.flex}>
        <AppText variant="caption">Saya sudah membaca Panduan Pelaporan RUAS</AppText>
        {guide.data ? <TextLink onPress={() => Linking.openURL(guide.data.pdfUrl)}>Buka panduan versi {guide.data.version}</TextLink>
          : <AppText variant="tiny" color={theme.colors.muted}>{guide.status === 'error' ? 'Panduan belum tersedia di server.' : 'Memuat panduan…'}</AppText>}
      </View>
    </Pressable>
    <Feedback message={errors.acceptedGuide} />
    <Feedback message={action.message} />
    <Button title="Buat akun" onPress={submit} busy={action.busy} />
  </Screen>;
}
