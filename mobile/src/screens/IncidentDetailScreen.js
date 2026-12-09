import { useState } from 'react';
import { Image, View } from 'react-native';
import { AppText, Badge, Button, Card, Feedback, Header, Icon, InfoRow, Screen, SectionHeading, layout } from '../components/ui';
import { typeVisuals } from '../components/incidents';
import { ErrorState, LoadingState } from '../components/states';
import LiveMap from '../components/LiveMap';
import { IncidentReports } from '../components/reports';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { useWitnessRules } from '../hooks/useWitnessRules';
import { ruas } from '../services';
import { getWitnessPosition } from '../services/deviceLocation';
import { formatDistance, formatMoment, formatNumber, relativeTime } from '../utils/format';
import { distanceMeters } from '../utils/geo';
import { theme } from '../theme';

const answers = { ongoing: 'Masih terjadi', cleared: 'Sudah selesai' };

/**
 * Konfirmasi hanya dari dekat kejadian (aturan saksi). Bila lokasi perangkat terakhir jelas di luar
 * radius, tombol diganti keterangan jarak; saat menekan tombol, posisi GPS diambil ulang dan dikirim.
 */
function ConfirmBox({ incident, signedIn, weight, onConfirm, action, navigation, distance, radius, onRefreshLocation, locating, locateMessage }) {
  const question = `Masih ada ${incident.typeLabel.toLowerCase()} di sini?`;
  let note = weight != null ? `Jawaban Anda dihitung dengan bobot ${formatNumber(weight)}.` : 'Jawaban Anda ikut menentukan status kejadian ini.';
  const far = distance != null && radius != null && distance > radius;
  if (!incident.active) note = 'Kejadian ini sudah tidak aktif, jadi tidak bisa dikonfirmasi.';
  else if (incident.canConfirm === false) note = 'Anda ikut melaporkan kejadian ini, jadi tidak bisa mengonfirmasinya.';
  else if (signedIn && far) note = `Anda sekitar ${formatDistance(distance)} dari kejadian. Konfirmasi hanya bisa dikirim dari dalam ${formatDistance(radius)}.`;
  else if (incident.myConfirmation) note = `Jawaban Anda: ${answers[incident.myConfirmation].toLowerCase()}. Anda bisa mengubahnya.`;
  else if (radius != null) note = `${note} Hanya bisa dijawab dari dalam ${formatDistance(radius)}.`;
  const disabled = !incident.active || incident.canConfirm === false;
  return <Card style={{ gap: 12, backgroundColor: theme.colors.warningSoft, borderColor: '#F3DFAF' }}>
    <View style={[layout.row, { alignItems: 'flex-start' }]}>
      <View style={{ width: 34, height: 34, borderRadius: 10, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' }}><Icon name="help-circle" size={18} color={theme.colors.warningText} /></View>
      <View style={[layout.flex, { gap: 2 }]}><AppText variant="label">{question}</AppText><AppText variant="caption" color={theme.colors.muted}>{note}</AppText></View>
    </View>
    <Feedback message={action.message || locateMessage} />
    {signedIn && far && incident.active && incident.canConfirm !== false
      ? <Button title={locating ? 'Memperbarui lokasi…' : 'Perbarui lokasi saya'} variant="outline" icon="crosshair" busy={locating} onPress={onRefreshLocation} />
      : signedIn ? <View style={layout.row}>
      <Button title="Masih terjadi" style={layout.flex} disabled={disabled} busy={action.busy} variant={incident.myConfirmation === 'cleared' ? 'outline' : 'primary'} onPress={() => onConfirm('ongoing')} />
      <Button title="Sudah selesai" style={layout.flex} disabled={disabled || action.busy} variant={incident.myConfirmation === 'cleared' ? 'primary' : 'outline'} onPress={() => onConfirm('cleared')} />
    </View> : <Button title="Masuk untuk menjawab" variant="outline" onPress={() => navigation.navigate('Login')} />}
  </Card>;
}

/** Foto laporan pertama yang berfoto; bila belum ada foto, ilustrasi sesuai jenis kejadian. */
function IncidentHero({ incident }) {
  const withPhoto = incident.reports?.find(report => report.hasPhoto);
  const [failed, setFailed] = useState(false);
  if (withPhoto && !failed) {
    return <Image source={{ uri: ruas.reportPhotoUrl(withPhoto.id) }} onError={() => setFailed(true)} accessibilityLabel={`Foto ${incident.typeLabel.toLowerCase()}`}
      style={{ height: 190, borderRadius: 14, backgroundColor: theme.colors.soft }} resizeMode="cover" />;
  }
  const visual = typeVisuals[incident.type] || typeVisuals.obstacle;
  return <View accessibilityRole="image" accessibilityLabel={`Ilustrasi ${incident.typeLabel.toLowerCase()}`} style={{ height: 150, borderRadius: 14, backgroundColor: visual.background, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }}>
    <View style={{ position: 'absolute', width: 220, height: 220, borderRadius: 110, backgroundColor: 'rgba(255,255,255,0.35)' }} />
    <View style={{ width: 76, height: 76, borderRadius: 38, backgroundColor: theme.colors.surface, alignItems: 'center', justifyContent: 'center' }}>
      <Icon name={visual.icon} size={36} color={visual.color} />
    </View>
    <AppText variant="tiny" color={visual.color} style={{ position: 'absolute', bottom: 10 }}>Belum ada foto</AppText>
  </View>;
}

export default function IncidentDetailScreen({ route, navigation }) {
  const { signedIn, isAdmin, profile, deviceLocation, locate } = useAppContext();
  const notice = route.params?.notice;
  const id = route.params?.incidentId;
  const incident = useResource(() => ruas.getIncident(id), [id, signedIn]);
  const rules = useWitnessRules();
  const action = useAction();
  const locating = useAction();
  const item = incident.data;
  const radius = rules.data?.radiusMeters ?? null;
  // Toleransi akurasi GPS sama seperti server: radius ditambah akurasi (maks. batas akurasi).
  const tolerance = Math.min(deviceLocation?.accuracy ?? 0, rules.data?.maxAccuracyMeters ?? 0);
  const distance = item && deviceLocation?.coordinate ? Math.max(0, distanceMeters(deviceLocation.coordinate, item.coordinate) - tolerance) : null;

  function confirm(state) {
    action.run(async () => {
      const position = await getWitnessPosition(rules.data);
      const away = distanceMeters(position.coordinate, item.coordinate);
      if (radius != null && away > radius + position.accuracy) {
        throw new Error(`Anda berjarak ${formatDistance(away)} dari kejadian. Konfirmasi hanya bisa dikirim dari dalam ${formatDistance(radius)}.`);
      }
      return ruas.confirmIncident(id, state, position);
    }, updated => incident.setData(previous => ({ ...updated, reports: previous?.reports || [] })));
  }

  return <Screen>
    <Header navigation={navigation} title="Detail Kejadian" />
    {notice ? <Feedback message={notice} /> : null}
    {incident.status === 'loading' && !item ? <LoadingState message="Memuat kejadian…" height={240} />
      : incident.status === 'error' && !item ? <ErrorState error={incident.error} title="Kejadian belum bisa dimuat" onRetry={incident.reload} />
        : item && <>
          <IncidentHero incident={item} />
          <View style={{ gap: 6 }}>
            <View style={[layout.row, { gap: 8 }]}><Badge tone="neutral">{item.typeLabel}</Badge><Badge tone={item.statusTone}>{item.statusLabel}</Badge></View>
            <AppText variant="heading" color={theme.colors.dark} style={{ fontSize: 19, lineHeight: 25, fontFamily: theme.fonts.bold }}>{item.locationLabel || 'Lokasi tanpa nama'}</AppText>
            <AppText variant="caption" color={theme.colors.muted}>{item.reportCount} laporan, terakhir {relativeTime(item.lastActivityAt)}</AppText>
          </View>
          <View style={{ borderRadius: 14, overflow: 'hidden', borderWidth: 1, borderColor: theme.colors.border }}><LiveMap height={120} incidents={[item]} /></View>
          <Card style={{ gap: 2, paddingVertical: 6 }}>
            <InfoRow label="Keparahan" value={item.severityLabel} />
            <InfoRow label="Berlaku hingga" value={item.active && item.expiresAt ? formatMoment(item.expiresAt) : item.statusLabel} />
            <InfoRow label="Masih terjadi" value={`${item.ongoingAccounts} warga, bobot ${formatNumber(item.ongoingWeight)}`} />
            <InfoRow label="Sudah selesai" value={`${item.clearedAccounts} warga, bobot ${formatNumber(item.clearedWeight)}`} last />
          </Card>
          <SectionHeading right={<AppText variant="tiny" color={theme.colors.muted}>{item.reports.length} laporan</AppText>}>Laporan warga</SectionHeading>
          <IncidentReports reports={item.reports} />

          {/* ADMIN hanya memoderasi: tidak ikut mengonfirmasi kejadian yang mungkin ia putuskan. */}
          {!isAdmin && <ConfirmBox incident={item} signedIn={signedIn} weight={profile?.weight} onConfirm={confirm} action={action} navigation={navigation}
            distance={distance} radius={radius} locating={locating.busy} locateMessage={locating.message} onRefreshLocation={() => locating.run(locate)} />}
          {isAdmin && item.status === 'disputed' && <Button title="Tinjau sebagai moderator" variant="outline" icon="shield" onPress={() => navigation.navigate('ModerasiKejadian', { incidentId: item.id })} />}
        </>}
  </Screen>;
}
