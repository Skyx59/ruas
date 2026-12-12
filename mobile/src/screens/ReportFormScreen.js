import { useEffect, useState } from 'react';
import { Image, Pressable, View } from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import { useKeyboardState } from 'react-native-keyboard-controller';
import { AppText, Button, Card, Chips, Feedback, Field, Header, Icon, Notice, Screen, TextLink, layout } from '../components/ui';
import { TypeIcon } from '../components/incidents';
import { useAppContext } from '../hooks/useAppContext';
import { useAction } from '../hooks/useAction';
import { useResource } from '../hooks/useResource';
import { useReloadOnFocus } from '../hooks/useReloadOnFocus';
import { useWitnessRules } from '../hooks/useWitnessRules';
import { ruas } from '../services';
import { incidentTypes, severityLevels } from '../services/ruasAdapter';
import { getDeviceLocation, getWitnessPosition } from '../services/deviceLocation';
import { distanceMeters } from '../utils/geo';
import { DESCRIPTION_MAX, validateReport } from '../utils/validation';
import { formatDistance, formatTime } from '../utils/format';
import { compressPhoto } from '../utils/photo';
import { theme } from '../theme';

/** ADMIN hanya memoderasi: tab Lapor menjelaskan alasannya, tanpa form. */
function AdminNotice({ navigation }) {
  return <Screen>
    <Header title="Lapor Kondisi Jalan" subtitle="Akun admin RUAS" />
    <Notice tone="primary" icon="shield" title="Akun admin khusus moderasi"
      detail="Admin tidak melapor atau mengonfirmasi kejadian, supaya penilai tidak ikut membuat bukti yang ia nilai. Gunakan akun pengguna untuk melapor." />
    <Button title="Buka antrean moderasi" icon="users" variant="outline" onPress={() => navigation.navigate('AntreanModerasi')} />
  </Screen>;
}

export default function ReportFormScreen({ navigation }) {
  const { isAdmin } = useAppContext();
  return isAdmin ? <AdminNotice navigation={navigation} /> : <ReportForm navigation={navigation} />;
}

function ReportForm({ navigation }) {
  const { reportLocation, setReportLocation, signedIn, deviceLocation, refreshProfile } = useAppContext();
  const rules = useWitnessRules();
  const keyboardOpen = useKeyboardState(state => state.isVisible);
  const [type, setType] = useState('flood');
  const [severity, setSeverity] = useState('medium');
  const [description, setDescription] = useState('');
  const [errors, setErrors] = useState({});
  const [sent, setSent] = useState('');
  const [photo, setPhoto] = useState(null);
  const action = useAction();
  const gps = useAction();
  const photoAction = useAction();

  /** Pilih satu foto dari galeri, lalu kompres di ponsel sampai di bawah 500 KB. */
  async function pickPhoto() {
    const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) throw new Error('Izin galeri belum diberikan. Foto bersifat opsional.');
    const picked = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 1, allowsMultipleSelection: false });
    if (picked.canceled || !picked.assets?.length) return;
    setPhoto(await compressPhoto(picked.assets[0]));
  }
  const credibility = useResource(() => ruas.credibility(), [signedIn], { enabled: signedIn });
  useReloadOnFocus(credibility.reload);
  const quota = credibility.data?.reportQuota;
  const exhausted = quota?.remaining === 0;
  const certified = credibility.data && credibility.data.tier !== 'baru';

  // Lokasi kejadian langsung diisi posisi GPS saat ini (bila sudah ada); pengguna tetap bisa mengubahnya.
  useEffect(() => {
    if (!reportLocation && deviceLocation?.coordinate) setReportLocation(deviceLocation);
  }, [reportLocation, deviceLocation, setReportLocation]);

  function submit() {
    setSent('');
    const draft = { location: reportLocation, type, severity, description };
    const next = validateReport(draft);
    setErrors(next);
    // Pesan pertama juga ditampilkan di dekat tombol, karena isian yang salah bisa berada di luar layar.
    if (Object.keys(next).length) return action.setMessage(Object.values(next)[0]);
    action.run(async () => {
      // Aturan saksi: posisi GPS pengirim diambil saat mengirim dan diperiksa server (tidak disimpan).
      const position = await getWitnessPosition(rules.data);
      const radius = rules.data?.radiusMeters;
      const away = distanceMeters(position.coordinate, reportLocation.coordinate);
      if (radius != null && away > radius + position.accuracy) {
        throw new Error(`Titik kejadian berjarak ${formatDistance(away)} dari posisi Anda. Laporan hanya bisa dikirim dalam ${formatDistance(radius)} dari kejadian.`);
      }
      const report = await ruas.createReport({ ...draft, position });
      // Foto diunggah setelah laporan tercatat. Bila gagal, laporan tetap ada; foto bersifat opsional.
      let photoError = null;
      if (photo) {
        try { await ruas.uploadReportPhoto(report.id, photo); } catch (error) { photoError = error.message; }
      }
      return { report, photoError };
    }, ({ report, photoError }) => {
      setDescription('');
      setReportLocation(null);
      setPhoto(null);
      credibility.reload();
      refreshProfile().catch(() => {});
      if (report.incidentId) navigation.navigate('DetailKejadian', { incidentId: report.incidentId, notice: photoError ? `Laporan terkirim tanpa foto: ${photoError}` : null });
      else setSent(photoError ? `Laporan diterima tanpa foto: ${photoError}` : 'Laporan diterima. Laporan ini belum digabungkan ke kejadian.');
    });
  }

  const severityHint = severityLevels.find(level => level.value === severity)?.hint;
  return <Screen footer={<>
    {/* Saat mengetik, baris kuota disembunyikan agar ruang untuk deskripsi lebih lega. */}
    {signedIn && quota?.limit != null && !keyboardOpen && (exhausted
      ? <AppText variant="caption" color={theme.colors.dangerText} style={{ textAlign: 'center' }}>Anda sudah mengirim {quota.limit} laporan dalam satu jam terakhir.{quota.resetsAt ? ` Bisa melapor lagi pukul ${formatTime(quota.resetsAt)}.` : ''}</AppText>
      : <AppText variant="caption" color={theme.colors.muted} style={{ textAlign: 'center' }}>Anda bisa mengirim <AppText variant="caption" color={theme.colors.text} style={{ fontFamily: theme.fonts.semibold }}>{quota.remaining} laporan</AppText> lagi dalam satu jam ini.</AppText>)}
    <Feedback message={action.message} />
    <Feedback message={sent} success />
    {signedIn ? <Button title="Kirim laporan" onPress={submit} busy={action.busy} disabled={exhausted} />
      : <Button title="Masuk untuk mengirim laporan" onPress={() => navigation.navigate('Login')} />}
  </>}>
    <Header title="Lapor Kondisi Jalan" subtitle="Bantu warga lain memilih jalan yang aman" />

    <View style={layout.group}>
      <AppText variant="heading">Lokasi</AppText>
      <Pressable accessibilityRole="button" accessibilityLabel="Ubah lokasi kejadian" onPress={() => navigation.navigate('PilihLokasi', { selection: 'report' })}>
        <Card style={[layout.row, { paddingVertical: 12 }]}>
          <View style={{ width: 38, height: 38, borderRadius: 11, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name="map-pin" size={18} color={theme.colors.primary} /></View>
          <View style={[layout.flex, { gap: 2 }]}>
            <AppText variant="label" numberOfLines={2}>{reportLocation?.label || (gps.busy ? 'Mencari lokasi…' : 'Pilih lokasi kejadian')}</AppText>
            {reportLocation?.accuracy != null && <AppText variant="tiny" color={theme.colors.muted}>Akurasi GPS {reportLocation.accuracy} m</AppText>}
          </View>
          <AppText variant="caption" color={theme.colors.primary} style={{ fontFamily: theme.fonts.medium }}>Ubah</AppText>
        </Card>
      </Pressable>
      {!reportLocation && <TextLink onPress={() => gps.run(getDeviceLocation, setReportLocation)}>{gps.busy ? 'Mencari…' : 'Pakai lokasi saya'}</TextLink>}
      <Feedback message={gps.message || errors.location} />
      <AppText variant="tiny" color={theme.colors.muted}>Laporkan kejadian yang Anda lihat langsung{rules.data ? `, paling jauh ${formatDistance(rules.data.radiusMeters)} dari posisi Anda` : ''}.</AppText>
    </View>

    <View style={layout.group}>
      <AppText variant="heading">Jenis kejadian</AppText>
      <View style={[layout.row, { gap: 8 }]}>{incidentTypes.map(item => {
        const selected = item.value === type;
        return <Pressable key={item.value} accessibilityRole="button" accessibilityState={{ selected }} onPress={() => setType(item.value)} style={{ flex: 1, minHeight: 64, borderRadius: 14, borderWidth: selected ? 2 : 1, borderColor: selected ? theme.colors.primary : theme.colors.border, backgroundColor: selected ? theme.colors.soft : theme.colors.surface, alignItems: 'center', justifyContent: 'center', gap: 4, padding: 6 }}>
          <TypeIcon type={item.value} size={30} />
          <AppText variant="tinyStrong" color={selected ? theme.colors.primary : theme.colors.text}>{item.label}</AppText>
        </Pressable>;
      })}</View>
    </View>

    <View style={layout.group}>
      <AppText variant="heading">Tingkat keparahan</AppText>
      <Chips options={severityLevels} value={severity} onChange={setSeverity} />
      <AppText variant="caption" color={theme.colors.muted} numberOfLines={1}>{severityHint}</AppText>
    </View>

    <View style={layout.group}>
      <View style={layout.between}><AppText variant="heading">Deskripsi</AppText><AppText variant="tiny" color={theme.colors.muted}>{description.length}/{DESCRIPTION_MAX}</AppText></View>
      <Field placeholder="Contoh: air setinggi mata kaki di lajur kiri, dekat halte Unikom." value={description} onChangeText={setDescription} multiline maxLength={DESCRIPTION_MAX} inputStyle={{ minHeight: 84, textAlignVertical: 'top' }} error={errors.description} />
    </View>

    <View style={layout.group}>
      <AppText variant="heading">Foto <AppText variant="caption" color={theme.colors.muted}>(opsional)</AppText></AppText>
      {photo ? <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 10, borderRadius: 14, borderWidth: 1, borderColor: theme.colors.border, backgroundColor: theme.colors.surface }}>
        <Image source={{ uri: photo.uri }} accessibilityLabel="Pratinjau foto kejadian" style={{ width: 64, height: 64, borderRadius: 10, backgroundColor: theme.colors.background }} />
        <AppText variant="label" style={layout.flex}>Foto terlampir</AppText>
        <TextLink color={theme.colors.danger} onPress={() => setPhoto(null)}>Hapus</TextLink>
      </View>
        : <Pressable accessibilityRole="button" accessibilityLabel="Tambah satu foto kejadian" disabled={photoAction.busy} onPress={() => photoAction.run(pickPhoto)}
          style={{ flexDirection: 'row', alignItems: 'center', gap: 12, padding: 14, borderRadius: 14, borderWidth: 1, borderStyle: 'dashed', borderColor: theme.colors.border, backgroundColor: theme.colors.surface }}>
          <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: theme.colors.soft, alignItems: 'center', justifyContent: 'center' }}><Icon name="camera" size={20} color={theme.colors.primary} /></View>
          <View style={layout.flex}><AppText variant="label">{photoAction.busy ? 'Menyiapkan foto…' : 'Tambah foto'}</AppText><AppText variant="tiny" color={theme.colors.muted}>Hindari wajah dan pelat nomor.</AppText></View>
          <Icon name="plus" size={20} color={theme.colors.primary} />
        </Pressable>}
      <Feedback message={photoAction.message} />
    </View>

    {signedIn && credibility.data && !certified && <Notice icon="award" title="Ikuti Sertifikasi Pelapor" detail="Laporan dari pelapor tersertifikasi lebih cepat dipercaya." onPress={() => navigation.navigate('SertifikasiPelapor')} />}
    {signedIn && credibility.status === 'error' && <Notice tone="warning" icon="alert-circle" title="Sisa laporan belum bisa dimuat" detail={credibility.error.message} onPress={credibility.reload} />}
  </Screen>;
}
