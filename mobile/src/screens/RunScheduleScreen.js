import { useState } from 'react';
import { View } from 'react-native';
import { AppText, Badge, Button, Card, Chips, Feedback, Field, Header, Icon, Notice, Screen, SectionHeading, TextLink, layout } from '../components/ui';
import { ErrorState, LoadingState } from '../components/states';
import LiveMap from '../components/LiveMap';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { ruas } from '../services';
import { formatDistance, formatFullDate, formatPace, formatTime } from '../utils/format';
import { validateRunInput } from '../utils/validation';
import { theme } from '../theme';

const levelHeights = { Rendah: 36, Sedang: 58, Tinggi: 80 };
const levelColors = { Rendah: theme.colors.success, Sedang: theme.colors.yellow, Tinggi: theme.colors.danger };

function nextHours(count = 6, now = new Date()) {
  const start = new Date(now);
  start.setMinutes(0, 0, 0);
  return Array.from({ length: count }, (_, index) => new Date(start.getTime() + (index + 1) * 3600_000).toISOString());
}

function parsePace(text) {
  const match = /^(\d{1,2})[:.](\d{2})$/.exec(text.trim());
  return match ? Number(match[1]) + Number(match[2]) / 60 : Number(text.replace(',', '.'));
}

function HourlyRisk({ assessment }) {
  const scheduled = { startAt: assessment.startAt, riskLevel: assessment.area.riskLevel, scheduled: true };
  const items = [scheduled, ...assessment.betterHours].sort((a, b) => a.startAt.localeCompare(b.startAt));
  const best = assessment.betterHours[0]?.startAt;
  return <Card style={{ gap: 12 }}>
    <View style={[layout.row, { alignItems: 'flex-end', justifyContent: 'space-around', minHeight: 110 }]}>{items.map(item => <View key={item.startAt} style={{ alignItems: 'center', gap: 4 }}>
      {item.scheduled ? <AppText variant="tinyStrong" color={theme.colors.primary}>Pilihan</AppText> : item.startAt === best ? <AppText variant="tinyStrong" color={theme.colors.success}>Saran</AppText> : <View style={{ height: 16 }} />}
      <View style={{ width: 26, height: levelHeights[item.riskLevel] || 30, borderRadius: 7, backgroundColor: levelColors[item.riskLevel] || theme.colors.border }} />
      <AppText variant={item.scheduled ? 'tinyStrong' : 'tiny'}>{formatTime(item.startAt)}</AppText>
    </View>)}</View>
    <View style={[layout.row, { justifyContent: 'center', gap: 14 }]}>{Object.entries(levelColors).map(([label, color]) => <View key={label} style={[layout.row, { gap: 4 }]}><View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: color }} /><AppText variant="tiny" color={theme.colors.muted}>{label}</AppText></View>)}</View>
  </Card>;
}

export default function RunScheduleScreen({ route, navigation }) {
  const { program, stats } = route.params;
  const { runLocation, deviceLocation, plan } = useAppContext();
  const start = program.coordinate ? { label: program.locationLabel || 'Lokasi program', coordinate: program.coordinate } : runLocation || deviceLocation;
  const hours = nextHours();
  const [startAt, setStartAt] = useState(program.scheduledAt && Date.parse(program.scheduledAt) > Date.now() ? program.scheduledAt : hours[0]);
  const [distanceKm, setDistanceKm] = useState(stats?.averageDistanceMeters ? String(stats.averageDistanceMeters / 1000).replace('.', ',') : '');
  const [pace, setPace] = useState(stats?.paceMinutesPerKm ? formatPace(stats.paceMinutesPerKm).replace(' /km', '') : '');
  const [errors, setErrors] = useState({});
  const [assessment, setAssessment] = useState(null);
  const action = useAction();

  function assess() {
    const input = { averageDistanceMeters: Number(distanceKm.replace(',', '.')) * 1000, paceMinutesPerKm: parsePace(pace) };
    const next = validateRunInput(input);
    if (!start?.coordinate) next.location = 'Pilih titik mulai lari.';
    setErrors(next);
    if (Object.keys(next).length) return;
    action.run(() => ruas.assessRunning({ coordinate: start.coordinate, startAt, ...input }), setAssessment);
  }

  if (!program.assessable) {
    return <Screen>
      <Header navigation={navigation} title={program.name} subtitle="Program TrainTracker" />
      <Notice icon="info" title={`Latihan ${program.sportLabel || ""}`.trim()} detail={program.indoorNote} />
      {program.description && <AppText variant="caption" color={theme.colors.muted}>{program.description}</AppText>}
    </Screen>;
  }

  const fromHistory = Boolean(stats);
  return <Screen footer={<><Feedback message={assessment ? action.message : ''} /><Button title={assessment ? 'Nilai ulang' : 'Nilai risiko jadwal ini'} busy={action.busy} onPress={assess} /></>}>
    <Header navigation={navigation} title={program.name} subtitle={program.scheduledAt ? `${formatFullDate(program.scheduledAt, { weekday: true })}, ${formatTime(program.scheduledAt)}` : 'Program TrainTracker'} />

    <Card style={{ flexDirection: 'row', paddingVertical: 14 }}>
      {[[program.targetDistanceMeters ? formatDistance(program.targetDistanceMeters) : '—', 'Target jarak'],
        [stats ? formatPace(stats.paceMinutesPerKm) : '—', 'Pace rata-rata'],
        [assessment ? `${Math.round(assessment.durationMinutes)} mnt` : '—', 'Perkiraan durasi']].map(([value, label], index) => <View key={label} style={{ flex: 1, alignItems: 'center', gap: 2, borderLeftWidth: index ? 1 : 0, borderLeftColor: theme.colors.border }}>
        <AppText variant="heading" color={theme.colors.dark}>{value}</AppText><AppText variant="tiny" color={theme.colors.muted}>{label}</AppText>
      </View>)}
    </Card>

    <Card style={{ gap: 10 }}>
      <View style={layout.between}><View style={layout.flex}><AppText variant="tiny" color={theme.colors.muted}>Titik mulai</AppText><AppText variant="label" numberOfLines={1}>{start?.label || 'Belum dipilih'}</AppText></View>
        <TextLink onPress={() => navigation.navigate('PilihLokasi', { selection: 'run' })}>Ubah</TextLink></View>
      <Feedback message={errors.location} />
      <AppText variant="tiny" color={theme.colors.muted}>Jam mulai</AppText>
      <Chips scroll options={[...new Set([startAt, ...hours])].sort().map(value => ({ value, label: formatTime(value) }))} value={startAt} onChange={setStartAt} />
      <AppText variant="tiny" color={theme.colors.muted}>Jam ini hanya untuk penilaian. Jadwal tetap diubah di aplikasi TrainTracker.</AppText>
      <View style={layout.row}>
        <Field style={layout.flex} label="Jarak rata-rata (km)" value={distanceKm} onChangeText={setDistanceKm} keyboardType="decimal-pad" error={errors.distance} />
        <Field style={layout.flex} label="Pace (menit:detik per km)" value={pace} onChangeText={setPace} placeholder="6:12" error={errors.pace} />
      </View>
      <AppText variant="tiny" color={theme.colors.muted}>{fromHistory ? `Rata-rata ${stats.runs} sesi lari dalam ${stats.periodDays || 30} hari terakhir di TrainTracker.` : 'Riwayat lari TrainTracker belum terbaca. Isi jarak dan pace Anda sendiri.'}</AppText>
    </Card>

    {action.busy && !assessment && <LoadingState message="Menilai risiko jalan di sekitar titik lari…" height={140} />}
    {action.message && !assessment && <ErrorState compact error={{ message: action.message }} title="Risiko belum bisa dinilai" onRetry={assess} />}
    {assessment && <>
      {assessment.loopRoute ? <View style={{ borderRadius: 16, overflow: 'hidden', borderWidth: 1, borderColor: theme.colors.border }}>
        <LiveMap height={170} points={[start]} routes={[{ id: 'loop', geometry: assessment.loopRoute.geometry, selected: true }]} attribution
          overlay={<View style={{ position: 'absolute', top: 10, left: 10, zIndex: 2, flexDirection: 'row', gap: 6, alignItems: 'center', paddingHorizontal: 10, paddingVertical: 5, borderRadius: 10, backgroundColor: theme.colors.surface }}>
            <Icon name="repeat" size={13} /><AppText variant="tinyStrong">Rute melingkar {formatDistance(assessment.loopRoute.distanceMeters)}</AppText></View>} />
      </View> : assessment.loopRouteNote && <Notice icon="repeat" title={assessment.loopRouteNote} onPress={plan === 'plus' ? undefined : () => navigation.navigate('PaketPlus')} />}

      <SectionHeading right={<AppText variant="tiny" color={theme.colors.muted}>{formatFullDate(assessment.startAt, { weekday: true })}</AppText>}>Risiko per jam</SectionHeading>
      <HourlyRisk assessment={assessment} />
      <Card style={{ gap: 6 }}>
        <View style={layout.row}><Badge tone={assessment.area.riskTone}>Risiko {assessment.area.riskLevel.toLowerCase()}</Badge><AppText variant="tiny" color={theme.colors.muted}>radius {formatDistance(assessment.radiusMeters)} pada {formatTime(assessment.startAt)}</AppText></View>
        {assessment.area.reasons.length ? assessment.area.reasons.map(reason => <AppText key={reason} variant="caption">• {reason}</AppText>) : <AppText variant="caption" color={theme.colors.muted}>Tidak ada kejadian atau cuaca buruk yang tercatat di area ini.</AppText>}
        {assessment.betterHours[0] && <AppText variant="tiny" color={theme.colors.success}>Lebih aman pukul {formatTime(assessment.betterHours[0].startAt)}. Untuk pindah jam, ubah jadwal di aplikasi TrainTracker.</AppText>}
      </Card>
    </>}
  </Screen>;
}
