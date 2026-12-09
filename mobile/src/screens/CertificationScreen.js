import { useEffect, useRef, useState } from 'react';
import { Linking, ScrollView, View } from 'react-native';
import { AppText, Avatar, Badge, Button, Card, Feedback, Field, GradientCard, Header, Icon, IconButton, Notice, Screen, SectionHeading, TextLink, layout } from '../components/ui';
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
  ['Mulai sesi dengan Lumi', 'Lumi adalah murid AI dari LumiSeal yang belum paham cara melapor di RUAS.'],
  ['Jelaskan isi panduan', 'Jawab pertanyaan Lumi tentang jenis kejadian, tingkat keparahan, dan contoh laporan yang baik.'],
  ['Dinilai LumiSeal', 'Skor dikirim ke RUAS. Lulus bila skor minimal 75. Masukan LumiSeal ditampilkan setelah sesi.'],
];
const MESSAGE_MAX = 1000;

function Bubble({ message }) {
  const mine = message.sender === 'user';
  return <View style={[layout.row, { alignItems: 'flex-end', justifyContent: mine ? 'flex-end' : 'flex-start', gap: 8 }]}>
    {!mine && <Avatar label="L" size={30} tone="warning" />}
    <View style={{ maxWidth: '82%', paddingHorizontal: 12, paddingVertical: 9, borderRadius: 14, borderBottomLeftRadius: mine ? 14 : 4, borderBottomRightRadius: mine ? 4 : 14,
      backgroundColor: mine ? theme.colors.primary : theme.colors.surface, borderWidth: mine ? 0 : 1, borderColor: theme.colors.border }}>
      <AppText variant="caption" color={mine ? theme.colors.surface : theme.colors.text}>{message.text}</AppText>
    </View>
  </View>;
}

function ScoreRow({ label, value }) {
  return value == null ? null : <View style={layout.between}><AppText variant="tiny" color={theme.colors.muted}>{label}</AppText><AppText variant="tinyStrong">{formatNumber(value, 0)}</AppText></View>;
}

function ResultCard({ result }) {
  const { certification, feedback } = result;
  const list = (title, items) => items.length > 0 && <View style={{ gap: 4 }}><AppText variant="tinyStrong">{title}</AppText>{items.map(item => <AppText key={item} variant="tiny" color={theme.colors.muted}>• {item}</AppText>)}</View>;
  return <Card style={{ gap: 10 }}>
    <View style={layout.row}>
      <AppText variant="number" color={theme.colors.dark}>Skor {formatNumber(certification.score, 0)}</AppText>
      <Badge tone={certification.passed ? 'success' : 'danger'}>{certification.passed ? 'Lulus' : 'Belum lulus'}</Badge>
    </View>
    <AppText variant="caption" color={theme.colors.muted}>{certification.passed ? `Selamat, Anda sekarang ${tierLabels[certification.tier] || certification.tier}.` : 'Anda bisa mencoba lagi setelah 24 jam.'}</AppText>
    <ScoreRow label="Ketepatan konsep" value={feedback.conceptualAccuracy} />
    <ScoreRow label="Kelengkapan" value={feedback.completeness} />
    <ScoreRow label="Kejelasan" value={feedback.clarity} />
    <ScoreRow label="Penggunaan contoh" value={feedback.useOfExamples} />
    {list('Miskonsepsi', feedback.misconceptions)}
    {list('Perlu diperdalam', feedback.conceptsToImprove)}
    {list('Saran', feedback.recommendations)}
    <AppText variant="tiny" color={theme.colors.muted}>Penilaian dari LumiSeal. Kelulusan ditentukan RUAS dari skor; masukan di atas tidak memengaruhi kelulusan.</AppText>
  </Card>;
}

/** Obrolan sertifikasi: pelapor menjelaskan panduan, Lumi bertanya balik, lalu sesi dinilai. */
function TeachingChat({ navigation, initial, onFinished }) {
  const [session, setSession] = useState(initial);
  const [text, setText] = useState('');
  const send = useAction();
  const finish = useAction();
  const [partnerError, setPartnerError] = useState(null);
  const scroll = useRef(null);
  useEffect(() => { setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 50); }, [session.messages.length]);

  const canSend = text.trim().length > 0 && session.explanations < session.maxExplanations;
  const canFinish = session.explanations >= session.minExplanationsToFinish;

  function guarded(action, task, onSuccess) {
    setPartnerError(null);
    action.run(async () => {
      try { return await task(); } catch (error) {
        if (isUnavailable(error)) { setPartnerError(error); return undefined; }
        throw error;
      }
    }, value => { if (value) onSuccess(value); });
  }

  function submit() {
    if (!canSend) return;
    guarded(send, () => integration.sendExplanation(session.sessionId, text), next => { setSession(next); setText(''); });
  }

  return <Screen scroll={false} footer={<>
    {partnerError && <PartnerBanner title="LumiSeal tidak dapat dihubungi" detail={`${partnerError.message} Penjelasan Anda belum terkirim; coba lagi.`} />}
    <Feedback message={send.message || finish.message} />
    <View style={[layout.row, { alignItems: 'flex-end' }]}>
      <Field style={layout.flex} placeholder={session.explanations ? 'Lanjutkan penjelasan Anda…' : 'Jelaskan jenis kejadian dan tingkat keparahan…'} value={text} onChangeText={setText}
        multiline maxLength={MESSAGE_MAX} inputStyle={{ maxHeight: 110, textAlignVertical: 'top' }} editable={!send.busy && !finish.busy} />
      <IconButton filled icon={send.busy ? 'loader' : 'send'} accessibilityLabel="Kirim penjelasan" onPress={submit} />
    </View>
    <View style={layout.between}>
      <AppText variant="tiny" color={theme.colors.muted}>{session.explanations} dari {session.maxExplanations} penjelasan</AppText>
      <Button small title="Selesai dan nilai" disabled={!canFinish || send.busy} busy={finish.busy}
        onPress={() => guarded(finish, () => integration.finishCertification(session.sessionId), onFinished)} />
    </View>
    {!canFinish && <AppText variant="tiny" color={theme.colors.muted}>Kirim minimal {session.minExplanationsToFinish} penjelasan sebelum dinilai.</AppText>}
  </>}>
    <Header navigation={navigation} title="Ajari Lumi" subtitle={session.topic} />
    <ScrollView ref={scroll} style={layout.flex} contentContainerStyle={{ gap: 10, paddingBottom: 8 }} keyboardShouldPersistTaps="handled">
      <Notice icon="info" detail="Jelaskan dengan kata-kata Anda sendiri. Lumi bertanya balik bila penjelasan belum jelas." />
      {session.messages.map(message => <Bubble key={message.id} message={message} />)}
      {send.busy && <AppText variant="tiny" color={theme.colors.muted}>Lumi sedang berpikir…</AppText>}
    </ScrollView>
  </Screen>;
}

export default function CertificationScreen({ navigation }) {
  const { signedIn, isAdmin, refreshProfile } = useAppContext();
  const credibility = useResource(() => ruas.credibility(), [signedIn], { enabled: signedIn && !isAdmin });
  const guide = useResource(() => ruas.guide(), []);
  const [session, setSession] = useState(null);
  const [result, setResult] = useState(null);
  const start = useAction();
  const [partnerError, setPartnerError] = useState(null);

  if (!signedIn) return <Screen><Header navigation={navigation} title="Sertifikasi Pelapor" /><Notice icon="lock" title="Masuk untuk mengikuti sertifikasi" onPress={() => navigation.navigate('Login')} /></Screen>;
  if (isAdmin) return <Screen><Header navigation={navigation} title="Sertifikasi Pelapor" /><Notice icon="shield" title="Khusus pelapor" detail="Akun admin hanya memoderasi, sehingga tidak mengikuti sertifikasi." /></Screen>;

  if (session && !result) {
    return <TeachingChat navigation={navigation} initial={session} onFinished={finished => {
      setResult(finished);
      setSession(null);
      credibility.reload();
      refreshProfile().catch(() => {});
    }} />;
  }

  const data = credibility.data;
  const certification = data?.certification;
  const currentVersion = guide.data?.version;
  const certifiedForCurrent = certification?.status === 'certified' && certification.guideVersion === currentVersion;
  const waiting = certification?.status === 'failed' && certification.retryAvailableAt && Date.parse(certification.retryAvailableAt) > Date.now();

  function begin() {
    setPartnerError(null);
    setResult(null);
    start.run(async () => {
      try {
        setSession(await integration.startCertification());
      } catch (error) {
        if (isUnavailable(error)) { setPartnerError(error); return; }
        throw error;
      }
    });
  }

  return <Screen footer={<>
    {partnerError && <PartnerBanner title="LumiSeal belum tersedia" detail={`${partnerError.message} Sertifikasi bisa diikuti setelah layanan mitra tersedia.`} onRetry={begin} />}
    <Feedback message={start.message} />
    <Button title={result ? 'Kembali ke profil' : 'Mulai sesi dengan Lumi'} busy={start.busy} disabled={!result && (!data || certifiedForCurrent || waiting)}
      onPress={result ? () => navigation.goBack() : begin} />
    <AppText variant="tiny" color={theme.colors.muted} style={{ textAlign: 'center' }}>Lumi adalah murid AI dari LumiSeal. Hasilnya dicatat otomatis di RUAS.</AppText>
  </>}>
    <Header navigation={navigation} title="Sertifikasi Pelapor" subtitle="Tunjukkan Anda paham cara melapor yang baik" />
    {result && <ResultCard result={result} />}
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
        <AppText variant="tiny" color={theme.colors.muted}>{guide.data ? `Versi ${guide.data.version} · baca sebelum memulai` : guide.status === 'error' ? 'Panduan belum dikonfigurasi di server.' : 'Memuat panduan…'}</AppText></View>
      {guide.data && <TextLink onPress={() => Linking.openURL(guide.data.pdfUrl)}>Lihat</TextLink>}
    </Card>

    <SectionHeading>Cara kerjanya</SectionHeading>
    <Card style={{ gap: 0, paddingVertical: 4 }}>{steps.map(([title, detail], index) => <View key={title} style={[layout.row, { alignItems: 'flex-start', paddingVertical: 12 }, index < steps.length - 1 && { borderBottomWidth: 1, borderBottomColor: theme.colors.border }]}>
      <View style={{ width: 26, height: 26, borderRadius: 13, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><AppText variant="tinyStrong" color={theme.colors.primary}>{index + 1}</AppText></View>
      <View style={layout.flex}><AppText variant="label">{title}</AppText><AppText variant="tiny" color={theme.colors.muted}>{detail}</AppText></View>
    </View>)}</Card>

    {!result && certification && certification.status !== 'not_certified' && <Card style={{ gap: 8 }}>
      <AppText variant="tiny" color={theme.colors.muted}>Percobaan terakhir · {formatDate(certification.completedAt, { weekday: false })}{certification.guideVersion ? ` · panduan ${certification.guideVersion}` : ''}</AppText>
      <View style={layout.row}><AppText variant="number" color={theme.colors.dark}>Skor {formatNumber(certification.score, 0)}</AppText><Badge tone={certification.status === 'certified' ? 'success' : 'danger'}>{certification.status === 'certified' ? 'Lulus' : 'Belum lulus'}</Badge></View>
      {waiting && <Notice tone="danger" icon="clock" title={`Bisa mencoba lagi ${formatMoment(certification.retryAvailableAt)}`} />}
      {certification.status === 'certified' && currentVersion && !certifiedForCurrent && <Notice tone="warning" icon="refresh-cw" title="Panduan sudah diperbarui" detail={`Ikuti sertifikasi untuk panduan versi ${currentVersion}.`} />}
    </Card>}
  </Screen>;
}
