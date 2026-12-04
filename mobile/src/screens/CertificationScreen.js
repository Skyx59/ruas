import { useState } from 'react';
import { Linking, View } from 'react-native';
import { AppText, Badge, Button, Card, Feedback, GradientCard, Header, Icon, Notice, Screen, SectionHeading, TextLink, layout } from '../components/ui';
import { ErrorState, LoadingState, PartnerBanner } from '../components/states';
import { TrustProgress } from '../components/credibility';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { integration, ruas } from '../services';
import { isUnavailable } from '../services/createApiClient';
import { tierLabels } from '../services/ruasAdapter';
import { formatDate, formatMoment, formatNumber } from '../utils/format';
import { theme } from '../theme';

const steps = [
  ['Buka sesi di LumiSeal', 'Sesi sudah berisi Panduan Pelaporan RUAS.'],
  ['Jelaskan isi panduan', 'Siswa AI akan bertanya balik dan meminta contoh laporan.'],
  ['Skor dikirim ke RUAS', 'RUAS menentukan lulus atau tidak dari skor dan miskonsepsi pada jenis kejadian dan tingkat keparahan.'],
];

export default function CertificationScreen({ navigation }) {
  const { signedIn, refreshProfile } = useAppContext();
  const credibility = useResource(() => ruas.credibility(), [signedIn], { enabled: signedIn });
  const guide = useResource(() => ruas.guide(), []);
  const [session, setSession] = useState(null);
  const start = useAction();
  const check = useAction();
  const [partnerError, setPartnerError] = useState(null);

  if (!signedIn) return <Screen><Header navigation={navigation} title="Sertifikasi Pelapor" /><Notice icon="lock" title="Masuk untuk mengikuti sertifikasi" onPress={() => navigation.navigate('Login')} /></Screen>;

  const data = credibility.data;
  const certification = data?.certification;
  const currentVersion = guide.data?.version;
  const certifiedForCurrent = certification?.status === 'certified' && certification.guideVersion === currentVersion;
  const waiting = certification?.status === 'failed' && certification.retryAvailableAt && Date.parse(certification.retryAvailableAt) > Date.now();

  function begin() {
    setPartnerError(null);
    start.run(async () => {
      try {
        const created = await integration.startCertification();
        setSession(created);
        await Linking.openURL(created.sessionUrl);
      } catch (error) {
        if (isUnavailable(error)) { setPartnerError(error); return; }
        throw error;
      }
    });
  }

  function checkResult() {
    check.run(async () => {
      const status = await integration.certificationStatus(session.sessionId);
      setSession(status);
      if (status.certification) { credibility.reload(); refreshProfile().catch(() => {}); }
      else if (status.status === 'pending') check.setMessage('Sesi belum selesai. Selesaikan sesi di LumiSeal lalu cek lagi.');
      else if (status.status === 'cancelled') check.setMessage('Sesi dibatalkan. Mulai sesi baru bila ingin mencoba lagi.');
    });
  }

  return <Screen footer={<>
    {partnerError && <PartnerBanner title="LumiSeal belum tersedia" detail={`${partnerError.message} Sertifikasi bisa diikuti setelah layanan mitra tersedia.`} onRetry={begin} />}
    <Feedback message={start.message || check.message} neutral={Boolean(check.message && !start.message)} />
    {session && !session.certification ? <View style={layout.row}>
      <Button title="Buka lagi" variant="outline" style={layout.flex} onPress={() => Linking.openURL(session.sessionUrl)} />
      <Button title="Cek hasil" style={layout.flex} busy={check.busy} onPress={checkResult} />
    </View> : <Button title="Mulai di LumiSeal" busy={start.busy} disabled={!data || certifiedForCurrent || waiting} onPress={begin} />}
    <AppText variant="tiny" color={theme.colors.muted} style={{ textAlign: 'center' }}>Sesi dibuka di aplikasi LumiSeal. Hasilnya dikirim otomatis ke RUAS.</AppText>
  </>}>
    <Header navigation={navigation} title="Sertifikasi Pelapor" subtitle="Tunjukkan Anda paham cara melapor yang baik" />
    {credibility.status === 'loading' && !data ? <LoadingState message="Memuat tingkat pelapor…" height={130} />
      : credibility.status === 'error' && !data ? <ErrorState error={credibility.error} title="Tingkat pelapor belum bisa dimuat" onRetry={credibility.reload} />
        : data && <GradientCard style={{ gap: 14 }}>
          <View style={[layout.row, { gap: 14 }]}>
            <View style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: theme.colors.yellow, alignItems: 'center', justifyContent: 'center' }}><Icon name="award" size={22} color={theme.colors.dark} /></View>
            <View style={layout.flex}><AppText variant="tiny" color="#FFE49B">Tingkat Anda saat ini</AppText><AppText variant="heading" color={theme.colors.surface}>{tierLabels[data.tier]} · bobot laporan {formatNumber(data.weight)}</AppText></View>
          </View>
          <View style={[layout.row, { gap: 6 }]}>{['baru', 'tersertifikasi', 'terpercaya'].map((tier, index) => <View key={tier} style={[layout.row, { gap: 6 }]}>
            {index > 0 && <Icon name="chevron-right" size={14} color="#DDE4FF" />}
            <View style={{ paddingHorizontal: 10, paddingVertical: 4, borderRadius: 10, backgroundColor: tier === data.tier ? theme.colors.surface : 'rgba(255,255,255,0.14)' }}><AppText variant="tinyStrong" color={tier === data.tier ? theme.colors.dark : '#DDE4FF'}>{tierLabels[tier]}</AppText></View>
          </View>)}</View>
        </GradientCard>}
    {data?.progress && <Card><TrustProgress progress={data.progress} /></Card>}

    <Card style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
      <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name="file-text" size={20} /></View>
      <View style={layout.flex}><AppText variant="label">Panduan Pelaporan RUAS</AppText>
        <AppText variant="tiny" color={theme.colors.muted}>{guide.data ? `Versi ${guide.data.version} · PDF` : guide.status === 'error' ? 'Panduan belum dikonfigurasi di server.' : 'Memuat panduan…'}</AppText></View>
      {guide.data && <TextLink onPress={() => Linking.openURL(guide.data.pdfUrl)}>Lihat</TextLink>}
    </Card>

    <SectionHeading>Cara kerjanya</SectionHeading>
    <Card style={{ gap: 0, paddingVertical: 4 }}>{steps.map(([title, detail], index) => <View key={title} style={[layout.row, { alignItems: 'flex-start', paddingVertical: 12 }, index < steps.length - 1 && { borderBottomWidth: 1, borderBottomColor: theme.colors.border }]}>
      <View style={{ width: 26, height: 26, borderRadius: 13, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><AppText variant="tinyStrong" color={theme.colors.primary}>{index + 1}</AppText></View>
      <View style={layout.flex}><AppText variant="label">{title}</AppText><AppText variant="tiny" color={theme.colors.muted}>{detail}</AppText></View>
    </View>)}</Card>

    {certification && certification.status !== 'not_certified' && <Card style={{ gap: 8 }}>
      <AppText variant="tiny" color={theme.colors.muted}>Percobaan terakhir · {formatDate(certification.completedAt, { weekday: false })}{certification.guideVersion ? ` · panduan ${certification.guideVersion}` : ''}</AppText>
      <View style={layout.row}><AppText variant="number" color={theme.colors.dark}>Skor {formatNumber(certification.score, 0)}</AppText><Badge tone={certification.status === 'certified' ? 'success' : 'danger'}>{certification.status === 'certified' ? 'Lulus' : 'Belum lulus'}</Badge></View>
      {waiting && <Notice tone="danger" icon="clock" title={`Bisa mencoba lagi ${formatMoment(certification.retryAvailableAt)}`} />}
      {certification.status === 'certified' && currentVersion && !certifiedForCurrent && <Notice tone="warning" icon="refresh-cw" title="Panduan sudah diperbarui" detail={`Ikuti sertifikasi untuk panduan versi ${currentVersion}.`} />}
    </Card>}
    {session?.certification && <Notice tone={session.certification.passed ? 'success' : 'danger'} icon={session.certification.passed ? 'check-circle' : 'x-circle'}
      title={session.certification.passed ? 'Selamat, Anda lulus sertifikasi.' : 'Belum lulus kali ini.'} detail={`Skor ${formatNumber(session.certification.score, 0)} · tingkat ${tierLabels[session.certification.tier] || session.certification.tier}`} />}
  </Screen>;
}
