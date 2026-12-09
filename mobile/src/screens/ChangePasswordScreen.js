import { useState } from 'react';
import { Button, Feedback, Field, Header, Notice, Screen } from '../components/ui';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { validatePasswordChange } from '../utils/validation';

export default function ChangePasswordScreen({ navigation }) {
  const { changePassword } = useAppContext();
  const [values, setValues] = useState({ currentPassword: '', newPassword: '', confirmPassword: '' });
  const [errors, setErrors] = useState({});
  const action = useAction();
  const update = (key, value) => setValues(previous => ({ ...previous, [key]: value }));

  function submit() {
    const next = validatePasswordChange(values);
    setErrors(next);
    if (Object.keys(next).length) return;
    // Setelah berhasil sesi dihapus, dan gerbang di RootNavigator membuka layar Login beserta pesannya.
    action.run(() => changePassword(values));
  }

  return <Screen footer={<><Feedback message={action.message} /><Button title="Ganti password" busy={action.busy} onPress={submit} /></>}>
    <Header navigation={navigation} title="Ganti Password" subtitle="Semua perangkat akan keluar dari akun" />
    <Field label="Password saat ini" value={values.currentPassword} onChangeText={value => update('currentPassword', value)} password autoCapitalize="none" autoComplete="current-password" textContentType="password" error={errors.currentPassword} />
    <Field label="Password baru" placeholder="Minimal 12 karakter" value={values.newPassword} onChangeText={value => update('newPassword', value)} password autoCapitalize="none" autoComplete="new-password" textContentType="newPassword" error={errors.newPassword} />
    <Field label="Konfirmasi password baru" value={values.confirmPassword} onChangeText={value => update('confirmPassword', value)} password autoCapitalize="none" autoComplete="new-password" error={errors.confirmPassword} onSubmitEditing={submit} />
    <Notice icon="log-out" title="Anda perlu masuk lagi" detail="Setelah password diganti, semua sesi akun ini diakhiri, termasuk di perangkat ini. Masuk lagi dengan password baru." />
    <Notice icon="help-circle" detail="Lupa password saat ini? Hubungi admin RUAS. Admin mereset password setelah memverifikasi identitas Anda; reset lewat email belum tersedia." />
  </Screen>;
}
