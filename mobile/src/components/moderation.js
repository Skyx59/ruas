import { useEffect, useState } from 'react';
import { Modal, Pressable, View } from 'react-native';
import { KeyboardAvoidingView } from 'react-native-keyboard-controller';
import { theme } from '../theme';
import { validateNote } from '../utils/validation';
import { AppText, Button, Feedback, Field, Icon, layout } from './ui';

/**
 * Isi popup per aksi. Hapus spam hanya mengenai satu laporan (abu); blokir mengenai seluruh akun (merah).
 * Keduanya dicatat server di moderation_logs; catatan admin opsional.
 */
const kinds = {
  spam: {
    icon: 'trash-2', circle: '#EEF1F6', color: theme.colors.text, action: 'Hapus laporan', variant: 'dark',
    title: name => `Hapus laporan ${name} sebagai spam?`,
    lines: name => [
      ['eye-off', theme.colors.muted, 'Hanya laporan ini yang disembunyikan dan tidak lagi dihitung di status kejadian.'],
      ['user-check', theme.colors.success, `Akun ${name} tetap aktif dan bisa melapor.`],
      ['trending-down', theme.colors.warningText, `Dihitung sebagai laporan terbantah bagi ${name}.`],
    ],
  },
  block: {
    icon: 'user-x', circle: theme.colors.dangerSoft, color: theme.colors.dangerText, action: 'Blokir akun', variant: 'dangerFilled',
    title: name => `Blokir akun ${name}?`,
    lines: () => [
      ['log-out', theme.colors.dangerText, 'Akun langsung keluar dari semua perangkat dan tidak bisa masuk.'],
      ['file-text', theme.colors.muted, 'Laporan yang sudah ada tetap tersimpan; hapus spam terpisah bila perlu.'],
      ['rotate-ccw', theme.colors.muted, 'Admin bisa mengaktifkan akun ini lagi.'],
    ],
  },
};

/** Popup konfirmasi hapus spam atau blokir akun, dengan catatan opsional. `onConfirm(note)` mengembalikan Promise. */
export function ModerationDialog({ kind, name, onClose, onConfirm }) {
  const [note, setNote] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  useEffect(() => { setNote(''); setError(null); setMessage(''); }, [kind, name]);
  const config = kind ? kinds[kind] : null;

  async function confirm() {
    const problem = validateNote(note);
    setError(problem);
    if (problem) return;
    setBusy(true);
    setMessage('');
    try {
      await onConfirm(note.trim());
      onClose();
    } catch (failure) {
      setMessage(failure?.message || 'Aksi belum berhasil. Coba lagi.');
    } finally {
      setBusy(false);
    }
  }

  return <Modal visible={Boolean(config)} transparent animationType="fade" statusBarTranslucent onRequestClose={busy ? undefined : onClose}>
    <KeyboardAvoidingView behavior="padding" style={{ flex: 1 }}>
      <Pressable accessibilityLabel="Tutup" onPress={busy ? undefined : onClose} style={{ flex: 1, backgroundColor: 'rgba(10,18,40,0.45)', justifyContent: 'center', padding: 20 }}>
        {config && <Pressable accessible={false} onPress={() => {}} style={{ backgroundColor: theme.colors.surface, borderRadius: 18, padding: 18, gap: 12 }}>
          <View style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: config.circle, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name={config.icon} size={20} color={config.color} />
          </View>
          <AppText variant="heading" color={theme.colors.dark}>{config.title(name)}</AppText>
          <View style={{ gap: 8 }}>{config.lines(name).map(([icon, color, text]) => <View key={text} style={[layout.row, { alignItems: 'flex-start', gap: 8 }]}>
            <View style={{ height: 18, justifyContent: 'center' }}><Icon name={icon} size={14} color={color} /></View>
            <AppText variant="caption" style={layout.flex}>{text}</AppText>
          </View>)}</View>
          <Field placeholder="Catatan (opsional)" value={note} onChangeText={setNote} maxLength={500} error={error} />
          <Feedback message={message} />
          <View style={layout.row}>
            <Button title="Batal" variant="outline" style={layout.flex} disabled={busy} onPress={onClose} />
            <Button title={config.action} variant={config.variant} style={layout.flex} busy={busy} onPress={confirm} />
          </View>
        </Pressable>}
      </Pressable>
    </KeyboardAvoidingView>
  </Modal>;
}
