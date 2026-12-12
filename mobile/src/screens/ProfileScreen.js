import { useState } from 'react';
import { Pressable, RefreshControl, View } from 'react-native';
import { AppText, Avatar, Badge, Button, Card, Feedback, Field, GradientCard, Header, Icon, MenuRow, Screen, SectionHeading, layout } from '../components/ui';
import { TrustProgress } from '../components/credibility';
import { ErrorState, LoadingState } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { useReloadOnFocus } from '../hooks/useReloadOnFocus';
import { ruas } from '../services';
import { tierLabels } from '../services/ruasAdapter';
import { formatDate, formatFullDate, initials } from '../utils/format';
import { validateDisplayName } from '../utils/validation';
import { theme } from '../theme';

function certificationText(profile) {
  const { certification, tier } = profile;
  if (tier === 'terpercaya') return 'Pelapor terpercaya';
  if (certification.status === 'certified') return `Lulus ${formatDate(certification.completedAt, { weekday: false })}`;
  if (certification.status === 'failed') return 'Belum lulus';
  return 'Belum ikut sertifikasi';
}

function Stat({ value, label, color }) {
  return <View style={{ flex: 1, alignItems: 'center', gap: 2 }}><AppText variant="number" color={color}>{value ?? '—'}</AppText><AppText variant="tiny" color={theme.colors.muted}>{label}</AppText></View>;
}

function NameEditor({ account, onSave, onDone }) {
  const [name, setName] = useState(account.displayName || '');
  const [error, setError] = useState(null);
  const action = useAction();
  function save() {
    const problem = validateDisplayName(name);
    setError(problem);
    if (!problem) action.run(() => onSave(name), onDone);
  }
  return <Card style={{ gap: 10 }}>
    <Field label="Nama akun" value={name} onChangeText={setName} maxLength={50} autoComplete="name" error={error} onSubmitEditing={save} />
    <AppText variant="tiny" color={theme.colors.muted}>Hanya terlihat oleh Anda dan admin RUAS.</AppText>
    <Feedback message={action.message} />
    <View style={layout.row}><Button title="Batal" variant="outline" style={layout.flex} onPress={onDone} /><Button title="Simpan" style={layout.flex} busy={action.busy} onPress={save} /></View>
  </Card>;
}

export default function ProfileScreen({ navigation }) {
  const { signedIn, account, profile, profileError, refreshProfile, isAdmin, logout, updateDisplayName } = useAppContext();
  const [panel, setPanel] = useState(null);
  const action = useAction();
  // ADMIN hanya memoderasi: tanpa kredibilitas pelapor, statistik laporan, riwayat, dan Plus.
  const credibility = useResource(() => ruas.credibility(), [signedIn, isAdmin, profile?.tier], { enabled: signedIn && !isAdmin });
  const queue = useResource(() => ruas.moderationQueue(), [signedIn, isAdmin], { enabled: signedIn && isAdmin });
  // Statistik laporan, tingkat, dan antrean diperbarui setiap tab Akun dibuka.
  useReloadOnFocus(() => {
    if (!signedIn) return;
    refreshProfile().catch(() => {});
    credibility.reload();
    queue.reload();
  });
  const toggle = next => setPanel(previous => (previous === next ? null : next));

  if (!signedIn) {
    return <Screen>
      <Header title="Akun" subtitle="Profil dan kontribusi Anda" />
      <GradientCard style={{ gap: 12 }}>
        <View style={[layout.row, { gap: 14 }]}><Avatar label="?" size={56} /><View style={layout.flex}><AppText variant="heading" color={theme.colors.surface}>Belum masuk</AppText><AppText variant="caption" color="#DDE4FF">Masuk untuk melapor, mengonfirmasi kejadian, dan menyimpan rute.</AppText></View></View>
      </GradientCard>
      <View style={layout.row}><Button title="Masuk" style={layout.flex} onPress={() => navigation.navigate('Login')} /><Button title="Daftar" variant="outline" style={layout.flex} onPress={() => navigation.navigate('Registrasi')} /></View>
      <Card style={{ paddingVertical: 4, gap: 0 }}>
        <MenuRow icon="info" title="Tentang RUAS" description="Versi dan sumber data" onPress={() => navigation.navigate('TentangRuas')} last />
      </Card>
    </Screen>;
  }

  const track = credibility.data?.trackRecord;
  return <Screen refreshControl={<RefreshControl refreshing={false} onRefresh={() => { refreshProfile().catch(() => {}); credibility.reload(); }} />}>
    <Header title="Akun" subtitle={isAdmin ? 'Akun admin RUAS' : 'Profil dan kontribusi Anda'} />
    <GradientCard style={{ gap: 14 }}>
      <View style={[layout.row, { gap: 14 }]}>
        <Avatar label={initials(account.displayName || account.email)} size={56} />
        <View style={[layout.flex, { gap: 4 }]}>
          <AppText variant="heading" color={theme.colors.surface} numberOfLines={1}>{account.displayName || 'Nama belum diisi'}</AppText>
          <AppText variant="tiny" color="#DDE4FF" numberOfLines={1}>{account.email}</AppText>
          {(isAdmin || profile) && <View style={[layout.row, { gap: 8 }]}>
            <AppText variant="caption" color="#FFE49B">{isAdmin ? 'Admin RUAS' : `Pelapor ${tierLabels[profile.tier].toLowerCase()}`}</AppText>
            {profile?.plan.code === 'plus' && !isAdmin && <Badge tone="plus">Plus</Badge>}
          </View>}
        </View>
      </View>
      {credibility.data?.progress && <View style={{ padding: 12, borderRadius: 13, backgroundColor: 'rgba(255,255,255,0.1)' }}>
        <TrustProgress progress={credibility.data.progress} light />
      </View>}
    </GradientCard>
    {!profile && !profileError && <LoadingState message="Memuat profil…" height={80} />}
    {profileError && !profile && <ErrorState compact error={profileError} title="Profil belum bisa dimuat" onRetry={() => refreshProfile().catch(() => {})} />}

    {!isAdmin && <Card style={{ flexDirection: 'row', paddingVertical: 16 }}>
      <Stat value={profile?.statistics.reports} label="Laporan" color={theme.colors.dark} />
      <View style={{ width: 1, backgroundColor: theme.colors.border }} />
      <Stat value={track?.supported} label="Terdukung" color={theme.colors.success} />
      <View style={{ width: 1, backgroundColor: theme.colors.border }} />
      <Stat value={profile?.statistics.confirmations} label="Konfirmasi" color={theme.colors.dark} />
    </Card>}

    <SectionHeading>{isAdmin ? 'Moderasi' : 'Aktivitas'}</SectionHeading>
    <Card style={{ paddingVertical: 4, gap: 0 }}>
      {isAdmin && <MenuRow icon="users" tone="danger" title="Moderasi" description="Antrean dan API key" onPress={() => navigation.navigate('AntreanModerasi')}
        trailing={queue.data && (queue.data.disputed.length + queue.data.riskyAccounts.filter(account => account.isActive).length) ? <Badge tone="danger">{queue.data.disputed.length + queue.data.riskyAccounts.filter(account => account.isActive).length} antrean</Badge> : null} />}
      {!isAdmin && <>
      <MenuRow icon="file-text" title="Riwayat laporan" description="Laporan yang pernah Anda kirim" onPress={() => navigation.navigate('RiwayatLaporan')} />
      <MenuRow icon="award" title="Sertifikasi pelapor" description={profile ? certificationText(profile) : 'Tingkat dan sertifikasi pelapor'} onPress={() => navigation.navigate('SertifikasiPelapor')} />
      <MenuRow icon="star" title="RUAS Plus" description={profile?.plan.code === 'plus' ? (profile.plan.activeUntil ? `Aktif sampai ${formatFullDate(profile.plan.activeUntil)}` : 'Aktif') : 'Simpan lebih banyak rute dan dapat peringatan'} onPress={() => navigation.navigate('PaketPlus')} />
      </>}
      <MenuRow icon="info" title="Tentang RUAS" description="Versi dan sumber data" onPress={() => navigation.navigate('TentangRuas')} last />
    </Card>

    <SectionHeading>Keamanan akun</SectionHeading>
    <Card style={{ paddingVertical: 4, gap: 0 }}>
      <MenuRow icon="user" title="Nama akun" description={account.displayName || 'Belum diisi'} onPress={() => toggle('name')} />
      <MenuRow icon="lock" title="Ganti password" description="Perangkat lain akan keluar dari akun" onPress={() => navigation.navigate('GantiPassword')} last />
    </Card>
    {panel === 'name' && <NameEditor account={account} onSave={updateDisplayName} onDone={() => setPanel(null)} />}

    <Feedback message={action.message} />
    <Pressable accessibilityRole="button" accessibilityLabel="Keluar dari akun" disabled={action.busy} onPress={() => action.run(logout)} style={[layout.row, { paddingVertical: 8 }]}>
      <Icon name="log-out" size={18} color={theme.colors.danger} /><AppText variant="label" color={theme.colors.danger}>{action.busy ? 'Mengakhiri sesi…' : 'Keluar dari akun'}</AppText>
    </Pressable>
  </Screen>;
}
