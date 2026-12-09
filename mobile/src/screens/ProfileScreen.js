import { useState } from 'react';
import { Pressable, RefreshControl, View } from 'react-native';
import { AppText, Avatar, Badge, Button, Card, Feedback, Field, GradientCard, Header, Icon, MenuRow, Screen, SectionHeading, layout } from '../components/ui';
import { TrustProgress } from '../components/credibility';
import { ErrorState, LoadingState } from '../components/states';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { ruas } from '../services';
import { planLabels, tierLabels, tierTones } from '../services/ruasAdapter';
import { formatDate, formatNumber, initials, relativeTime } from '../utils/format';
import { validateDisplayName } from '../utils/validation';
import { theme } from '../theme';

function certificationText(profile) {
  const { certification, weight, tier } = profile;
  const parts = [`Bobot ${formatNumber(weight)}`];
  if (tier === 'terpercaya') parts.push('Terpercaya');
  else if (certification.status === 'certified') parts.push(`lulus ${formatDate(certification.completedAt, { weekday: false })}`);
  else if (certification.status === 'failed') parts.push('belum lulus');
  else parts.push('belum tersertifikasi');
  return parts.join(' · ');
}

function Stat({ value, label, color }) {
  return <View style={{ flex: 1, alignItems: 'center', gap: 2 }}><AppText variant="number" color={color}>{value ?? '—'}</AppText><AppText variant="tiny" color={theme.colors.muted}>{label}</AppText></View>;
}

function ReportHistory({ navigation }) {
  const reports = useResource(() => ruas.myReports(), []);
  if (reports.status === 'loading' && !reports.data) return <LoadingState message="Memuat riwayat laporan…" height={90} />;
  if (reports.status === 'error' && !reports.data) return <ErrorState compact error={reports.error} title="Riwayat belum bisa dimuat" onRetry={reports.reload} />;
  if (!reports.data?.length) return <AppText variant="caption" color={theme.colors.muted}>Belum ada laporan.</AppText>;
  return <View style={layout.group}>{reports.data.map(report => <Pressable key={report.id} accessibilityRole="button" disabled={!report.incidentId} onPress={() => navigation.navigate('DetailKejadian', { incidentId: report.incidentId })}>
    <Card style={{ gap: 6, padding: 12 }}>
      <View style={layout.between}><AppText variant="label">{report.typeLabel} · {report.severityLabel}</AppText>{report.incidentStatusLabel ? <Badge tone={report.incidentStatusTone}>{report.incidentStatusLabel}</Badge> : <Badge tone="muted">Tanpa kejadian</Badge>}</View>
      <AppText variant="tiny" color={theme.colors.muted} numberOfLines={2}>{report.locationLabel ? `${report.locationLabel} · ` : ''}{relativeTime(report.createdAt)}</AppText>
    </Card>
  </Pressable>)}</View>;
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
  const toggle = next => setPanel(previous => (previous === next ? null : next));

  const about = <Card style={{ gap: 6 }}>
    <AppText variant="label">RUAS 1.0.0</AppText>
    <AppText variant="caption" color={theme.colors.muted}>RUAS membandingkan rute berdasarkan laporan warga, cuaca, dan data banjir. Risiko adalah perkiraan, bukan jaminan keselamatan.</AppText>
    <AppText variant="tiny" color={theme.colors.muted}>Rute dan pencarian tempat: © openrouteservice, data © OpenStreetMap contributors. Cuaca: Open-Meteo. Laporan banjir: PetaBencana.id.</AppText>
  </Card>;

  if (!signedIn) {
    return <Screen>
      <Header title="Akun" subtitle="Profil dan kontribusi Anda" />
      <GradientCard style={{ gap: 12 }}>
        <View style={[layout.row, { gap: 14 }]}><Avatar label="?" size={56} /><View style={layout.flex}><AppText variant="heading" color={theme.colors.surface}>Belum masuk</AppText><AppText variant="caption" color="#DDE4FF">Masuk untuk melapor, mengonfirmasi kejadian, dan menyimpan rute.</AppText></View></View>
      </GradientCard>
      <View style={layout.row}><Button title="Masuk" style={layout.flex} onPress={() => navigation.navigate('Login')} /><Button title="Daftar" variant="outline" style={layout.flex} onPress={() => navigation.navigate('Registrasi')} /></View>
      <SectionHeading>Tentang RUAS</SectionHeading>
      {about}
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
          <View style={[layout.row, { gap: 6, flexWrap: 'wrap' }]}>
            {isAdmin && <Badge tone="light">Admin</Badge>}
            {profile && !isAdmin && <Badge tone={profile.tier === 'baru' ? 'light' : tierTones[profile.tier]}>{tierLabels[profile.tier]}</Badge>}
            {profile && !isAdmin && <Badge tone={profile.plan.code === 'plus' ? 'plus' : 'muted'}>{planLabels[profile.plan.code]}</Badge>}
          </View>
        </View>
      </View>
      {credibility.data?.progress && <View style={{ padding: 12, borderRadius: 13, backgroundColor: 'rgba(255,255,255,0.1)' }}>
        <TrustProgress progress={credibility.data.progress} light />
      </View>}
    </GradientCard>
    {!profile && !profileError && <LoadingState message="Memuat profil…" height={80} />}
    {profileError && !profile && <ErrorState compact error={profileError} title="Profil belum bisa dimuat" onRetry={() => refreshProfile().catch(() => {})} />}

    {!isAdmin && <Card style={{ flexDirection: 'row', paddingVertical: 16 }}>
      <Stat value={profile?.statistics.reports} label="Laporan" color={theme.colors.primary} />
      <View style={{ width: 1, backgroundColor: theme.colors.border }} />
      <Stat value={track?.supported} label="Terdukung" color={theme.colors.success} />
      <View style={{ width: 1, backgroundColor: theme.colors.border }} />
      <Stat value={profile?.statistics.confirmations} label="Konfirmasi" color="#DF8C1B" />
    </Card>}

    <SectionHeading>{isAdmin ? 'Moderasi' : 'Aktivitas'}</SectionHeading>
    <Card style={{ paddingVertical: 4, gap: 0 }}>
      {isAdmin && <MenuRow icon="users" tone="danger" title="Moderator" description="Antrean dan API key" onPress={() => navigation.navigate('AntreanModerasi')}
        trailing={queue.data && (queue.data.disputed.length + queue.data.riskyAccounts.filter(account => account.isActive).length) ? <Badge tone="danger">{queue.data.disputed.length + queue.data.riskyAccounts.filter(account => account.isActive).length} antrean</Badge> : null} />}
      {!isAdmin && <>
      <MenuRow icon="file-text" title="Riwayat laporan" description={profile ? `${profile.statistics.reports} laporan` : 'Laporan yang pernah Anda kirim'} onPress={() => toggle('history')} />
      <MenuRow icon="award" title="Kredibilitas dan sertifikasi" description={profile ? certificationText(profile) : 'Tingkat pelapor dan sertifikasi'} onPress={() => navigation.navigate('SertifikasiPelapor')} />
      <MenuRow icon="star" title="RUAS Plus" description="Rute tersimpan dan peringatan" onPress={() => navigation.navigate('PaketPlus')} trailing={<Badge tone="plus">PLUS</Badge>} />
      </>}
      <MenuRow icon="info" title="Tentang RUAS" description="Versi 1.0 · atribusi peta" onPress={() => toggle('about')} last />
    </Card>
    {panel === 'history' && <ReportHistory navigation={navigation} />}
    {panel === 'about' && about}

    <SectionHeading>Keamanan akun</SectionHeading>
    <Card style={{ paddingVertical: 4, gap: 0 }}>
      <MenuRow icon="user" title="Nama akun" description={account.displayName || 'Belum diisi'} onPress={() => toggle('name')} />
      <MenuRow icon="lock" title="Ganti password" description="Semua perangkat akan keluar dari akun" onPress={() => navigation.navigate('GantiPassword')} last />
    </Card>
    {panel === 'name' && <NameEditor account={account} onSave={updateDisplayName} onDone={() => setPanel(null)} />}

    <Feedback message={action.message} />
    <Pressable accessibilityRole="button" accessibilityLabel="Keluar dari akun" disabled={action.busy} onPress={() => action.run(logout)} style={[layout.row, { paddingVertical: 8 }]}>
      <Icon name="log-out" size={18} color={theme.colors.danger} /><AppText variant="label" color={theme.colors.danger}>{action.busy ? 'Mengakhiri sesi…' : 'Keluar dari akun'}</AppText>
    </Pressable>
  </Screen>;
}
