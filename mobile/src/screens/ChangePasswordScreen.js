import { useState } from 'react';
import { AppText, Button, Feedback, Field, Header, Notice, Screen } from '../components/ui';
import { theme } from '../theme';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { validatePasswordChange } from '../utils/validation';

export default function ChangePasswordScreen({ navigation }) {
  const { changePassword } = useAppContext();
  const [values, setValues] = useState({ currentPassword: '', newPassword: '', confirmPassword: '' });
  const [errors, setErrors] = useState({});
  const action = useAction();
  const [done, setDone] = useState(false);
  const update = (key, value) => setValues(previous => ({ ...previous, [key]: value }));

  function submit() {
    const next = validatePasswordChange(values);
    setErrors(next);
    if (Object.keys(next).length) return;
    // Setelah berhasil, aplikasi masuk lagi dengan password baru; perangkat lain keluar.
    action.run(() => changePassword(values), () => setDone(true));
  }

  if (done) {
    return <Screen footer={<Button title="Kembali" onPress={() => navigation.goBack()} />}>
      <Header navigation={navigation} title="Ganti Password" />
      <Notice tone="success" icon="check-circle" title="Password sudah diganti" detail="Perangkat lain yang memakai akun ini sudah keluar." />
    </Screen>;
  }

  return <Screen footer={<><Feedback message={action.message} /><Button title="Ganti password" busy={action.busy} onPress={submit} /></>}>
    <Header navigation={navigation} title="Ganti Password" />
    <Field label="Password saat ini" value={values.currentPassword} onChangeText={value => update('currentPassword', value)} password autoCapitalize="none" autoComplete="current-password" textContentType="password" error={errors.currentPassword} />
    <Field label="Password baru" placeholder="Minimal 12 karakter" value={values.newPassword} onChangeText={value => update('newPassword', value)} password autoCapitalize="none" autoComplete="new-password" textContentType="newPassword" error={errors.newPassword} />
    <Field label="Konfirmasi password baru" value={values.confirmPassword} onChangeText={value => update('confirmPassword', value)} password autoCapitalize="none" autoComplete="new-password" error={errors.confirmPassword} onSubmitEditing={submit} />
    <AppText variant="tiny" color={theme.colors.muted}>Perangkat lain yang memakai akun ini akan keluar. Lupa password saat ini? Hubungi admin RUAS untuk reset.</AppText>
  </Screen>;
}
