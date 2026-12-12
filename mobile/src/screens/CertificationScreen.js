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
  ['Baca panduan', 'Pelajari jenis kejadian, tingkat keparahan, dan cara menulis laporan yang baik.'],
  ['Ajari Lumi', 'Jelaskan isi panduan dengan kata-kata Anda sendiri. Lumi akan bertanya bila penjelasan belum jelas.'],
  ['Dapatkan nilai', 'Anda lulus bila skornya minimal 75. Bila belum, coba lagi setelah 24 jam.'],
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
    <AppText variant="tiny" color={theme.colors.muted}>Dinilai oleh LumiSeal. Kelulusan hanya ditentukan skor; masukan di atas untuk belajar.</AppText>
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
  // Bila server tidak mengirim batas minimal, pakai 2 (sama dengan layanan integrasi); `0 >= null` bernilai true di JS.
  const minExplanations = Number.isFinite(session.minExplanationsToFinish) ? session.minExplanationsToFinish : 2;
  const canFinish = session.explanations >= minExplanations;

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
      {/* Tinggi kolom sama dengan tombol kirim (42) dan bertambah saat teks lebih dari satu baris. */}
      <Field style={layout.flex} placeholder="Tulis penjelasan…" value={text} onChangeText={setText}
        multiline maxLength={MESSAGE_MAX} rowStyle={{ minHeight: 42, paddingHorizontal: 12 }}
        inputStyle={{ minHeight: 40, maxHeight: 110, paddingVertical: 10, textAlignVertical: 'center' }} editable={!send.busy && !finish.busy} />
      <IconButton filled icon={send.busy ? 'loader' : 'send'} accessibilityLabel="Kirim penjelasan" onPress={submit} />
    </View>
    {/* Satu baris: jumlah penjelasan (x/12) dan syarat minimal, lalu tombol nilai. */}
    <View style={layout.between}>
      <AppText variant="tiny" color={theme.colors.muted} style={layout.flex}>
        {session.explanations}/{session.maxExplanations} penjelasan, minimal {minExplanations} penjelasan
      </AppText>
      <Button small title="Selesai dan nilai" style={{ alignSelf: 'auto' }} disabled={!canFinish || send.busy} busy={finish.busy}
        onPress={() => guarded(finish, () => integration.finishCertification(session.sessionId), onFinished)} />
    </View>
  </>}>
    <Header navigation={navigation} title="Ajari Lumi" subtitle={session.topic} />
    <ScrollView ref={scroll} style={layout.flex} contentContainerStyle={{ gap: 10, paddingBottom: 8 }} keyboardShouldPersistTaps="handled">
      <Notice icon="info" detail={session.messages[0]?.sender === 'student' ? 'Jawab pertanyaan Lumi dengan kata-kata Anda sendiri.' : 'Mulailah menjelaskan isi panduan kepada Lumi, misalnya jenis-jenis kejadian yang bisa dilaporkan.'} />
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

  if (!signedIn) return <Screen><Header navigation={navigation} title="Sertifikasi Pelapor" subtitle="Tunjukkan Anda paham cara melapor yang baik" /><Notice icon="lock" title="Masuk untuk mengikuti sertifikasi" onPress={() => navigation.navigate('Login')} /></Screen>;
  if (isAdmin) return <Screen><Header navigation={navigation} title="Sertifikasi Pelapor" subtitle="Tunjukkan Anda paham cara melapor yang baik" /><Notice icon="shield" title="Khusus pelapor" detail="Akun admin hanya memoderasi, sehingga tidak mengikuti sertifikasi." /></Screen>;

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
    {partnerError && <PartnerBanner title="LumiSeal belum bisa dihubungi" detail={partnerError.message} onRetry={begin} />}
    <Feedback message={start.message} />
    <Button title={result ? 'Kembali ke profil' : 'Mulai'} busy={start.busy} disabled={!result && (!data || certifiedForCurrent || waiting)}
      onPress={result ? () => navigation.goBack() : begin} />
  </>}>
    <Header navigation={navigation} title="Sertifikasi Pelapor" subtitle="Tunjukkan Anda paham cara melapor yang baik" />
    {result && <ResultCard result={result} />}
    {credibility.status === 'loading' && !data ? <LoadingState message="Memuat tingkat pelapor…" height={130} />
      : credibility.status === 'error' && !data ? <ErrorState error={credibility.error} title="Tingkat pelapor belum bisa dimuat" onRetry={credibility.reload} />
        : data && <GradientCard style={{ gap: 14 }}>
          <View style={[layout.row, { gap: 14 }]}>
            <View style={{ width: 48, height: 48, borderRadius: 24, backgroundColor: theme.colors.yellow, alignItems: 'center', justifyContent: 'center' }}><Icon name="award" size={22} color={theme.colors.dark} /></View>
            <View style={layout.flex}><AppText variant="heading" color={theme.colors.surface}>Pelapor {tierLabels[data.tier].toLowerCase()}</AppText><AppText variant="caption" color="#DDE4FF">Setiap laporan Anda bernilai {formatNumber(data.weight)} poin</AppText></View>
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
        <AppText variant="tiny" color={theme.colors.muted}>{guide.data ? `Versi ${guide.data.version}` : guide.status === 'error' ? 'Panduan belum tersedia di server.' : 'Memuat panduan…'}</AppText></View>
      {guide.data && <TextLink onPress={() => Linking.openURL(guide.data.pdfUrl)}>Baca</TextLink>}
    </Card>

    <SectionHeading>Cara kerjanya</SectionHeading>
    <Card style={{ gap: 0, paddingVertical: 4 }}>{steps.map(([title, detail], index) => <View key={title} style={[layout.row, { alignItems: 'flex-start', paddingVertical: 12 }, index < steps.length - 1 && { borderBottomWidth: 1, borderBottomColor: theme.colors.border }]}>
      <View style={{ width: 26, height: 26, borderRadius: 13, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><AppText variant="tinyStrong" color={theme.colors.primary}>{index + 1}</AppText></View>
      <View style={layout.flex}><AppText variant="label">{title}</AppText><AppText variant="tiny" color={theme.colors.muted}>{detail}</AppText></View>
    </View>)}</Card>

    {!result && certification && certification.status !== 'not_certified' && <Card style={{ gap: 8 }}>
      <AppText variant="tiny" color={theme.colors.muted}>Percobaan terakhir, {formatDate(certification.completedAt, { weekday: false })}{certification.guideVersion ? ` (panduan versi ${certification.guideVersion})` : ''}</AppText>
      <View style={layout.row}><AppText variant="number" color={theme.colors.dark}>Skor {formatNumber(certification.score, 0)}</AppText><Badge tone={certification.status === 'certified' ? 'success' : 'danger'}>{certification.status === 'certified' ? 'Lulus' : 'Belum lulus'}</Badge></View>
      {waiting && <Notice tone="danger" icon="clock" title={`Bisa mencoba lagi ${formatMoment(certification.retryAvailableAt)}`} />}
      {certification.status === 'certified' && currentVersion && !certifiedForCurrent && <Notice tone="warning" icon="refresh-cw" title="Panduan sudah diperbarui" detail={`Ikuti sertifikasi untuk panduan versi ${currentVersion}.`} />}
    </Card>}
  </Screen>;
}
