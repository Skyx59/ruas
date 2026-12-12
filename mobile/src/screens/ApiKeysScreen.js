import { useState } from 'react';
import { Pressable, View } from 'react-native';
import * as Clipboard from 'expo-clipboard';
import { AppText, Badge, Button, Card, Chips, Feedback, Field, Header, Icon, Notice, ProgressBar, Screen, layout } from '../components/ui';
import { EmptyState, LoadingState, ResourceView } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { apiKeyKinds } from '../services/ruasAdapter';
import { formatDate, relativeTime } from '../utils/format';
import { validateReason } from '../utils/validation';
import { theme } from '../theme';

const kinds = Object.entries(apiKeyKinds).map(([value, label]) => ({ value, label }));

function KeyCard({ item, onRevoked }) {
  const [revoking, setRevoking] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState(null);
  const action = useAction();
  const revoked = Boolean(item.revokedAt);
  function revoke() {
    const problem = validateReason(reason);
    setError(problem);
    if (!problem) action.run(() => ruas.revokeApiKey(item.id, reason), onRevoked);
  }
  return <Card style={[{ gap: 10 }, revoked && { opacity: 0.6 }]}>
    <View style={layout.between}>
      <View style={layout.flex}><AppText variant="heading">{item.name}</AppText><AppText variant="tiny" color={theme.colors.muted}>Paket {apiKeyKinds[item.kind]}, akses {item.scopes.join(', ')}</AppText></View>
      <Badge tone={revoked ? 'muted' : 'success'}>{revoked ? 'Dicabut' : 'Aktif'}</Badge>
    </View>
    <View style={{ padding: 10, borderRadius: 10, backgroundColor: theme.colors.background }}><AppText variant="caption">{item.keyPrefix}••••••••</AppText></View>
    <View style={layout.between}><AppText variant="tiny" color={theme.colors.muted}>Pemakaian hari ini</AppText><AppText variant="tinyStrong">{item.requestsToday} / {item.dailyQuota}</AppText></View>
    <ProgressBar value={item.requestsToday} max={item.dailyQuota} />
    <View style={layout.between}>
      <AppText variant="tiny" color={theme.colors.muted}>Dibuat {formatDate(item.createdAt, { weekday: false })}{item.lastUsedAt ? `, terakhir dipakai ${relativeTime(item.lastUsedAt)}` : ''}</AppText>
      {!revoked && !revoking && <Button title="Cabut" small variant="danger" onPress={() => setRevoking(true)} />}
    </View>
    {revoking && <>
      <Field label="Alasan pencabutan" placeholder="Contoh: key bocor di repositori publik" value={reason} onChangeText={setReason} error={error} />
      <Feedback message={action.message} />
      <View style={layout.row}><Button title="Batal" variant="outline" small onPress={() => setRevoking(false)} /><Button title="Cabut key" variant="danger" small busy={action.busy} onPress={revoke} /></View>
    </>}
  </Card>;
}

/** Key disensor di layar; tombol salin di kanan menyalin key lengkap ke clipboard. */
const maskKey = key => (key.length > 16 ? `${key.slice(0, 12)}••••••••${key.slice(-4)}` : '••••••••');

function CreatedKey({ created, onDone }) {
  const [copied, setCopied] = useState(false);
  return <Card style={{ gap: 10, borderColor: theme.colors.success }}>
    <AppText variant="heading">Key untuk {created.name}</AppText>
    <Notice tone="warning" icon={null} title="Simpan sekarang" detail="Key hanya ditampilkan sekali. Salin, lalu kirim lewat kanal aman ke kelompok terkait." />
    <View style={[layout.row, { paddingLeft: 12, paddingVertical: 4, paddingRight: 4, borderRadius: 10, backgroundColor: theme.colors.background }]}>
      <AppText variant="caption" numberOfLines={1} style={layout.flex}>{maskKey(created.apiKey)}</AppText>
      <Pressable accessibilityRole="button" accessibilityLabel="Salin API key" hitSlop={6} onPress={() => Clipboard.setStringAsync(created.apiKey).then(() => setCopied(true))}
        style={{ width: 40, height: 40, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name={copied ? 'check' : 'copy'} size={18} color={copied ? theme.colors.success : theme.colors.primary} />
      </Pressable>
    </View>
    {copied && <AppText variant="tiny" color={theme.colors.success}>Key lengkap sudah disalin.</AppText>}
    <Button title="Sudah disimpan" onPress={onDone} />
  </Card>;
}

export default function ApiKeysScreen({ navigation }) {
  const { isAdmin } = useAppContext();
  const keys = useResource(() => ruas.apiKeys(), [isAdmin], { enabled: isAdmin });
  const [form, setForm] = useState(null);
  const [created, setCreated] = useState(null);
  const [errors, setErrors] = useState({});
  const action = useAction();

  function submit() {
    const next = {};
    if (!form.name.trim()) next.name = 'Nama kelompok wajib diisi.';
    const reasonError = validateReason(form.reason);
    if (reasonError) next.reason = reasonError;
    setErrors(next);
    if (Object.keys(next).length) return;
    action.run(() => ruas.createApiKey(form), value => { setCreated(value); setForm(null); keys.reload(); });
  }

  if (!isAdmin) return <Screen><Header navigation={navigation} title="API Key Mitra" /><Notice tone="danger" icon="lock" title="Khusus admin" /></Screen>;
  return <Screen footer={!form && !created ? <Button title="Buat API key" onPress={() => setForm({ name: '', kind: 'mitra', reason: '' })} /> : null}>
    <Header navigation={navigation} title="API Key Mitra" subtitle="Akses Risk API untuk kelompok lain" />
    <Notice icon="key" detail="Satu key per kelompok. Key hanya ditampilkan penuh sekali saat dibuat." />
    {created && <CreatedKey created={created} onDone={() => setCreated(null)} />}
    {form && <Card style={{ gap: 10 }}>
      <AppText variant="heading">API key baru</AppText>
      <Field label="Nama kelompok" placeholder="Contoh: TrainTracker" value={form.name} onChangeText={name => setForm({ ...form, name })} error={errors.name} maxLength={100} />
      <AppText variant="label">Jenis</AppText>
      <Chips options={kinds} value={form.kind} onChange={kind => setForm({ ...form, kind })} />
      <Field label="Alasan" placeholder="Contoh: integrasi Risk API untuk Lari Aman" value={form.reason} onChangeText={reason => setForm({ ...form, reason })} error={errors.reason} maxLength={500} />
      <Feedback message={action.message} />
      <View style={layout.row}><Button title="Batal" variant="outline" style={layout.flex} onPress={() => setForm(null)} /><Button title="Buat" style={layout.flex} busy={action.busy} onPress={submit} /></View>
    </Card>}
    <ResourceView resource={keys} loading={<LoadingState message="Memuat API key…" />} errorTitle="API key belum bisa dimuat"
      empty={<EmptyState icon="key" title="Belum ada API key" detail="Buat key untuk kelompok yang memakai Risk API RUAS." />}>
      {items => items.map(item => <KeyCard key={item.id} item={item} onRevoked={keys.reload} />)}
    </ResourceView>
  </Screen>;
}
